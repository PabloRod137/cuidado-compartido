"""DRF object-level permission classes for the pacientes app.

These are thin wrappers around the domain-logic functions in
`permissions.py` (the single source of truth for "can this user act on
this patient" — see that module's docstring). No permission logic is
duplicated here; each class only translates a domain check into DRF's
`has_object_permission(request, view, obj)` contract.

`obj` must already be the relevant `Paciente` instance. Views that need
to resolve a `Paciente` from a nested object (e.g. a `Medicacion` or
`Horario`) are responsible for that resolution themselves — this module
does not do it.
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
    """Allows any active caregiver of the patient, or the patient
    themself, to access `obj` (a `Paciente`)."""

    def has_object_permission(self, request, view, obj):
        return (
            relacion_activa(request.user, obj) is not None
            or obj.usuario_id == request.user.id
        )


class EsCuidadorActivo(BasePermission):
    """Allows any active caregiver of the patient (principal or
    secundario) -- but never the patient themself.

    Needed for actions like CRUD on `Cita`, where the spec's permission
    matrix grants write access to both caregiver roles while explicitly
    restricting the patient to read-only, which is stricter than
    `EsCuidadorDelPaciente` (also allows the patient) and looser than
    `EsCuidadorPrincipal` (principal only)."""

    def has_object_permission(self, request, view, obj):
        return es_cuidador(request.user, obj)


class EsCuidadorPrincipal(BasePermission):
    """Allows only the patient's active principal caregiver."""

    def has_object_permission(self, request, view, obj):
        return es_principal(request.user, obj)


class PuedeRegistrar(BasePermission):
    """Allows whoever may register care activity (tomas, notas, etc.)
    for the patient: any active caregiver, or the patient themself when
    they are allowed to self-manage."""

    def has_object_permission(self, request, view, obj):
        return puede_registrar(request.user, obj)


class PacienteActivo(BasePermission):
    """Blocks creating a new Medicacion/Nota/Cita/RegistroToma for an
    archived (`Paciente.activo=False`) patient.

    Meant to be composed alongside a role permission class on
    CREATE-only endpoints -- e.g.
    `permission_classes = [IsAuthenticated, EsCuidadorPrincipal, PacienteActivo]`
    -- never on a GET/read endpoint: archiving a patient must not take
    away read access to their existing history.
    """

    message = "No se puede crear: el paciente está archivado."

    def has_object_permission(self, request, view, obj):
        return paciente_activo(obj)
