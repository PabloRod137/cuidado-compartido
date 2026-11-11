"""Tests para `PanelAppView` (la plantilla que monta el panel de React,
ahora convertida en el hub por-paciente -- ver el spec del 2026-11-11).
"""
import pytest
from django.urls import reverse

from apps.pacientes.models import RelacionCuidado
from apps.pacientes.tests.factories import PacienteFactory, UserFactory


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


@pytest.mark.django_db
def test_panel_incluye_ficha_y_rol_del_paciente(client):
    paciente = PacienteFactory(nombre="Rosa Martinez")
    principal = _make_principal(paciente)
    client.force_login(principal)

    resp = client.get(reverse("panel:panel-app", args=[paciente.id]))

    assert resp.status_code == 200
    assert resp.context["rol_actual"] == "Cuidador principal"
    assert resp.context["puede_anotar"] is True
    assert b"Rosa Martinez" in resp.content
    assert b"Cuidador principal" in resp.content
    assert reverse("pacientes:cuidadores", args=[paciente.id]).encode() in resp.content
    assert reverse("pacientes:auditoria", args=[paciente.id]).encode() in resp.content
    assert reverse("pacientes:paciente-archivar", args=[paciente.id]).encode() in resp.content
    assert b"Guardar nota" in resp.content


@pytest.mark.django_db
def test_paciente_no_autonomo_no_puede_anotar_desde_el_panel(client):
    paciente = PacienteFactory(puede_autogestionarse=False)
    client.force_login(paciente.usuario)

    resp = client.get(reverse("panel:panel-app", args=[paciente.id]))

    assert resp.context["puede_anotar"] is False
    assert b"Guardar nota" not in resp.content


@pytest.mark.django_db
def test_paciente_autonomo_ve_rol_paciente_y_puede_anotar(client):
    paciente = PacienteFactory(puede_autogestionarse=True)
    client.force_login(paciente.usuario)

    resp = client.get(reverse("panel:panel-app", args=[paciente.id]))

    assert resp.context["rol_actual"] == "Paciente"
    assert resp.context["puede_anotar"] is True


@pytest.mark.django_db
def test_paciente_archivado_no_muestra_nota_rapida(client):
    """Hallazgo de la revisión final: archivar a un paciente bloquea la
    creación de notas nuevas (`RequierePacienteActivoMixin` en
    `NotaCreateView`), pero antes de este fix el hub seguía mostrando el
    formulario -- el principal lo rellenaba y se encontraba con un 403
    al enviarlo."""
    paciente = PacienteFactory(activo=False)
    principal = _make_principal(paciente)
    client.force_login(principal)

    resp = client.get(reverse("panel:panel-app", args=[paciente.id]))

    assert resp.context["puede_anotar"] is False
    assert b"Guardar nota" not in resp.content


@pytest.mark.django_db
def test_secundario_no_ve_enlaces_solo_de_principal(client):
    paciente = PacienteFactory()
    _make_principal(paciente)
    secundario = _make_secundario(paciente)
    client.force_login(secundario)

    resp = client.get(reverse("panel:panel-app", args=[paciente.id]))

    assert resp.context["rol_actual"] == "Cuidador secundario"
    assert reverse("pacientes:cuidadores", args=[paciente.id]).encode() not in resp.content
