"""Tests de API para POST /api/horarios/<id>/registrar/.

Foco de revisión (ver el enunciado de la tarea): a un paciente no
autónomo se le tiene que rechazar el registrar su propia toma ya en la
capa de API, no basta con ocultarlo solo en la interfaz. Este archivo
pone a prueba `PuedeRegistrar` (Tarea 8) conectado a la vista real, con
su enrutado por URL -- nunca con una comprobación nueva metida a mano.
"""
from datetime import timedelta

import pytest
from django.utils import timezone

from apps.pacientes.models import RelacionCuidado
from apps.pacientes.tests.factories import PacienteFactory, UserFactory
from apps.seguimiento.models import RegistroToma
from apps.seguimiento.tests.factories import HorarioFactory, MedicacionFactory


def _make_secundario(paciente, activo=True):
    secundario = UserFactory()
    RelacionCuidado.objects.create(
        cuidador=secundario,
        paciente=paciente,
        rol=RelacionCuidado.Rol.SECUNDARIO,
        activo=activo,
    )
    return secundario


def _make_principal(paciente):
    principal = UserFactory()
    RelacionCuidado.objects.create(
        cuidador=principal,
        paciente=paciente,
        rol=RelacionCuidado.Rol.PRINCIPAL,
        activo=True,
    )
    return principal


@pytest.mark.django_db
def test_non_autonomous_patient_cannot_register_own_toma(api_client):
    paciente = PacienteFactory(puede_autogestionarse=False)
    medicacion = MedicacionFactory(paciente=paciente)
    horario = HorarioFactory(medicacion=medicacion)
    api_client.force_authenticate(paciente.usuario)

    resp = api_client.post(f"/api/horarios/{horario.id}/registrar/")

    assert resp.status_code == 403
    assert not RegistroToma.objects.filter(horario=horario).exists()


@pytest.mark.django_db
def test_autonomous_patient_can_register_own_toma(api_client):
    paciente = PacienteFactory(puede_autogestionarse=True)
    medicacion = MedicacionFactory(paciente=paciente)
    horario = HorarioFactory(medicacion=medicacion)
    api_client.force_authenticate(paciente.usuario)

    resp = api_client.post(f"/api/horarios/{horario.id}/registrar/")

    assert resp.status_code == 201
    registro = RegistroToma.objects.get(horario=horario)
    assert registro.registrado_por_id == paciente.usuario.id


@pytest.mark.django_db
def test_principal_cuidador_can_register_toma_for_patient(api_client):
    paciente = PacienteFactory(puede_autogestionarse=False)
    principal = _make_principal(paciente)
    medicacion = MedicacionFactory(paciente=paciente)
    horario = HorarioFactory(medicacion=medicacion)
    api_client.force_authenticate(principal)

    resp = api_client.post(f"/api/horarios/{horario.id}/registrar/")

    assert resp.status_code == 201
    registro = RegistroToma.objects.get(horario=horario)
    assert registro.registrado_por_id == principal.id


@pytest.mark.django_db
def test_duplicate_registration_same_day_returns_400(api_client):
    paciente = PacienteFactory(puede_autogestionarse=True)
    medicacion = MedicacionFactory(paciente=paciente)
    horario = HorarioFactory(medicacion=medicacion)
    api_client.force_authenticate(paciente.usuario)

    first = api_client.post(f"/api/horarios/{horario.id}/registrar/")
    assert first.status_code == 201

    second = api_client.post(f"/api/horarios/{horario.id}/registrar/")

    assert second.status_code == 400
    assert RegistroToma.objects.filter(horario=horario).count() == 1


@pytest.mark.django_db
def test_unrelated_user_cannot_register_toma(api_client):
    paciente = PacienteFactory(puede_autogestionarse=True)
    medicacion = MedicacionFactory(paciente=paciente)
    horario = HorarioFactory(medicacion=medicacion)
    unrelated = UserFactory()
    api_client.force_authenticate(unrelated)

    resp = api_client.post(f"/api/horarios/{horario.id}/registrar/")

    assert resp.status_code == 403
    assert not RegistroToma.objects.filter(horario=horario).exists()


