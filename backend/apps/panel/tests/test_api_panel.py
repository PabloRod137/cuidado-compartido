"""Tests de API para el endpoint agregado del panel del dia.

Esta es la única "vista React" explícita que pide el proyecto: un
único GET de solo lectura que agrega datos que apps.seguimiento ya
produce (servicios + modelos) para el dashboard diario de un paciente.
apps.panel no tiene modelos propios -- nada de lo que hay aquí debería
necesitar una migración.

Foco de revisión (heredado del criterio del controlador en la Tarea 6):
`notas_recientes` debe excluir correctamente las notas borradas en
modo lógico (`eliminada=True`). Eso se demuestra aquí creando una nota
borrada junto a una que se mantiene, y comprobando que el texto de la
borrada nunca aparece en la respuesta *de este endpoint en concreto*
-- en vez de simplemente fiarse de que `Nota.objects.filter(eliminada=False)`
sea "obviamente correcto" en cualquier otro sitio.
"""
from datetime import timedelta

import pytest
from django.utils import timezone

from apps.pacientes.models import RelacionCuidado
from apps.pacientes.tests.factories import PacienteFactory, UserFactory
from apps.seguimiento.tests.factories import CitaFactory, HorarioFactory, NotaFactory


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


# -- GET /api/pacientes/<id>/panel/ ----------------------------------------


@pytest.mark.django_db
def test_panel_includes_pending_tomas_and_adherence(api_client):
    paciente = PacienteFactory()
    principal = _make_principal(paciente)
    horario = HorarioFactory(medicacion__paciente=paciente)
    api_client.force_authenticate(principal)

    resp = api_client.get(f"/api/pacientes/{paciente.id}/panel/")

    assert resp.status_code == 200
    assert "tomas_pendientes" in resp.data
    assert "adherencia_7_dias" in resp.data
    assert len(resp.data["tomas_pendientes"]) == 1
    assert resp.data["tomas_pendientes"][0]["horario_id"] == horario.id
    assert isinstance(resp.data["adherencia_7_dias"], float)


@pytest.mark.django_db
def test_panel_proximas_citas_present_when_within_7_days(api_client):
    paciente = PacienteFactory()
    principal = _make_principal(paciente)
    cita = CitaFactory(
        paciente=paciente,
        motivo="Revision cardiologia",
        fecha_hora=timezone.now() + timedelta(days=3),
    )
    api_client.force_authenticate(principal)

    resp = api_client.get(f"/api/pacientes/{paciente.id}/panel/")

    assert resp.status_code == 200
    ids = [c["id"] for c in resp.data["proximas_citas"]]
    assert ids == [cita.id]
    assert resp.data["proximas_citas"][0]["motivo"] == "Revision cardiologia"


@pytest.mark.django_db
def test_panel_proximas_citas_ordered_earliest_first(api_client):
    paciente = PacienteFactory()
    principal = _make_principal(paciente)
    lejana = CitaFactory(
        paciente=paciente, fecha_hora=timezone.now() + timedelta(days=6)
    )
    cercana = CitaFactory(
        paciente=paciente, fecha_hora=timezone.now() + timedelta(days=1)
    )
    api_client.force_authenticate(principal)

    resp = api_client.get(f"/api/pacientes/{paciente.id}/panel/")

    assert resp.status_code == 200
    ids = [c["id"] for c in resp.data["proximas_citas"]]
    assert ids == [cercana.id, lejana.id]


@pytest.mark.django_db
def test_panel_proximas_citas_limited_to_3(api_client):
    paciente = PacienteFactory()
    principal = _make_principal(paciente)
    for i in range(4):
        CitaFactory(paciente=paciente, fecha_hora=timezone.now() + timedelta(days=i + 1))
    api_client.force_authenticate(principal)

    resp = api_client.get(f"/api/pacientes/{paciente.id}/panel/")

    assert resp.status_code == 200
    assert len(resp.data["proximas_citas"]) == 3


