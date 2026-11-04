"""Mixins para las vistas de plantilla (no-API) que necesitan comprobar
permisos sobre un `Paciente`.

Esto es el equivalente, para las vistas con plantillas Django, de lo que
`api_permissions.py` es para la API DRF: en los dos sitios la decisión de
"¿puede este usuario hacer esto?" pasa SIEMPRE por las funciones de
`permissions.py` (`es_principal`, `es_cuidador`, `puede_registrar`...),
nunca se reimplementa la lógica de roles aquí. Así solo hay un sitio
donde se puede equivocar uno con las reglas de negocio.

Antes estas clases estaban duplicadas literalmente en `apps/seguimiento/
views.py` y en `apps/panel/views.py` (cada app definía su propia copia
de `PacienteEnPkMixin` y `EsCuidadorDelPacienteMixin`). Las centralizamos
aquí para que ambas apps importen la misma implementación -- si mañana
cambia una regla de permisos, solo hay que tocarla en un sitio.
"""
from django.contrib.auth.mixins import UserPassesTestMixin
from django.shortcuts import get_object_or_404

from apps.pacientes.models import Paciente
from apps.pacientes.permissions import es_cuidador, es_principal, puede_registrar


class PacienteEnPkMixin:
    """Resuelve el `Paciente` directamente desde el `pk` de la URL."""

    def get_paciente(self):
        if not hasattr(self, "_paciente"):
            self._paciente = get_object_or_404(Paciente, pk=self.kwargs["pk"])
        return self._paciente


class BaseAccesoPacienteMixin(UserPassesTestMixin):
    """Deniega a los usuarios anónimos (esto va siempre junto a
    `LoginRequiredMixin`) y, si no, delega en `tiene_permiso`, que cada
    subclase define como una llamada directa a una función de
    `apps.pacientes.permissions`."""

    def test_func(self):
        if not self.request.user.is_authenticated:
            return False
        return self.tiene_permiso(self.request.user, self.get_paciente())


class EsPrincipalMixin(BaseAccesoPacienteMixin):
    """Solo el cuidador principal -- gestión de medicación/horarios."""

    def tiene_permiso(self, user, paciente):
        return es_principal(user, paciente)


class EsCuidadorMixin(BaseAccesoPacienteMixin):
    """Cualquier cuidador activo (principal o secundario), nunca el
    propio paciente -- gestión de citas."""

    def tiene_permiso(self, user, paciente):
        return es_cuidador(user, paciente)


class PuedeRegistrarMixin(BaseAccesoPacienteMixin):
    """Cualquier cuidador activo, o el propio paciente si es autónomo --
    crear una nota o registrar una toma."""

    def tiene_permiso(self, user, paciente):
        return puede_registrar(user, paciente)


class EsCuidadorDelPacienteMixin(BaseAccesoPacienteMixin):
    """Cualquier cuidador activo, o el propio paciente -- acceso de solo
    lectura (la vista de seguimiento agregada, el informe, el panel)."""

    def tiene_permiso(self, user, paciente):
        return es_cuidador(user, paciente) or paciente.usuario_id == user.id


class RequierePacienteActivoMixin:
    """Mixin SOLO para vistas de creación: exige además que el paciente
    no esté archivado (`Paciente.activo=False`), por encima de lo que ya
    comprueba el otro mixin de permisos.

    Tiene que ir ANTES que el mixin de rol en la lista de clases base,
    para que `self.tiene_permiso` se resuelva aquí primero;
    `super().tiene_permiso(...)` llama entonces al chequeo de rol
    siguiendo el MRO normal de Python. Es el equivalente, en plantillas,
    del permiso `PacienteActivo` de la API (`apps.pacientes.
    api_permissions`), compuesto de la misma forma y sobre los mismos
    endpoints de creación -- nunca en vistas de edición/borrado o de
    solo lectura, para que archivar a un paciente no le quite a nadie el
    acceso a su historial ya existente.
    """

    def tiene_permiso(self, user, paciente):
        return paciente.activo and super().tiene_permiso(user, paciente)
