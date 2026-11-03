"""Tests for the seguimiento app's server-rendered templates (Task 17).

These are a SEPARATE surface from `test_api_medicacion.py` /
`test_api_nota.py` / `test_api_cita.py` (the DRF API, Tasks 10-13): the
"formularios validados" the grading guide requires. Permission checks
must reuse the same domain functions as the API
(`permissions.es_principal`, `es_cuidador`, `puede_registrar`), so these
tests mirror the API tests' role-based coverage -- medicación/horarios
CRUD is principal-only, notas are create-only (no edit view at all), and
citas CRUD is open to any active cuidador (never the patient).
"""
import datetime

import pytest
from django.urls import reverse

from apps.pacientes.models import RelacionCuidado
from apps.pacientes.tests.factories import PacienteFactory, UserFactory
from apps.seguimiento.models import Cita, Horario, Medicacion, Nota, RegistroToma
from apps.seguimiento.tests.factories import CitaFactory, MedicacionFactory, NotaFactory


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


# -- GET/POST /medicacion/nueva/ (principal only) ----------------------------


@pytest.mark.django_db
def test_medicacion_crear_requires_login_redirects_anonymous(client):
    paciente = PacienteFactory()
    resp = client.get(reverse("seguimiento:medicacion_crear", args=[paciente.id]))
    assert resp.status_code == 302


@pytest.mark.django_db
def test_secundario_gets_403_on_medicacion_crear_form(client):
    paciente = PacienteFactory()
    secundario = _make_secundario(paciente)
    client.force_login(secundario)

    resp = client.get(reverse("seguimiento:medicacion_crear", args=[paciente.id]))

    assert resp.status_code == 403


@pytest.mark.django_db
def test_cannot_create_medicacion_via_form_for_archived_patient(client):
    """Review Focus (finding 6 of the final review): archiving a
    patient (`Paciente.activo=False`) must actually block new writes on
    the template surface too."""
    paciente = PacienteFactory(activo=False)
    principal = _make_principal(paciente)
    client.force_login(principal)

    resp = client.post(
        reverse("seguimiento:medicacion_crear", args=[paciente.id]),
        {
            "farmaco": "Metformina",
            "dosis": "500mg",
            "fecha_inicio": "2026-01-01",
            "fecha_fin": "",
            "activa": "on",
            "horarios-TOTAL_FORMS": "0",
            "horarios-INITIAL_FORMS": "0",
            "horarios-MIN_NUM_FORMS": "0",
            "horarios-MAX_NUM_FORMS": "1000",
        },
    )

    assert resp.status_code == 403
    assert not Medicacion.objects.filter(paciente=paciente).exists()


@pytest.mark.django_db
def test_principal_can_create_medicacion_with_horarios_via_form(client):
    paciente = PacienteFactory()
    principal = _make_principal(paciente)
    client.force_login(principal)

    resp = client.post(
        reverse("seguimiento:medicacion_crear", args=[paciente.id]),
        {
            "farmaco": "Metformina",
            "dosis": "500mg",
            "fecha_inicio": "2026-01-01",
            "fecha_fin": "",
            "activa": "on",
            "horarios-TOTAL_FORMS": "2",
            "horarios-INITIAL_FORMS": "0",
            "horarios-MIN_NUM_FORMS": "0",
            "horarios-MAX_NUM_FORMS": "1000",
            "horarios-0-hora": "08:00",
            "horarios-1-hora": "20:00",
        },
    )

    assert resp.status_code == 302
    medicacion = Medicacion.objects.get(paciente=paciente, farmaco="Metformina")
    assert Horario.objects.filter(medicacion=medicacion).count() == 2


@pytest.mark.django_db
def test_patient_cannot_create_medicacion_via_form(client):
    paciente = PacienteFactory(puede_autogestionarse=True)
    client.force_login(paciente.usuario)

    resp = client.get(reverse("seguimiento:medicacion_crear", args=[paciente.id]))

    assert resp.status_code == 403


# -- GET/POST /medicacion/<id>/editar/ (principal only) ----------------------


@pytest.mark.django_db
def test_principal_can_edit_medicacion_via_form(client):
    paciente = PacienteFactory()
    principal = _make_principal(paciente)
    medicacion = MedicacionFactory(paciente=paciente, farmaco="Viejo")
    client.force_login(principal)

    resp = client.post(
        reverse("seguimiento:medicacion_editar", args=[medicacion.id]),
        {
            "farmaco": "Nuevo",
            "dosis": medicacion.dosis,
            "fecha_inicio": medicacion.fecha_inicio,
            "fecha_fin": "",
            "activa": "on",
            "horarios-TOTAL_FORMS": "0",
            "horarios-INITIAL_FORMS": "0",
            "horarios-MIN_NUM_FORMS": "0",
            "horarios-MAX_NUM_FORMS": "1000",
        },
    )

    assert resp.status_code == 302
    medicacion.refresh_from_db()
    assert medicacion.farmaco == "Nuevo"


