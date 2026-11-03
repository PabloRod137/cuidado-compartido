"""Tests for the printable "informe exportable" view (Task 18).

This is a server-rendered HTML page (a Django `TemplateView`), SEPARATE
from `test_api_panel.py`'s DRF `PanelDiaView`. There is deliberately no
PDF library anywhere in this project: the "export" is the browser's own
Print to PDF over a `@media print` stylesheet, not a server-generated
PDF. Permission here mirrors `apps.seguimiento.views`'s
`EsCuidadorDelPacienteMixin` -- any active cuidador, or the patient
themself, may view (this is read-only/informational, not a write
action), so it is MORE permissive than the principal/cuidador-only write
views from Tasks 16-17.
"""
from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.pacientes.models import RelacionCuidado
from apps.pacientes.tests.factories import PacienteFactory, UserFactory
from apps.seguimiento.tests.factories import HorarioFactory, NotaFactory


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


# -- GET /pacientes/<id>/informe/ --------------------------------------------


@pytest.mark.django_db
def test_informe_shows_monthly_adherence_and_notes(client):
    paciente = PacienteFactory(nombre="Maria Lopez")
    principal = _make_principal(paciente)
    HorarioFactory(medicacion__paciente=paciente)
    NotaFactory(paciente=paciente, texto="Nota reciente")
    client.force_login(principal)

    resp = client.get(reverse("panel:informe", args=[paciente.id]))

    assert resp.status_code == 200
    assert b"%" in resp.content
    assert b"Maria Lopez" in resp.content
    assert b"Nota reciente" in resp.content


@pytest.mark.django_db
def test_informe_requires_login_redirects_anonymous(client):
    paciente = PacienteFactory()
    resp = client.get(reverse("panel:informe", args=[paciente.id]))
    assert resp.status_code == 302


@pytest.mark.django_db
def test_informe_secundario_can_view(client):
    paciente = PacienteFactory()
    secundario = _make_secundario(paciente)
    client.force_login(secundario)

    resp = client.get(reverse("panel:informe", args=[paciente.id]))

    assert resp.status_code == 200


@pytest.mark.django_db
def test_informe_patient_can_view_own_informe(client):
    paciente = PacienteFactory()
    client.force_login(paciente.usuario)

    resp = client.get(reverse("panel:informe", args=[paciente.id]))

    assert resp.status_code == 200


@pytest.mark.django_db
def test_informe_denies_unrelated_user(client):
    paciente = PacienteFactory()
    unrelated = UserFactory()
    client.force_login(unrelated)

    resp = client.get(reverse("panel:informe", args=[paciente.id]))

    assert resp.status_code == 403


@pytest.mark.django_db
def test_informe_denies_revoked_secundario(client):
    paciente = PacienteFactory()
    secundario = _make_secundario(paciente, activo=False)
    client.force_login(secundario)

    resp = client.get(reverse("panel:informe", args=[paciente.id]))

    assert resp.status_code == 403


@pytest.mark.django_db
def test_informe_excludes_soft_deleted_notes(client):
    paciente = PacienteFactory()
    principal = _make_principal(paciente)
    NotaFactory(paciente=paciente, texto="Nota eliminada", eliminada=True)
    NotaFactory(paciente=paciente, texto="Nota visible", eliminada=False)
    client.force_login(principal)

    resp = client.get(reverse("panel:informe", args=[paciente.id]))

    assert resp.status_code == 200
    assert b"Nota eliminada" not in resp.content
    assert b"Nota visible" in resp.content


@pytest.mark.django_db
def test_informe_excludes_notes_older_than_30_days(client):
    paciente = PacienteFactory()
    principal = _make_principal(paciente)
    vieja = NotaFactory(paciente=paciente, texto="Nota vieja")
    vieja.creado_en = timezone.now() - timedelta(days=31)
    vieja.save(update_fields=["creado_en"])
    NotaFactory(paciente=paciente, texto="Nota nueva")
    client.force_login(principal)

    resp = client.get(reverse("panel:informe", args=[paciente.id]))

    assert resp.status_code == 200
    assert b"Nota vieja" not in resp.content
    assert b"Nota nueva" in resp.content