@pytest.mark.django_db
def test_register_toma_requires_authentication(api_client):
    paciente = PacienteFactory(puede_autogestionarse=True)
    medicacion = MedicacionFactory(paciente=paciente)
    horario = HorarioFactory(medicacion=medicacion)

    resp = api_client.post(f"/api/horarios/{horario.id}/registrar/")

    assert resp.status_code in (401, 403)


@pytest.mark.django_db
def test_cannot_register_toma_for_archived_patient(api_client):
    """Foco de revisión (finding 6 de la revisión final): archivar un
    paciente (`Paciente.activo=False`) tiene que bloquear de verdad las
    escrituras nuevas, incluyendo registrar una toma."""
    paciente = PacienteFactory(puede_autogestionarse=True, activo=False)
    medicacion = MedicacionFactory(paciente=paciente)
    horario = HorarioFactory(medicacion=medicacion)
    api_client.force_authenticate(paciente.usuario)

    resp = api_client.post(f"/api/horarios/{horario.id}/registrar/")

    assert resp.status_code in (400, 403)
    assert not RegistroToma.objects.filter(horario=horario).exists()


@pytest.mark.django_db
def test_register_toma_for_inactive_medicacion_returns_400(api_client):
    paciente = PacienteFactory(puede_autogestionarse=True)
    medicacion = MedicacionFactory(paciente=paciente, activa=False)
    horario = HorarioFactory(medicacion=medicacion)
    api_client.force_authenticate(paciente.usuario)

    resp = api_client.post(f"/api/horarios/{horario.id}/registrar/")

    assert resp.status_code == 400
    assert not RegistroToma.objects.filter(horario=horario).exists()


# -- DELETE /api/horarios/<id>/registrar/ (deshacer) -------------------------


@pytest.mark.django_db
def test_puedes_deshacer_tu_propia_toma_de_hoy(api_client):
    paciente = PacienteFactory()
    principal = _make_principal(paciente)
    horario = HorarioFactory(medicacion__paciente=paciente)
    RegistroToma.objects.create(
        horario=horario, fecha=timezone.localdate(), registrado_por=principal
    )
    api_client.force_authenticate(principal)

    resp = api_client.delete(f"/api/horarios/{horario.id}/registrar/")

    assert resp.status_code == 204
    assert not RegistroToma.objects.filter(
        horario=horario, fecha=timezone.localdate()
    ).exists()


@pytest.mark.django_db
def test_no_puedes_deshacer_la_toma_de_otro_cuidador(api_client):
    paciente = PacienteFactory()
    principal = _make_principal(paciente)
    secundario = _make_secundario(paciente)
    horario = HorarioFactory(medicacion__paciente=paciente)
    RegistroToma.objects.create(
        horario=horario, fecha=timezone.localdate(), registrado_por=principal
    )
    api_client.force_authenticate(secundario)

    resp = api_client.delete(f"/api/horarios/{horario.id}/registrar/")

    assert resp.status_code == 404
    assert RegistroToma.objects.filter(horario=horario).exists()


@pytest.mark.django_db
def test_no_puedes_deshacer_una_toma_de_ayer(api_client):
    paciente = PacienteFactory()
    principal = _make_principal(paciente)
    horario = HorarioFactory(medicacion__paciente=paciente)
    ayer = timezone.localdate() - timedelta(days=1)
    RegistroToma.objects.create(horario=horario, fecha=ayer, registrado_por=principal)
    api_client.force_authenticate(principal)

    resp = api_client.delete(f"/api/horarios/{horario.id}/registrar/")

    assert resp.status_code == 404
    assert RegistroToma.objects.filter(horario=horario, fecha=ayer).exists()


@pytest.mark.django_db
def test_deshacer_sin_toma_registrada_da_404(api_client):
    paciente = PacienteFactory()
    principal = _make_principal(paciente)
    horario = HorarioFactory(medicacion__paciente=paciente)
    api_client.force_authenticate(principal)

    resp = api_client.delete(f"/api/horarios/{horario.id}/registrar/")

    assert resp.status_code == 404
