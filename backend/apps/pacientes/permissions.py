"""Domain permission helpers for the pacientes app.

Every permission check in this project must go through `RelacionCuidado`
(never only the UI) — see the plan's Global Constraints. These functions
are the single source of truth for "can this user act on this patient".
"""
from apps.pacientes.models import LogAuditoria, RelacionCuidado


def relacion_activa(user, paciente):
    """Return the active RelacionCuidado linking `user` as caregiver of
    `paciente`, or None if there isn't one."""
    return RelacionCuidado.objects.filter(
        cuidador=user, paciente=paciente, activo=True
    ).first()


def es_principal(user, paciente):
    """True if `user` is the active principal caregiver of `paciente`."""
    relacion = relacion_activa(user, paciente)
    return relacion is not None and relacion.rol == RelacionCuidado.Rol.PRINCIPAL


def es_cuidador(user, paciente):
    """True if `user` has any active caregiver relationship (principal or
    secondary) with `paciente`."""
    return relacion_activa(user, paciente) is not None


def puede_registrar(user, paciente):
    """True if `user` may register care activity (tomas, notas, etc.) for
    `paciente`: any active caregiver, or the patient themself when they
    are allowed to self-manage."""
    if es_cuidador(user, paciente):
        return True
    es_el_propio_paciente = paciente.usuario_id == user.id
    return es_el_propio_paciente and paciente.puede_autogestionarse


def paciente_activo(paciente):
    """True unless `paciente` has been archived (`Paciente.activo=False`).

    Reused by write-permission checks on CREATE-only actions (new
    Medicacion/Nota/Cita/RegistroToma rows) that must be blocked for an
    archived patient, while leaving all read access -- and existing
    update/delete endpoints not listed in that rule -- unaffected.
    """
    return paciente.activo


def registrar_auditoria(actor, paciente, accion, detalle=""):
    """Append a LogAuditoria row recording that `actor` performed `accion`
    on `paciente`. Call this for every sensitive action; no other code should
    create LogAuditoria rows directly."""
    return LogAuditoria.objects.create(
        actor=actor, paciente=paciente, accion=accion, detalle=detalle
    )


class RevocarUltimoPrincipalError(Exception):
    """Raised by `revocar_relacion` when revoking a `RelacionCuidado`
    would leave its `Paciente` with zero active principal cuidadores --
    a self-lockout that would make the patient permanently
    unmanageable (nobody left who could invite a new principal, change
    autonomía, or archive/un-archive the record)."""


def revocar_relacion(relacion):
    """Sets `relacion.activo = False`, unless doing so would leave
    `relacion.paciente` with no active principal `RelacionCuidado` at
    all -- in which case this raises `RevocarUltimoPrincipalError`
    instead of applying the change. Never deletes the row.

    Single source of truth for this guard, shared by the API
    (`views_api.RelacionRevocarView`) and the template action
    (`apps.pacientes.views.CuidadorRevocarView`) -- never reimplemented
    at either call site.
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