@pytest.mark.django_db
def test_panel_proximas_citas_present_at_exact_upper_bound(api_client, monkeypatch):
    """Una cita exactamente en ahora + 7 días SÍ se incluye (el límite
    superior es inclusive).

    El "ahora" de la vista se congela (con monkeypatch) al mismo
    instante que se usa para calcular la fecha_hora de la cita, para
    que la comparación sea una igualdad de verdad y no una
    aproximación que el tiempo real transcurrido podría emborronar.
    """
    paciente = PacienteFactory()
    principal = _make_principal(paciente)
    frozen_now = timezone.now()
    cita = CitaFactory(paciente=paciente, fecha_hora=frozen_now + timedelta(days=7))
    monkeypatch.setattr("apps.panel.views_api.timezone.now", lambda: frozen_now)
    api_client.force_authenticate(principal)

    resp = api_client.get(f"/api/pacientes/{paciente.id}/panel/")

    assert resp.status_code == 200
    ids = [c["id"] for c in resp.data["proximas_citas"]]
    assert ids == [cita.id]


@pytest.mark.django_db
def test_panel_proximas_citas_excludes_just_past_upper_bound(api_client, monkeypatch):
    """Una cita un segundo después de ahora + 7 días NO se incluye.

    Misma técnica del "ahora" congelado que en el test del límite
    inclusive de arriba, para demostrar que el límite superior
    realmente excluye lo que queda por encima (una regresión que
    ampliara el límite, o una comparación siempre verdadera, haría
    fallar este test).
    """
    paciente = PacienteFactory()
    principal = _make_principal(paciente)
    frozen_now = timezone.now()
    CitaFactory(
        paciente=paciente,
        fecha_hora=frozen_now + timedelta(days=7, seconds=1),
    )
    monkeypatch.setattr("apps.panel.views_api.timezone.now", lambda: frozen_now)
    api_client.force_authenticate(principal)

    resp = api_client.get(f"/api/pacientes/{paciente.id}/panel/")

    assert resp.status_code == 200
    assert resp.data["proximas_citas"] == []


@pytest.mark.django_db
def test_panel_proximas_citas_present_at_exact_lower_bound(api_client, monkeypatch):
    """Una cita exactamente en ahora SÍ se incluye (el límite inferior
    es inclusive, no exclusivo).

    Misma técnica del "ahora" congelado: sin ella, la fecha_hora de la
    cita (fijada durante la preparación del test) siempre quedaría un
    pelín por delante del `timezone.now()` real de la vista, así que
    la comparación nunca llegaría a caer justo en el límite.
    """
    paciente = PacienteFactory()
    principal = _make_principal(paciente)
    frozen_now = timezone.now()
    cita = CitaFactory(paciente=paciente, fecha_hora=frozen_now)
    monkeypatch.setattr("apps.panel.views_api.timezone.now", lambda: frozen_now)
    api_client.force_authenticate(principal)

    resp = api_client.get(f"/api/pacientes/{paciente.id}/panel/")

    assert resp.status_code == 200
    ids = [c["id"] for c in resp.data["proximas_citas"]]
    assert ids == [cita.id]


@pytest.mark.django_db
def test_panel_proximas_citas_empty_when_none_within_7_days(api_client):
    paciente = PacienteFactory()
    principal = _make_principal(paciente)
    # Fuera de la ventana de 7 días: demasiado lejos en el futuro y en el pasado.
    CitaFactory(paciente=paciente, fecha_hora=timezone.now() + timedelta(days=10))
    CitaFactory(paciente=paciente, fecha_hora=timezone.now() - timedelta(days=1))
    api_client.force_authenticate(principal)

    resp = api_client.get(f"/api/pacientes/{paciente.id}/panel/")

    assert resp.status_code == 200
    assert resp.data["proximas_citas"] == []


