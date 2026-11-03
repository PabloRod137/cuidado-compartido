"""API tests for the Nota endpoints in apps.seguimiento.

Review Focus (see the task brief): `Nota` must have NO update endpoint at
all -- not a hidden UI button, but literally no route that accepts a
PATCH/PUT on `texto`. The only PATCH-ish route is the dedicated
`eliminar` soft-delete action, restricted to the principal cuidador
(unlike `PuedeRegistrar`'s create rule, which also allows an autonomous
patient and any active cuidador).
"""
import pytest

from apps.pacientes.models import RelacionCuidado
from apps.pacientes.tests.factories import PacienteFactory, UserFactory
from apps.seguimiento.models import Nota
from apps.seguimiento.tests.factories import NotaFactory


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


# -- POST /api/pacientes/<id>/notas/ -----------------------------------------


@pytest.mark.django_db
def test_cannot_create_nota_for_archived_patient(api_client):
    """Review Focus (finding 6 of the final review): archiving a
    patient (`Paciente.activo=False`) must actually block new writes."""
    paciente = PacienteFactory(activo=False)
    principal = _make_principal(paciente)
    api_client.force_authenticate(principal)

    resp = api_client.post(
        f"/api/pacientes/{paciente.id}/notas/", {"texto": "Hoy comio bien"}, format="json"
    )

    assert resp.status_code in (400, 403)
    assert not Nota.objects.filter(paciente=paciente).exists()


@pytest.mark.django_db
def test_can_still_list_notas_for_archived_patient(api_client):
    paciente = PacienteFactory(activo=False)
    principal = _make_principal(paciente)
    NotaFactory(paciente=paciente, texto="Nota antigua")
    api_client.force_authenticate(principal)

    resp = api_client.get(f"/api/pacientes/{paciente.id}/notas/")

    assert resp.status_code == 200
    assert len(resp.data) == 1


@pytest.mark.django_db
def test_principal_can_create_nota(api_client):
    paciente = PacienteFactory()
    principal = _make_principal(paciente)
    api_client.force_authenticate(principal)

    resp = api_client.post(
        f"/api/pacientes/{paciente.id}/notas/",
        {"texto": "Hoy comio bien"},
        format="json",
    )

    assert resp.status_code == 201
    nota = Nota.objects.get(pk=resp.data["id"])
    assert nota.paciente_id == paciente.id
    assert nota.texto == "Hoy comio bien"
    assert nota.autor_id == principal.id


@pytest.mark.django_db
def test_secundario_can_create_nota(api_client):
    paciente = PacienteFactory()
    secundario = _make_secundario(paciente)
    api_client.force_authenticate(secundario)

    resp = api_client.post(
        f"/api/pacientes/{paciente.id}/notas/",
        {"texto": "Nota de secundario"},
        format="json",
    )

    assert resp.status_code == 201
    nota = Nota.objects.get(pk=resp.data["id"])
    assert nota.autor_id == secundario.id


@pytest.mark.django_db
def test_autonomous_patient_can_create_own_nota(api_client):
    paciente = PacienteFactory(puede_autogestionarse=True)
    api_client.force_authenticate(paciente.usuario)

    resp = api_client.post(
        f"/api/pacientes/{paciente.id}/notas/",
        {"texto": "Nota propia"},
        format="json",
    )

    assert resp.status_code == 201
    nota = Nota.objects.get(pk=resp.data["id"])
    assert nota.autor_id == paciente.usuario.id


@pytest.mark.django_db
def test_non_autonomous_patient_cannot_create_nota(api_client):
    paciente = PacienteFactory(puede_autogestionarse=False)
    api_client.force_authenticate(paciente.usuario)

    resp = api_client.post(
        f"/api/pacientes/{paciente.id}/notas/",
        {"texto": "Nota propia"},
        format="json",
    )

    assert resp.status_code == 403
    assert not Nota.objects.filter(paciente=paciente).exists()


@pytest.mark.django_db
def test_revoked_secundario_cannot_create_nota(api_client):
    paciente = PacienteFactory()
    secundario = _make_secundario(paciente, activo=False)
    api_client.force_authenticate(secundario)

    resp = api_client.post(
        f"/api/pacientes/{paciente.id}/notas/",
        {"texto": "No deberia poder"},
        format="json",
    )

    assert resp.status_code in (403, 404)
    assert not Nota.objects.filter(paciente=paciente).exists()


@pytest.mark.django_db
def test_unrelated_user_cannot_create_nota(api_client):
    paciente = PacienteFactory()
    unrelated = UserFactory()
    api_client.force_authenticate(unrelated)

    resp = api_client.post(
        f"/api/pacientes/{paciente.id}/notas/",
        {"texto": "No deberia poder"},
        format="json",
    )

    assert resp.status_code in (403, 404)
    assert not Nota.objects.filter(paciente=paciente).exists()


@pytest.mark.django_db
def test_create_nota_requires_authentication(api_client):
    paciente = PacienteFactory()

    resp = api_client.post(
        f"/api/pacientes/{paciente.id}/notas/", {"texto": "Nota"}, format="json"
    )

    assert resp.status_code in (401, 403)


@pytest.mark.django_db
def test_cuidador_of_other_patient_cannot_create_nota(api_client):
    paciente_a = PacienteFactory()
    paciente_b = PacienteFactory()
    principal_de_a = _make_principal(paciente_a)
    api_client.force_authenticate(principal_de_a)

    resp = api_client.post(
        f"/api/pacientes/{paciente_b.id}/notas/", {"texto": "Nota"}, format="json"
    )

    assert resp.status_code in (403, 404)
    assert not Nota.objects.filter(paciente=paciente_b).exists()


