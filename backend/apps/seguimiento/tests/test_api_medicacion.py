"""API tests for the Medicacion/Horario endpoints in apps.seguimiento.

Review Focus (see the task brief): CRUD on medicacion/horarios is
principal-only (spec §5 permission matrix), while GET/list is open to any
active cuidador (principal or secundario) or the patient themself. Also
covers cross-patient isolation, consistent with every other API task in
this project.
"""
import datetime

import pytest

from apps.pacientes.models import RelacionCuidado
from apps.pacientes.tests.factories import PacienteFactory, UserFactory
from apps.seguimiento.models import Horario, Medicacion, RegistroToma
from apps.seguimiento.tests.factories import HorarioFactory, MedicacionFactory


def _make_principal(paciente):
    principal = UserFactory()
    RelacionCuidado.objects.create(
        cuidador=principal,
        paciente=paciente,
        rol=RelacionCuidado.Rol.PRINCIPAL,
        activo=True,
    )
    return principal


def _make_secundario(paciente, activo=True):
    secundario = UserFactory()
    RelacionCuidado.objects.create(
        cuidador=secundario,
        paciente=paciente,
        rol=RelacionCuidado.Rol.SECUNDARIO,
        activo=activo,
    )
    return secundario


# -- POST /api/pacientes/<id>/medicacion/ ------------------------------------


@pytest.mark.django_db
def test_principal_can_create_medicacion_with_nested_horarios(api_client):
    paciente = PacienteFactory()
    principal = _make_principal(paciente)
    api_client.force_authenticate(principal)

    resp = api_client.post(
        f"/api/pacientes/{paciente.id}/medicacion/",
        {
            "farmaco": "Metformina",
            "dosis": "500mg",
            "fecha_inicio": "2026-01-01",
            "fecha_fin": None,
            "activa": True,
            "horarios": [{"hora": "08:00"}, {"hora": "20:00"}],
        },
        format="json",
    )

    assert resp.status_code == 201
    medicacion = Medicacion.objects.get(pk=resp.data["id"])
    assert medicacion.paciente_id == paciente.id
    assert medicacion.farmaco == "Metformina"
    assert Horario.objects.filter(medicacion=medicacion).count() == 2


@pytest.mark.django_db
def test_secundario_cannot_create_medicacion(api_client):
    paciente = PacienteFactory()
    secundario = _make_secundario(paciente)
    api_client.force_authenticate(secundario)

    resp = api_client.post(
        f"/api/pacientes/{paciente.id}/medicacion/",
        {
            "farmaco": "Metformina",
            "dosis": "500mg",
            "fecha_inicio": "2026-01-01",
            "horarios": [{"hora": "08:00"}],
        },
        format="json",
    )

    assert resp.status_code == 403
    assert not Medicacion.objects.filter(paciente=paciente).exists()


@pytest.mark.django_db
def test_patient_cannot_create_medicacion_for_themself(api_client):
    paciente = PacienteFactory()
    api_client.force_authenticate(paciente.usuario)

    resp = api_client.post(
        f"/api/pacientes/{paciente.id}/medicacion/",
        {"farmaco": "Metformina", "dosis": "500mg", "fecha_inicio": "2026-01-01"},
        format="json",
    )

    assert resp.status_code == 403


@pytest.mark.django_db
def test_create_medicacion_requires_authentication(api_client):
    paciente = PacienteFactory()

    resp = api_client.post(
        f"/api/pacientes/{paciente.id}/medicacion/",
        {"farmaco": "Metformina", "dosis": "500mg", "fecha_inicio": "2026-01-01"},
        format="json",
    )

    assert resp.status_code in (401, 403)


@pytest.mark.django_db
def test_cuidador_of_other_patient_cannot_create_medicacion(api_client):
    """Cross-patient isolation: a principal of patient A must not be able
    to create medicacion for patient B."""
    paciente_a = PacienteFactory()
    paciente_b = PacienteFactory()
    principal_de_a = _make_principal(paciente_a)
    api_client.force_authenticate(principal_de_a)

    resp = api_client.post(
        f"/api/pacientes/{paciente_b.id}/medicacion/",
        {"farmaco": "Metformina", "dosis": "500mg", "fecha_inicio": "2026-01-01"},
        format="json",
    )

    assert resp.status_code in (403, 404)
    assert not Medicacion.objects.filter(paciente=paciente_b).exists()


