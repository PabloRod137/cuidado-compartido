"""Tests para la vista del "informe exportable" imprimible (Tarea 18).

Esto es una página HTML renderizada en el servidor (un `TemplateView`
de Django), SEPARADA de la `PanelDiaView` de DRF que prueba
`test_api_panel.py`. En este proyecto no hay, a propósito, ninguna
librería de PDF: el "exportar" es el propio Imprimir a PDF del
navegador sobre una hoja de estilos `@media print`, no un PDF generado
en el servidor. Los permisos aquí son un espejo de
`EsCuidadorDelPacienteMixin` de `apps.seguimiento.views` -- puede ver
cualquier cuidador activo, o el propio paciente (esto es acceso de
solo lectura/informativo, no una acción de escritura), así que es MÁS
permisivo que las vistas de escritura solo para principal/cuidador de
las Tareas 16-17.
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


# -- GET /pacientes/<id>/informe/ -------------------------------------------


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
def test_informe_tiene_enlace_de_vuelta_al_panel(client):
    paciente = PacienteFactory()
    principal = _make_principal(paciente)
    client.force_login(principal)

    resp = client.get(reverse("panel:informe", args=[paciente.id]))

    assert reverse("panel:panel-app", args=[paciente.id]).encode() in resp.content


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