# -- GET /api/pacientes/<id>/notas/ ------------------------------------------


@pytest.mark.django_db
def test_secundario_can_list_notas(api_client):
    paciente = PacienteFactory()
    secundario = _make_secundario(paciente)
    NotaFactory(paciente=paciente)
    api_client.force_authenticate(secundario)

    resp = api_client.get(f"/api/pacientes/{paciente.id}/notas/")

    assert resp.status_code == 200
    assert len(resp.data) == 1


@pytest.mark.django_db
def test_patient_can_list_their_own_notas(api_client):
    paciente = PacienteFactory()
    NotaFactory(paciente=paciente)
    api_client.force_authenticate(paciente.usuario)

    resp = api_client.get(f"/api/pacientes/{paciente.id}/notas/")

    assert resp.status_code == 200
    assert len(resp.data) == 1


@pytest.mark.django_db
def test_soft_deleted_nota_excluded_from_list_by_default(api_client):
    paciente = PacienteFactory()
    principal = _make_principal(paciente)
    NotaFactory(paciente=paciente, eliminada=True)
    NotaFactory(paciente=paciente, eliminada=False)
    api_client.force_authenticate(principal)

    resp = api_client.get(f"/api/pacientes/{paciente.id}/notas/")

    assert resp.status_code == 200
    assert len(resp.data) == 1


@pytest.mark.django_db
def test_cuidador_of_other_patient_cannot_list_notas(api_client):
    paciente_a = PacienteFactory()
    paciente_b = PacienteFactory()
    NotaFactory(paciente=paciente_b, texto="Secreto")
    principal_de_a = _make_principal(paciente_a)
    api_client.force_authenticate(principal_de_a)

    resp = api_client.get(f"/api/pacientes/{paciente_b.id}/notas/")

    assert resp.status_code in (403, 404)


# -- No update route at all --------------------------------------------------


@pytest.mark.django_db
def test_nota_has_no_update_route_patch(api_client):
    """There is no `/api/notas/<id>/` route at all -- PATCH must 404,
    not 403/405, since the route itself must not exist."""
    paciente = PacienteFactory()
    principal = _make_principal(paciente)
    nota = NotaFactory(paciente=paciente)
    api_client.force_authenticate(principal)

    resp = api_client.patch(f"/api/notas/{nota.id}/", {"texto": "cambiado"})

    assert resp.status_code == 404
    nota.refresh_from_db()
    assert nota.texto != "cambiado"


@pytest.mark.django_db
def test_nota_has_no_update_route_put(api_client):
    paciente = PacienteFactory()
    principal = _make_principal(paciente)
    nota = NotaFactory(paciente=paciente)
    api_client.force_authenticate(principal)

    resp = api_client.put(f"/api/notas/{nota.id}/", {"texto": "cambiado"})

    assert resp.status_code == 404


# -- PATCH /api/notas/<id>/eliminar/ (soft delete) ---------------------------


@pytest.mark.django_db
def test_principal_can_soft_delete_nota(api_client):
    paciente = PacienteFactory()
    principal = _make_principal(paciente)
    nota = NotaFactory(paciente=paciente)
    api_client.force_authenticate(principal)

    resp = api_client.patch(f"/api/notas/{nota.id}/eliminar/")

    assert resp.status_code == 200
    nota.refresh_from_db()
    assert nota.eliminada is True


@pytest.mark.django_db
def test_soft_delete_does_not_accept_texto_change(api_client):
    paciente = PacienteFactory()
    principal = _make_principal(paciente)
    nota = NotaFactory(paciente=paciente, texto="Original")
    api_client.force_authenticate(principal)

    resp = api_client.patch(
        f"/api/notas/{nota.id}/eliminar/", {"texto": "cambiado"}, format="json"
    )

    assert resp.status_code == 200
    nota.refresh_from_db()
    assert nota.texto == "Original"
    assert nota.eliminada is True


@pytest.mark.django_db
def test_secundario_cannot_soft_delete_nota(api_client):
    paciente = PacienteFactory()
    secundario = _make_secundario(paciente)
    nota = NotaFactory(paciente=paciente)
    api_client.force_authenticate(secundario)

    resp = api_client.patch(f"/api/notas/{nota.id}/eliminar/")

    assert resp.status_code == 403
    nota.refresh_from_db()
    assert nota.eliminada is False


@pytest.mark.django_db
def test_patient_cannot_soft_delete_own_nota(api_client):
    paciente = PacienteFactory(puede_autogestionarse=True)
    nota = NotaFactory(paciente=paciente)
    api_client.force_authenticate(paciente.usuario)

    resp = api_client.patch(f"/api/notas/{nota.id}/eliminar/")

    assert resp.status_code == 403
    nota.refresh_from_db()
    assert nota.eliminada is False


@pytest.mark.django_db
def test_principal_of_other_patient_cannot_soft_delete_nota(api_client):
    paciente_a = PacienteFactory()
    paciente_b = PacienteFactory()
    nota_b = NotaFactory(paciente=paciente_b)
    principal_de_a = _make_principal(paciente_a)
    api_client.force_authenticate(principal_de_a)

    resp = api_client.patch(f"/api/notas/{nota_b.id}/eliminar/")

    assert resp.status_code in (403, 404)
    nota_b.refresh_from_db()
    assert nota_b.eliminada is False


@pytest.mark.django_db
def test_soft_delete_requires_authentication(api_client):
    paciente = PacienteFactory()
    nota = NotaFactory(paciente=paciente)

    resp = api_client.patch(f"/api/notas/{nota.id}/eliminar/")

    assert resp.status_code in (401, 403)