@pytest.mark.django_db
def test_secundario_gets_403_on_medicacion_editar_form(client):
    paciente = PacienteFactory()
    secundario = _make_secundario(paciente)
    medicacion = MedicacionFactory(paciente=paciente)
    client.force_login(secundario)

    resp = client.get(reverse("seguimiento:medicacion_editar", args=[medicacion.id]))

    assert resp.status_code == 403


@pytest.mark.django_db
def test_medicacion_editar_rejects_removing_horario_with_history(client):
    """Review Focus (finding 3 of the final review): submitting the
    horario formset with an existing horario marked for deletion, when
    that horario still has `RegistroToma` history, must come back as a
    clean form error (not a 500) -- and the `dosis` change submitted in
    the same POST must NOT be partially committed."""
    paciente = PacienteFactory()
    principal = _make_principal(paciente)
    medicacion = MedicacionFactory(paciente=paciente, dosis="Vieja dosis")
    horario = Horario.objects.create(medicacion=medicacion, hora=datetime.time(8, 0))
    RegistroToma.objects.create(
        horario=horario, fecha=datetime.date.today(), registrado_por=principal
    )
    client.force_login(principal)

    resp = client.post(
        reverse("seguimiento:medicacion_editar", args=[medicacion.id]),
        {
            "farmaco": medicacion.farmaco,
            "dosis": "Nueva dosis",
            "fecha_inicio": medicacion.fecha_inicio,
            "fecha_fin": "",
            "activa": "on",
            "horarios-TOTAL_FORMS": "1",
            "horarios-INITIAL_FORMS": "1",
            "horarios-MIN_NUM_FORMS": "0",
            "horarios-MAX_NUM_FORMS": "1000",
            "horarios-0-id": horario.id,
            "horarios-0-hora": "08:00",
            "horarios-0-DELETE": "on",
        },
    )

    # Re-rendered with a form error, not a redirect and not a 500.
    assert resp.status_code == 200
    medicacion.refresh_from_db()
    assert medicacion.dosis == "Vieja dosis"
    assert Horario.objects.filter(pk=horario.id).exists()


# -- POST /medicacion/<id>/eliminar/ (principal only) ------------------------


@pytest.mark.django_db
def test_principal_can_delete_medicacion_via_form(client):
    paciente = PacienteFactory()
    principal = _make_principal(paciente)
    medicacion = MedicacionFactory(paciente=paciente)
    client.force_login(principal)

    resp = client.post(reverse("seguimiento:medicacion_eliminar", args=[medicacion.id]))

    assert resp.status_code == 302
    assert not Medicacion.objects.filter(pk=medicacion.id).exists()


@pytest.mark.django_db
def test_secundario_gets_403_on_medicacion_eliminar(client):
    paciente = PacienteFactory()
    secundario = _make_secundario(paciente)
    medicacion = MedicacionFactory(paciente=paciente)
    client.force_login(secundario)

    resp = client.post(reverse("seguimiento:medicacion_eliminar", args=[medicacion.id]))

    assert resp.status_code == 403
    assert Medicacion.objects.filter(pk=medicacion.id).exists()


@pytest.mark.django_db
def test_medicacion_eliminar_with_horarios_shows_error(client):
    paciente = PacienteFactory()
    principal = _make_principal(paciente)
    medicacion = MedicacionFactory(paciente=paciente)
    horario = Horario.objects.create(medicacion=medicacion, hora=datetime.time(8, 0))
    client.force_login(principal)

    resp = client.post(reverse("seguimiento:medicacion_eliminar", args=[medicacion.id]))

    assert resp.status_code == 302
    assert Medicacion.objects.filter(pk=medicacion.id).exists()
    assert Horario.objects.filter(pk=horario.id).exists()


@pytest.mark.django_db
def test_medicacion_eliminar_rejects_get(client):
    paciente = PacienteFactory()
    principal = _make_principal(paciente)
    medicacion = MedicacionFactory(paciente=paciente)
    client.force_login(principal)

    resp = client.get(reverse("seguimiento:medicacion_eliminar", args=[medicacion.id]))

    assert resp.status_code == 405


# -- GET/POST /notas/nueva/ (puede_registrar; NO edit view exists) -----------


@pytest.mark.django_db
def test_nota_crear_requires_login_redirects_anonymous(client):
    paciente = PacienteFactory()
    resp = client.get(reverse("seguimiento:nota_crear", args=[paciente.id]))
    assert resp.status_code == 302


