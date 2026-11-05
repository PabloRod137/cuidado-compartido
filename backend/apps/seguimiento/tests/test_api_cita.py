"""Tests de API para los endpoints de Cita en apps.seguimiento.

Foco de revisión (ver el enunciado de la tarea): a diferencia de
medicación (CRUD solo para el principal), tanto el cuidador principal
como el secundario pueden crear/actualizar/borrar una Cita (matriz de
permisos del §5 del spec) -- el paciente se queda restringido a GET/
listar y nunca debe poder crear, editar ni borrar una, ni siquiera cuando
es autónomo (`puede_autogestionarse=True`). También cubre el aislamiento
entre pacientes distintos, igual que el resto de tareas de API de este
proyecto.
"""
import pytest

from apps.pacientes.models import RelacionCuidado
from apps.pacientes.tests.factories import PacienteFactory, UserFactory
from apps.seguimiento.models import Cita
from apps.seguimiento.tests.factories import CitaFactory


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


# -- POST /api/pacientes/<id>/citas/ ------------------------------------------


@pytest.mark.django_db
def test_cannot_create_cita_for_archived_patient(api_client):
    """Foco de revisión (finding 6 de la revisión final): archivar un
    paciente (`Paciente.activo=False`) tiene que bloquear de verdad las
    escrituras nuevas."""
    paciente = PacienteFactory(activo=False)
    principal = _make_principal(paciente)
    api_client.force_authenticate(principal)

    resp = api_client.post(
        f"/api/pacientes/{paciente.id}/citas/",
        {"motivo": "Revision", "fecha_hora": "2026-12-01T10:00"},
        format="json",
    )

    assert resp.status_code in (400, 403)
    assert not Cita.objects.filter(paciente=paciente).exists()


@pytest.mark.django_db
def test_can_still_list_citas_for_archived_patient(api_client):
    paciente = PacienteFactory(activo=False)
    principal = _make_principal(paciente)
    CitaFactory(paciente=paciente)
    api_client.force_authenticate(principal)

    resp = api_client.get(f"/api/pacientes/{paciente.id}/citas/")

    assert resp.status_code == 200
    assert len(resp.data) == 1


@pytest.mark.django_db
def test_principal_can_create_cita(api_client):
    paciente = PacienteFactory()
    principal = _make_principal(paciente)
    api_client.force_authenticate(principal)

    resp = api_client.post(
        f"/api/pacientes/{paciente.id}/citas/",
        {
            "motivo": "Revision cardiologia",
            "fecha_hora": "2026-12-01T10:00:00Z",
            "lugar": "Hospital Central",
            "acompana": "Hija",
        },
        format="json",
    )

    assert resp.status_code == 201
    cita = Cita.objects.get(pk=resp.data["id"])
    assert cita.paciente_id == paciente.id
    assert cita.motivo == "Revision cardiologia"


@pytest.mark.django_db
def test_secundario_can_create_cita(api_client):
    paciente = PacienteFactory()
    secundario = _make_secundario(paciente)
    api_client.force_authenticate(secundario)

    resp = api_client.post(
        f"/api/pacientes/{paciente.id}/citas/",
        {
            "motivo": "Analisis de sangre",
            "fecha_hora": "2026-12-02T09:30:00Z",
        },
        format="json",
    )

    assert resp.status_code == 201
    cita = Cita.objects.get(pk=resp.data["id"])
    assert cita.paciente_id == paciente.id


@pytest.mark.django_db
def test_patient_cannot_create_cita(api_client):
    paciente = PacienteFactory(puede_autogestionarse=True)
    api_client.force_authenticate(paciente.usuario)

    resp = api_client.post(
        f"/api/pacientes/{paciente.id}/citas/",
        {"motivo": "Cita propia", "fecha_hora": "2026-12-03T10:00:00Z"},
        format="json",
    )

    assert resp.status_code == 403
    assert not Cita.objects.filter(paciente=paciente).exists()


@pytest.mark.django_db
def test_revoked_secundario_cannot_create_cita(api_client):
    paciente = PacienteFactory()
    secundario = _make_secundario(paciente, activo=False)
    api_client.force_authenticate(secundario)

    resp = api_client.post(
        f"/api/pacientes/{paciente.id}/citas/",
        {"motivo": "No deberia poder", "fecha_hora": "2026-12-03T10:00:00Z"},
        format="json",
    )

    assert resp.status_code in (403, 404)
    assert not Cita.objects.filter(paciente=paciente).exists()


@pytest.mark.django_db
def test_unrelated_user_cannot_create_cita(api_client):
    paciente = PacienteFactory()
    unrelated = UserFactory()
    api_client.force_authenticate(unrelated)

    resp = api_client.post(
        f"/api/pacientes/{paciente.id}/citas/",
        {"motivo": "No deberia poder", "fecha_hora": "2026-12-03T10:00:00Z"},
        format="json",
    )

    assert resp.status_code in (403, 404)
    assert not Cita.objects.filter(paciente=paciente).exists()


@pytest.mark.django_db
def test_create_cita_requires_authentication(api_client):
    paciente = PacienteFactory()

    resp = api_client.post(
        f"/api/pacientes/{paciente.id}/citas/",
        {"motivo": "Cita", "fecha_hora": "2026-12-03T10:00:00Z"},
        format="json",
    )

    assert resp.status_code in (401, 403)


@pytest.mark.django_db
def test_cuidador_of_other_patient_cannot_create_cita(api_client):
    paciente_a = PacienteFactory()
    paciente_b = PacienteFactory()
    principal_de_a = _make_principal(paciente_a)
    api_client.force_authenticate(principal_de_a)

    resp = api_client.post(
        f"/api/pacientes/{paciente_b.id}/citas/",
        {"motivo": "Cita", "fecha_hora": "2026-12-03T10:00:00Z"},
        format="json",
    )

    assert resp.status_code in (403, 404)
    assert not Cita.objects.filter(paciente=paciente_b).exists()