@pytest.mark.django_db
def test_panel_proximas_citas_empty_when_no_citas_at_all(api_client):
    paciente = PacienteFactory()
    principal = _make_principal(paciente)
    api_client.force_authenticate(principal)

    resp = api_client.get(f"/api/pacientes/{paciente.id}/panel/")

    assert resp.status_code == 200
    assert resp.data["proximas_citas"] == []


@pytest.mark.django_db
def test_panel_incluye_tendencia_de_adherencia(api_client):
    paciente = PacienteFactory()
    principal = _make_principal(paciente)
    api_client.force_authenticate(principal)

    resp = api_client.get(f"/api/pacientes/{paciente.id}/panel/")

    assert resp.status_code == 200
    assert resp.data["adherencia_tendencia"] in {"mejor", "igual", "peor"}


@pytest.mark.django_db
def test_panel_notas_recientes_excludes_soft_deleted(api_client):
    paciente = PacienteFactory()
    principal = _make_principal(paciente)
    NotaFactory(paciente=paciente, texto="Nota borrada", eliminada=True)
    NotaFactory(paciente=paciente, texto="Nota visible", eliminada=False)
    api_client.force_authenticate(principal)

    resp = api_client.get(f"/api/pacientes/{paciente.id}/panel/")

    assert resp.status_code == 200
    textos = [nota["texto"] for nota in resp.data["notas_recientes"]]
    assert "Nota borrada" not in textos
    assert "Nota visible" in textos


@pytest.mark.django_db
def test_panel_notas_recientes_limited_to_last_5(api_client):
    paciente = PacienteFactory()
    principal = _make_principal(paciente)
    for i in range(7):
        NotaFactory(paciente=paciente, texto=f"Nota {i}")
    api_client.force_authenticate(principal)

    resp = api_client.get(f"/api/pacientes/{paciente.id}/panel/")

    assert resp.status_code == 200
    assert len(resp.data["notas_recientes"]) == 5


@pytest.mark.django_db
def test_panel_secundario_can_view(api_client):
    paciente = PacienteFactory()
    secundario = _make_secundario(paciente)
    api_client.force_authenticate(secundario)

    resp = api_client.get(f"/api/pacientes/{paciente.id}/panel/")

    assert resp.status_code == 200


@pytest.mark.django_db
def test_panel_patient_can_view_own_panel(api_client):
    paciente = PacienteFactory()
    api_client.force_authenticate(paciente.usuario)

    resp = api_client.get(f"/api/pacientes/{paciente.id}/panel/")

    assert resp.status_code == 200


@pytest.mark.django_db
def test_panel_denies_unrelated_cuidador(api_client):
    paciente = PacienteFactory()
    unrelated = UserFactory()
    api_client.force_authenticate(unrelated)

    resp = api_client.get(f"/api/pacientes/{paciente.id}/panel/")

    assert resp.status_code in (403, 404)


@pytest.mark.django_db
def test_panel_denies_revoked_secundario(api_client):
    paciente = PacienteFactory()
    secundario = _make_secundario(paciente, activo=False)
    api_client.force_authenticate(secundario)

    resp = api_client.get(f"/api/pacientes/{paciente.id}/panel/")

    assert resp.status_code in (403, 404)


@pytest.mark.django_db
def test_panel_requires_authentication(api_client):
    paciente = PacienteFactory()

    resp = api_client.get(f"/api/pacientes/{paciente.id}/panel/")

    assert resp.status_code in (401, 403)


@pytest.mark.django_db
def test_panel_cuidador_of_other_patient_cannot_view(api_client):
    paciente_a = PacienteFactory()
    paciente_b = PacienteFactory()
    principal_de_a = _make_principal(paciente_a)
    api_client.force_authenticate(principal_de_a)

    resp = api_client.get(f"/api/pacientes/{paciente_b.id}/panel/")

    assert resp.status_code in (403, 404)