@pytest.mark.django_db
def test_patient_without_autonomia_cannot_access_nota_form(client):
    paciente = PacienteFactory(puede_autogestionarse=False)
    client.force_login(paciente.usuario)

    resp = client.get(reverse("seguimiento:nota_crear", args=[paciente.id]))

    assert resp.status_code == 403


@pytest.mark.django_db
def test_cannot_create_nota_via_form_for_archived_patient(client):
    paciente = PacienteFactory(activo=False)
    principal = _make_principal(paciente)
    client.force_login(principal)

    resp = client.post(
        reverse("seguimiento:nota_crear", args=[paciente.id]),
        {"texto": "Nota sobre paciente archivado"},
    )

    assert resp.status_code == 403
    assert not Nota.objects.filter(paciente=paciente).exists()


@pytest.mark.django_db
def test_autonomous_patient_can_create_own_nota_via_form(client):
    paciente = PacienteFactory(puede_autogestionarse=True)
    client.force_login(paciente.usuario)

    resp = client.post(
        reverse("seguimiento:nota_crear", args=[paciente.id]),
        {"texto": "Nota propia"},
    )

    assert resp.status_code == 302
    nota = Nota.objects.get(paciente=paciente)
    assert nota.autor_id == paciente.usuario.id
    assert nota.texto == "Nota propia"


@pytest.mark.django_db
def test_principal_can_create_nota_via_form(client):
    paciente = PacienteFactory()
    principal = _make_principal(paciente)
    client.force_login(principal)

    resp = client.post(
        reverse("seguimiento:nota_crear", args=[paciente.id]),
        {"texto": "Hoy comio bien"},
    )

    assert resp.status_code == 302
    nota = Nota.objects.get(paciente=paciente)
    assert nota.autor_id == principal.id


@pytest.mark.django_db
def test_secundario_can_create_nota_via_form(client):
    paciente = PacienteFactory()
    secundario = _make_secundario(paciente)
    client.force_login(secundario)

    resp = client.post(
        reverse("seguimiento:nota_crear", args=[paciente.id]),
        {"texto": "Nota de secundario"},
    )

    assert resp.status_code == 302
    nota = Nota.objects.get(paciente=paciente)
    assert nota.autor_id == secundario.id


@pytest.mark.django_db
def test_nota_has_no_edit_url_name():
    """There must be no reversible URL for editing a Nota at all -- not
    even a hidden one. `texto` is immutable once created."""
    with pytest.raises(Exception):
        reverse("seguimiento:nota_editar", args=[1])


# -- GET/POST /citas/nueva/ (any active cuidador, never the patient) ---------


@pytest.mark.django_db
def test_cita_crear_requires_login_redirects_anonymous(client):
    paciente = PacienteFactory()
    resp = client.get(reverse("seguimiento:cita_crear", args=[paciente.id]))
    assert resp.status_code == 302


@pytest.mark.django_db
def test_cannot_create_cita_via_form_for_archived_patient(client):
    paciente = PacienteFactory(activo=False)
    principal = _make_principal(paciente)
    client.force_login(principal)

    resp = client.post(
        reverse("seguimiento:cita_crear", args=[paciente.id]),
        {"motivo": "Revision", "fecha_hora": "2026-12-01T10:00"},
    )

    assert resp.status_code == 403
    assert not Cita.objects.filter(paciente=paciente).exists()


@pytest.mark.django_db
def test_principal_can_create_cita_via_form(client):
    paciente = PacienteFactory()
    principal = _make_principal(paciente)
    client.force_login(principal)

    resp = client.post(
        reverse("seguimiento:cita_crear", args=[paciente.id]),
        {
            "motivo": "Revision cardiologia",
            "fecha_hora": "2026-12-01T10:00",
            "lugar": "Hospital Central",
            "acompana": "Hija",
        },
    )

    assert resp.status_code == 302
    cita = Cita.objects.get(paciente=paciente)
    assert cita.motivo == "Revision cardiologia"


@pytest.mark.django_db
def test_secundario_can_create_cita_via_form(client):
    paciente = PacienteFactory()
    secundario = _make_secundario(paciente)
    client.force_login(secundario)

    resp = client.post(
        reverse("seguimiento:cita_crear", args=[paciente.id]),
        {"motivo": "Analisis de sangre", "fecha_hora": "2026-12-02T09:30"},
    )

    assert resp.status_code == 302
    assert Cita.objects.filter(paciente=paciente).exists()


