"""Clases de permisos de DRF (a nivel de objeto) para la app pacientes.

Son envoltorios finos sobre las funciones de `permissions.py` (la fuente
de verdad real sobre "quién puede hacer qué" — ver el docstring de ese
módulo). Aquí no se duplica ninguna lógica de roles: cada clase solo
traduce una comprobación del dominio al contrato de DRF
`has_object_permission(request, view, obj)`.

`obj` tiene que ser ya el `Paciente` correspondiente. Si una vista
necesita resolver el paciente a partir de un objeto anidado (por ejemplo,
una `Medicacion` o un `Horario`), esa resolución es cosa suya — este
módulo no la hace.
"""
from rest_framework.permissions import BasePermission

from apps.pacientes.permissions import (
    es_cuidador,
    es_principal,
    paciente_activo,
    puede_registrar,
    relacion_activa,
)


class EsCuidadorDelPaciente(BasePermission):
    """Deja pasar a cualquier cuidador activo del paciente, o al propio
    paciente. Pensada para accesos de solo lectura."""

    def has_object_permission(self, request, view, obj):
        return (
            relacion_activa(request.user, obj) is not None
            or obj.usuario_id == request.user.id
        )


class EsCuidadorActivo(BasePermission):
    """Deja pasar a cualquier cuidador activo (principal o secundario),
    pero nunca al propio paciente.

    Hace falta para cosas como el CRUD de `Cita`, donde la matriz de
    permisos da acceso de escritura a los dos roles de cuidador a la vez
    que deja al paciente en solo lectura — más estricta que
    `EsCuidadorDelPaciente` (que también deja pasar al paciente) y más
    permisiva que `EsCuidadorPrincipal` (solo el principal)."""

    def has_object_permission(self, request, view, obj):
        return es_cuidador(request.user, obj)


class EsCuidadorPrincipal(BasePermission):
    """Solo deja pasar al cuidador principal activo del paciente."""

    def has_object_permission(self, request, view, obj):
        return es_principal(request.user, obj)


class PuedeRegistrar(BasePermission):
    """Deja pasar a quien pueda registrar actividad de cuidado (tomas,
    notas...): cualquier cuidador activo, o el propio paciente cuando
    tiene permiso para autogestionarse."""

    def has_object_permission(self, request, view, obj):
        return puede_registrar(request.user, obj)


class PacienteActivo(BasePermission):
    """Bloquea crear una nueva Medicacion/Nota/Cita/RegistroToma si el
    paciente está archivado (`Paciente.activo=False`).

    Se combina con una clase de rol en los endpoints de CREACIÓN, por
    ejemplo:
    `permission_classes = [IsAuthenticated, EsCuidadorPrincipal, PacienteActivo]`
    Nunca se pone en un endpoint de solo lectura: archivar a un paciente
    no debe quitarle a nadie el acceso a su historial ya existente.
    """

    message = "No se puede crear: el paciente está archivado."

    def has_object_permission(self, request, view, obj):
        return paciente_activo(obj)