@pytest.mark.django_db
def test_cannot_create_medicacion_for_archived_patient(api_client):
    """Review Focus (finding 6 of the final review): archiving a
    patient (`Paciente.activo=False`) must actually block new writes,
    not just be a flag nobody checks."""
    paciente = PacienteFactory(activo=False)
    principal = _make_principal(paciente)
    api_client.force_authenticate(principal)

    resp = api_client.post(
        f"/api/pacientes/{paciente.id}/medicacion/",
        {"farmaco": "Metformina", "dosis": "500mg", "fecha_inicio": "2026-01-01"},
        format="json",
    )

    assert resp.status_code in (400, 403)
    assert not Medicacion.objects.filter(paciente=paciente).exists()


@pytest.mark.django_db
def test_can_still_list_medicacion_for_archived_patient(api_client):
    """Read access to an archived patient's history is unaffected."""
    paciente = PacienteFactory(activo=False)
    principal = _make_principal(paciente)
    MedicacionFactory(paciente=paciente)
    api_client.force_authenticate(principal)

    resp = api_client.get(f"/api/pacientes/{paciente.id}/medicacion/")

    assert resp.status_code == 200
    assert len(resp.data) == 1


# -- GET /api/pacientes/<id>/medicacion/ -------------------------------------


@pytest.mark.django_db
def test_secundario_can_list_medicacion(api_client):
    paciente = PacienteFactory()
    secundario = _make_secundario(paciente)
    MedicacionFactory(paciente=paciente)
    api_client.force_authenticate(secundario)

    resp = api_client.get(f"/api/pacientes/{paciente.id}/medicacion/")

    assert resp.status_code == 200
    assert len(resp.data) == 1


@pytest.mark.django_db
def test_patient_can_list_their_own_medicacion(api_client):
    paciente = PacienteFactory()
    MedicacionFactory(paciente=paciente)
    api_client.force_authenticate(paciente.usuario)

    resp = api_client.get(f"/api/pacientes/{paciente.id}/medicacion/")

    assert resp.status_code == 200
    assert len(resp.data) == 1


@pytest.mark.django_db
def test_revoked_secundario_cannot_list_medicacion(api_client):
    paciente = PacienteFactory()
    secundario = _make_secundario(paciente, activo=False)
    api_client.force_authenticate(secundario)

    resp = api_client.get(f"/api/pacientes/{paciente.id}/medicacion/")

    assert resp.status_code in (403, 404)


@pytest.mark.django_db
def test_cuidador_of_other_patient_cannot_list_medicacion(api_client):
    paciente_a = PacienteFactory()
    paciente_b = PacienteFactory()
    MedicacionFactory(paciente=paciente_b, farmaco="Secreto")
    principal_de_a = _make_principal(paciente_a)
    api_client.force_authenticate(principal_de_a)

    resp = api_client.get(f"/api/pacientes/{paciente_b.id}/medicacion/")

    assert resp.status_code in (403, 404)


# -- PATCH /api/medicacion/<id>/ ---------------------------------------------


@pytest.mark.django_db
def test_principal_can_update_medicacion(api_client):
    paciente = PacienteFactory()
    principal = _make_principal(paciente)
    medicacion = MedicacionFactory(paciente=paciente, farmaco="Viejo")
    api_client.force_authenticate(principal)

    resp = api_client.patch(
        f"/api/medicacion/{medicacion.id}/", {"farmaco": "Nuevo"}, format="json"
    )

    assert resp.status_code == 200
    medicacion.refresh_from_db()
    assert medicacion.farmaco == "Nuevo"


@pytest.mark.django_db
def test_secundario_cannot_update_medicacion(api_client):
    paciente = PacienteFactory()
    secundario = _make_secundario(paciente)
    medicacion = MedicacionFactory(paciente=paciente, farmaco="Viejo")
    api_client.force_authenticate(secundario)

    resp = api_client.patch(
        f"/api/medicacion/{medicacion.id}/", {"farmaco": "Nuevo"}, format="json"
    )

    assert resp.status_code == 403
    medicacion.refresh_from_db()
    assert medicacion.farmaco == "Viejo"