# -- GET /api/pacientes/<id>/citas/ -------------------------------------------


@pytest.mark.django_db
def test_secundario_can_list_citas(api_client):
    paciente = PacienteFactory()
    secundario = _make_secundario(paciente)
    CitaFactory(paciente=paciente)
    api_client.force_authenticate(secundario)

    resp = api_client.get(f"/api/pacientes/{paciente.id}/citas/")

    assert resp.status_code == 200
    assert len(resp.data) == 1


@pytest.mark.django_db
def test_patient_can_list_their_own_citas(api_client):
    paciente = PacienteFactory()
    CitaFactory(paciente=paciente)
    api_client.force_authenticate(paciente.usuario)

    resp = api_client.get(f"/api/pacientes/{paciente.id}/citas/")

    assert resp.status_code == 200
    assert len(resp.data) == 1


@pytest.mark.django_db
def test_cuidador_of_other_patient_cannot_list_citas(api_client):
    paciente_a = PacienteFactory()
    paciente_b = PacienteFactory()
    CitaFactory(paciente=paciente_b, motivo="Secreto")
    principal_de_a = _make_principal(paciente_a)
    api_client.force_authenticate(principal_de_a)

    resp = api_client.get(f"/api/pacientes/{paciente_b.id}/citas/")

    assert resp.status_code in (403, 404)


# -- PATCH /api/citas/<id>/ ---------------------------------------------------


@pytest.mark.django_db
def test_principal_can_update_cita(api_client):
    paciente = PacienteFactory()
    principal = _make_principal(paciente)
    cita = CitaFactory(paciente=paciente, motivo="Viejo")
    api_client.force_authenticate(principal)

    resp = api_client.patch(
        f"/api/citas/{cita.id}/", {"motivo": "Nuevo"}, format="json"
    )

    assert resp.status_code == 200
    cita.refresh_from_db()
    assert cita.motivo == "Nuevo"


@pytest.mark.django_db
def test_secundario_can_update_cita(api_client):
    paciente = PacienteFactory()
    secundario = _make_secundario(paciente)
    cita = CitaFactory(paciente=paciente, motivo="Viejo")
    api_client.force_authenticate(secundario)

    resp = api_client.patch(
        f"/api/citas/{cita.id}/", {"motivo": "Nuevo"}, format="json"
    )

    assert resp.status_code == 200
    cita.refresh_from_db()
    assert cita.motivo == "Nuevo"


@pytest.mark.django_db
def test_patient_cannot_update_own_cita(api_client):
    paciente = PacienteFactory(puede_autogestionarse=True)
    cita = CitaFactory(paciente=paciente, motivo="Viejo")
    api_client.force_authenticate(paciente.usuario)

    resp = api_client.patch(
        f"/api/citas/{cita.id}/", {"motivo": "Nuevo"}, format="json"
    )

    assert resp.status_code == 403
    cita.refresh_from_db()
    assert cita.motivo == "Viejo"


@pytest.mark.django_db
def test_principal_of_other_patient_cannot_update_cita(api_client):
    paciente_a = PacienteFactory()
    paciente_b = PacienteFactory()
    cita_b = CitaFactory(paciente=paciente_b, motivo="Viejo")
    principal_de_a = _make_principal(paciente_a)
    api_client.force_authenticate(principal_de_a)

    resp = api_client.patch(
        f"/api/citas/{cita_b.id}/", {"motivo": "Nuevo"}, format="json"
    )

    assert resp.status_code in (403, 404)
    cita_b.refresh_from_db()
    assert cita_b.motivo == "Viejo"


# -- DELETE /api/citas/<id>/ --------------------------------------------------


@pytest.mark.django_db
def test_principal_can_delete_cita(api_client):
    paciente = PacienteFactory()
    principal = _make_principal(paciente)
    cita = CitaFactory(paciente=paciente)
    api_client.force_authenticate(principal)

    resp = api_client.delete(f"/api/citas/{cita.id}/")

    assert resp.status_code == 204
    assert not Cita.objects.filter(pk=cita.id).exists()


@pytest.mark.django_db
def test_secundario_can_delete_cita(api_client):
    paciente = PacienteFactory()
    secundario = _make_secundario(paciente)
    cita = CitaFactory(paciente=paciente)
    api_client.force_authenticate(secundario)

    resp = api_client.delete(f"/api/citas/{cita.id}/")

    assert resp.status_code == 204
    assert not Cita.objects.filter(pk=cita.id).exists()


@pytest.mark.django_db
def test_patient_cannot_delete_own_cita(api_client):
    paciente = PacienteFactory(puede_autogestionarse=True)
    cita = CitaFactory(paciente=paciente)
    api_client.force_authenticate(paciente.usuario)

    resp = api_client.delete(f"/api/citas/{cita.id}/")

    assert resp.status_code == 403
    assert Cita.objects.filter(pk=cita.id).exists()


@pytest.mark.django_db
def test_principal_of_other_patient_cannot_delete_cita(api_client):
    paciente_a = PacienteFactory()
    paciente_b = PacienteFactory()
    cita_b = CitaFactory(paciente=paciente_b)
    principal_de_a = _make_principal(paciente_a)
    api_client.force_authenticate(principal_de_a)

    resp = api_client.delete(f"/api/citas/{cita_b.id}/")

    assert resp.status_code in (403, 404)
    assert Cita.objects.filter(pk=cita_b.id).exists()
