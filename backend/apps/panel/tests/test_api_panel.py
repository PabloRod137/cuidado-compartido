"""API tests for the panel del dia aggregate endpoint.

This is the one explicit "React view" the project requires: a single
read-only GET that aggregates data already produced by apps.seguimiento
(services + models) for a patient's daily dashboard. apps.panel has no
models of its own -- nothing here should need a migration.

Review Focus (carried from Task 6's controller ruling): `notas_recientes`
must correctly exclude soft-deleted (`eliminada=True`) notes. That is
proven here by creating a deleted note alongside a kept one and asserting
the deleted one's text never appears in *this endpoint's* response --
not by trusting that `Nota.objects.filter(eliminada=False)` is "obviously
correct" elsewhere.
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


# -- GET /api/pacientes/<id>/panel/ ------------------------------------------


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
def test_panel_proxima_cita_present_when_within_7_days(api_client):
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
    assert resp.data["proxima_cita"] is not None
    assert resp.data["proxima_cita"]["id"] == cita.id
    assert resp.data["proxima_cita"]["motivo"] == "Revision cardiologia"


@pytest.mark.django_db
def test_panel_proxima_cita_picks_earliest_when_several_within_7_days(api_client):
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
    assert resp.data["proxima_cita"]["id"] == cercana.id


@pytest.mark.django_db
def test_panel_proxima_cita_present_at_exact_upper_bound(api_client, monkeypatch):
    """A cita at exactly now + 7 days IS included (upper bound inclusive).

    The view's "now" is frozen (via monkeypatch) to the same instant used to
    compute the cita's fecha_hora, so the comparison is a genuine equality
    check rather than an approximate one that real elapsed time would blur.
    """
    paciente = PacienteFactory()
    principal = _make_principal(paciente)
    frozen_now = timezone.now()
    cita = CitaFactory(paciente=paciente, fecha_hora=frozen_now + timedelta(days=7))
    monkeypatch.setattr("apps.panel.views_api.timezone.now", lambda: frozen_now)
    api_client.force_authenticate(principal)

    resp = api_client.get(f"/api/pacientes/{paciente.id}/panel/")

    assert resp.status_code == 200
    assert resp.data["proxima_cita"] is not None
    assert resp.data["proxima_cita"]["id"] == cita.id


@pytest.mark.django_db
def test_panel_proxima_cita_null_just_past_upper_bound(api_client, monkeypatch):
    """A cita one second past now + 7 days is NOT included.

    Same frozen-"now" technique as the inclusive-bound test above, proving
    the upper bound actually excludes beyond it (a regression to a wider
    bound, or an always-true comparison, would make this fail).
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
    assert resp.data["proxima_cita"] is None


@pytest.mark.django_db
def test_panel_proxima_cita_present_at_exact_lower_bound(api_client, monkeypatch):
    """A cita at exactly now IS included (lower bound inclusive, not exclusive).

    Same frozen-"now" technique: without it, the cita's fecha_hora (set
    during test setup) would always be a hair earlier than the view's real
    `timezone.now()`, so the comparison would never actually land on the
    boundary.
    """
    paciente = PacienteFactory()
    principal = _make_principal(paciente)
    frozen_now = timezone.now()
    cita = CitaFactory(paciente=paciente, fecha_hora=frozen_now)
    monkeypatch.setattr("apps.panel.views_api.timezone.now", lambda: frozen_now)
    api_client.force_authenticate(principal)

    resp = api_client.get(f"/api/pacientes/{paciente.id}/panel/")

    assert resp.status_code == 200
    assert resp.data["proxima_cita"] is not None
    assert resp.data["proxima_cita"]["id"] == cita.id


@pytest.mark.django_db
def test_panel_proxima_cita_null_when_none_within_7_days(api_client):
    paciente = PacienteFactory()
    principal = _make_principal(paciente)
    # Outside the 7-day window: too far in the future and in the past.
    CitaFactory(paciente=paciente, fecha_hora=timezone.now() + timedelta(days=10))
    CitaFactory(paciente=paciente, fecha_hora=timezone.now() - timedelta(days=1))
    api_client.force_authenticate(principal)

    resp = api_client.get(f"/api/pacientes/{paciente.id}/panel/")

    assert resp.status_code == 200
    assert resp.data["proxima_cita"] is None


@pytest.mark.django_db
def test_panel_proxima_cita_null_when_no_citas_at_all(api_client):
    paciente = PacienteFactory()
    principal = _make_principal(paciente)
    api_client.force_authenticate(principal)

    resp = api_client.get(f"/api/pacientes/{paciente.id}/panel/")

    assert resp.status_code == 200
    assert resp.data["proxima_cita"] is None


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