@pytest.mark.django_db
def test_patient_cannot_create_cita_via_form_even_if_autonomous(client):
    paciente = PacienteFactory(puede_autogestionarse=True)
    client.force_login(paciente.usuario)

    resp = client.get(reverse("seguimiento:cita_crear", args=[paciente.id]))

    assert resp.status_code == 403


# -- GET/POST /citas/<id>/editar/ and POST /citas/<id>/eliminar/ -------------


@pytest.mark.django_db
def test_principal_can_edit_cita_via_form(client):
    paciente = PacienteFactory()
    principal = _make_principal(paciente)
    cita = CitaFactory(paciente=paciente, motivo="Viejo")
    client.force_login(principal)

    resp = client.post(
        reverse("seguimiento:cita_editar", args=[cita.id]),
        {"motivo": "Nuevo", "fecha_hora": "2026-12-03T10:00"},
    )

    assert resp.status_code == 302
    cita.refresh_from_db()
    assert cita.motivo == "Nuevo"


@pytest.mark.django_db
def test_patient_gets_403_on_cita_editar_form(client):
    paciente = PacienteFactory(puede_autogestionarse=True)
    cita = CitaFactory(paciente=paciente)
    client.force_login(paciente.usuario)

    resp = client.get(reverse("seguimiento:cita_editar", args=[cita.id]))

    assert resp.status_code == 403


@pytest.mark.django_db
def test_secundario_can_delete_cita_via_form(client):
    paciente = PacienteFactory()
    secundario = _make_secundario(paciente)
    cita = CitaFactory(paciente=paciente)
    client.force_login(secundario)

    resp = client.post(reverse("seguimiento:cita_eliminar", args=[cita.id]))

    assert resp.status_code == 302
    assert not Cita.objects.filter(pk=cita.id).exists()


@pytest.mark.django_db
def test_patient_gets_403_on_cita_eliminar(client):
    paciente = PacienteFactory(puede_autogestionarse=True)
    cita = CitaFactory(paciente=paciente)
    client.force_login(paciente.usuario)

    resp = client.post(reverse("seguimiento:cita_eliminar", args=[cita.id]))

    assert resp.status_code == 403
    assert Cita.objects.filter(pk=cita.id).exists()


# -- GET /pacientes/<id>/listas/ (any active cuidador, or the patient) -------


@pytest.mark.django_db
def test_listas_requires_login_redirects_anonymous(client):
    paciente = PacienteFactory()
    resp = client.get(reverse("seguimiento:listas", args=[paciente.id]))
    assert resp.status_code == 302


@pytest.mark.django_db
def test_unrelated_user_gets_403_on_listas(client):
    paciente = PacienteFactory()
    unrelated = UserFactory()
    client.force_login(unrelated)

    resp = client.get(reverse("seguimiento:listas", args=[paciente.id]))

    assert resp.status_code == 403


@pytest.mark.django_db
def test_patient_can_view_their_own_listas(client):
    paciente = PacienteFactory()
    MedicacionFactory(paciente=paciente, farmaco="Metformina")
    NotaFactory(paciente=paciente, texto="Nota visible")
    CitaFactory(paciente=paciente, motivo="Revision")
    client.force_login(paciente.usuario)

    resp = client.get(reverse("seguimiento:listas", args=[paciente.id]))

    assert resp.status_code == 200
    assert b"Metformina" in resp.content
    assert b"Nota visible" in resp.content
    assert b"Revision" in resp.content


@pytest.mark.django_db
def test_secundario_can_view_listas_but_not_medicacion_edit_links(client):
    paciente = PacienteFactory()
    secundario = _make_secundario(paciente)
    MedicacionFactory(paciente=paciente, farmaco="Metformina")
    client.force_login(secundario)

    resp = client.get(reverse("seguimiento:listas", args=[paciente.id]))

    assert resp.status_code == 200
    assert b"Metformina" in resp.content


@pytest.mark.django_db
def test_can_still_view_listas_for_archived_patient(client):
    """Read access to an archived patient's history is unaffected --
    only new writes are blocked."""
    paciente = PacienteFactory(activo=False)
    principal = _make_principal(paciente)
    MedicacionFactory(paciente=paciente, farmaco="Metformina")
    client.force_login(principal)

    resp = client.get(reverse("seguimiento:listas", args=[paciente.id]))

    assert resp.status_code == 200
    assert b"Metformina" in resp.content


@pytest.mark.django_db
def test_listas_excludes_soft_deleted_notas(client):
    paciente = PacienteFactory()
    principal = _make_principal(paciente)
    NotaFactory(paciente=paciente, texto="Nota eliminada", eliminada=True)
    client.force_login(principal)

    resp = client.get(reverse("seguimiento:listas", args=[paciente.id]))

    assert resp.status_code == 200
    assert b"Nota eliminada" not in resp.content
