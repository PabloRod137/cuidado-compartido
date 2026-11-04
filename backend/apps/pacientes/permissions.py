"""Funciones de permisos del dominio para la app pacientes.

Todo control de acceso del proyecto pasa por aquí, nunca solo por lo que
se oculta o se muestra en la interfaz (una plantilla sin un enlace de
"editar" no es seguridad real, solo un atajo de UX). Estas funciones son
la única fuente de verdad sobre "qué puede hacer este usuario con este
paciente concreto" — tanto la API (api_permissions.py) como las vistas de
plantilla (views.py) llaman a estas mismas funciones en vez de reimplementar
la lógica de roles cada una por su cuenta.
"""
from apps.pacientes.models import LogAuditoria, RelacionCuidado


def relacion_activa(user, paciente):
    """Devuelve la RelacionCuidado activa de `user` sobre `paciente`, o
    None si no existe ninguna (porque nunca ha sido su cuidador, o porque
    se la revocaron)."""
    return RelacionCuidado.objects.filter(
        cuidador=user, paciente=paciente, activo=True
    ).first()


def es_principal(user, paciente):
    """True si `user` es cuidador PRINCIPAL activo de `paciente`."""
    relacion = relacion_activa(user, paciente)
    return relacion is not None and relacion.rol == RelacionCuidado.Rol.PRINCIPAL


def es_cuidador(user, paciente):
    """True si `user` tiene cualquier relación de cuidado activa con
    `paciente`, sea principal o secundario."""
    return relacion_activa(user, paciente) is not None


def puede_registrar(user, paciente):
    """True si `user` puede registrar actividad de cuidado (tomas, notas...)
    sobre `paciente`.

    Hay dos caminos para que esto sea True, y el orden importa: primero se
    comprueba si `user` es cualquier cuidador activo (da igual la autonomía
    del paciente, un cuidador siempre puede registrar). Solo si eso falla
    se mira si quien pregunta es el propio paciente actuando sobre sí
    mismo, y en ese caso SÍ depende de `puede_autogestionarse` — un
    paciente que no puede autogestionarse nunca pasa este segundo check.
    Esta es la pieza que de verdad distingue el proyecto: no basta con
    comprobar el rol, hay que comprobar el rol sobre ESTE paciente en
    concreto y, si es el propio paciente, también su autonomía.
    """
    if es_cuidador(user, paciente):
        return True
    es_el_propio_paciente = paciente.usuario_id == user.id
    return es_el_propio_paciente and paciente.puede_autogestionarse


def paciente_activo(paciente):
    """True salvo que el paciente esté archivado (`Paciente.activo=False`).

    Se usa en los permisos de creación (nueva Medicacion/Nota/Cita/
    RegistroToma): un paciente archivado significa que el cuidado ha
    terminado, así que no tiene sentido seguir añadiendo registros nuevos.
    La lectura del historial, en cambio, sigue abierta siempre — archivar
    no es borrar, es dejar de añadir cosas nuevas.
    """
    return paciente.activo


def registrar_auditoria(actor, paciente, accion, detalle=""):
    """Crea una fila de LogAuditoria dejando constancia de que `actor`
    hizo `accion` sobre `paciente`. Se llama desde cada acción sensible;
    ninguna otra parte del código debería crear estas filas a mano."""
    return LogAuditoria.objects.create(
        actor=actor, paciente=paciente, accion=accion, detalle=detalle
    )


class RevocarUltimoPrincipalError(Exception):
    """`revocar_relacion` la lanza cuando revocar dejaría al paciente sin
    ningún cuidador principal activo. Sin esto, alguien podría quitarse a
    sí mismo (o al único principal que queda) y dejar al paciente
    "huérfano": nadie con permiso para invitar a otro cuidador, cambiar
    su autonomía ni archivar la ficha. Es un bloqueo sin salida que hay
    que evitar en el propio momento de la revocación, no arreglar después."""


def revocar_relacion(relacion):
    """Pone `relacion.activo = False`, salvo que eso deje a
    `relacion.paciente` sin ningún cuidador principal activo — en ese caso
    lanza `RevocarUltimoPrincipalError` y no toca nada. Nunca borra la
    fila: el historial de quién hizo qué debe sobrevivir a una revocación.

    Esta función es la única fuente de verdad para esa comprobación: tanto
    la API (`views_api.RelacionRevocarView`) como la acción de la
    plantilla (`apps.pacientes.views.CuidadorRevocarView`) la llaman en
    vez de repetir la lógica cada una por su lado.
    """
    if relacion.rol == RelacionCuidado.Rol.PRINCIPAL:
        quedaria_otro_principal = (
            RelacionCuidado.objects.filter(
                paciente=relacion.paciente,
                rol=RelacionCuidado.Rol.PRINCIPAL,
                activo=True,
            )
            .exclude(pk=relacion.pk)
            .exists()
        )
        if not quedaria_otro_principal:
            raise RevocarUltimoPrincipalError(
                "No se puede revocar: el paciente quedaría sin ningún "
                "cuidador principal activo."
            )

    relacion.activo = False
    relacion.save(update_fields=["activo"])