@pytest.mark.django_db
def test_principal_of_other_patient_cannot_update_medicacion(api_client):
    paciente_a = PacienteFactory()
    paciente_b = PacienteFactory()
    medicacion_b = MedicacionFactory(paciente=paciente_b, farmaco="Viejo")
    principal_de_a = _make_principal(paciente_a)
    api_client.force_authenticate(principal_de_a)

    resp = api_client.patch(
        f"/api/medicacion/{medicacion_b.id}/", {"farmaco": "Nuevo"}, format="json"
    )

    assert resp.status_code in (403, 404)
    medicacion_b.refresh_from_db()
    assert medicacion_b.farmaco == "Viejo"


@pytest.mark.django_db
def test_update_medicacion_rejects_removing_horario_with_history(api_client):
    """Review Focus (finding 3 of the final review): replacing the
    nested `horarios` list tries to delete every existing `Horario`
    first -- deleting one that still has `RegistroToma` history raises
    `ProtectedError`. This must come back as a clean 409, not a 500, and
    -- since it happens in the same request as the `dosis` change --
    that `dosis` change must NOT be partially committed."""
    paciente = PacienteFactory()
    principal = _make_principal(paciente)
    medicacion = MedicacionFactory(paciente=paciente, dosis="Vieja dosis")
    horario_con_historial = HorarioFactory(medicacion=medicacion)
    RegistroToma.objects.create(
        horario=horario_con_historial,
        fecha=datetime.date.today(),
        registrado_por=principal,
    )
    api_client.force_authenticate(principal)

    resp = api_client.patch(
        f"/api/medicacion/{medicacion.id}/",
        {"dosis": "Nueva dosis", "horarios": []},
        format="json",
    )

    assert resp.status_code == 409
    medicacion.refresh_from_db()
    assert medicacion.dosis == "Vieja dosis"
    assert Horario.objects.filter(pk=horario_con_historial.id).exists()


@pytest.mark.django_db
def test_update_medicacion_without_touching_horarios_still_works(api_client):
    """Sanity check alongside the transaction fix above: a plain field
    update with no `horarios` key must still succeed normally."""
    paciente = PacienteFactory()
    principal = _make_principal(paciente)
    medicacion = MedicacionFactory(paciente=paciente, dosis="Vieja dosis")
    HorarioFactory(medicacion=medicacion)
    api_client.force_authenticate(principal)

    resp = api_client.patch(
        f"/api/medicacion/{medicacion.id}/", {"dosis": "Nueva dosis"}, format="json"
    )

    assert resp.status_code == 200
    medicacion.refresh_from_db()
    assert medicacion.dosis == "Nueva dosis"


# -- DELETE /api/medicacion/<id>/ --------------------------------------------


@pytest.mark.django_db
def test_principal_can_delete_medicacion(api_client):
    paciente = PacienteFactory()
    principal = _make_principal(paciente)
    medicacion = MedicacionFactory(paciente=paciente)
    api_client.force_authenticate(principal)

    resp = api_client.delete(f"/api/medicacion/{medicacion.id}/")

    assert resp.status_code == 204
    assert not Medicacion.objects.filter(pk=medicacion.id).exists()


@pytest.mark.django_db
def test_delete_medicacion_with_horarios_returns_conflict(api_client):
    paciente = PacienteFactory()
    principal = _make_principal(paciente)
    medicacion = MedicacionFactory(paciente=paciente)
    horario = HorarioFactory(medicacion=medicacion)
    api_client.force_authenticate(principal)

    resp = api_client.delete(f"/api/medicacion/{medicacion.id}/")

    assert resp.status_code == 409
    assert Medicacion.objects.filter(pk=medicacion.id).exists()
    assert Horario.objects.filter(pk=horario.id).exists()


@pytest.mark.django_db
def test_secundario_cannot_delete_medicacion(api_client):
    paciente = PacienteFactory()
    secundario = _make_secundario(paciente)
    medicacion = MedicacionFactory(paciente=paciente)
    api_client.force_authenticate(secundario)

    resp = api_client.delete(f"/api/medicacion/{medicacion.id}/")

    assert resp.status_code == 403
    assert Medicacion.objects.filter(pk=medicacion.id).exists()
