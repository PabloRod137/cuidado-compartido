"""Tests de la API para GET /api/pacientes/<id>/auditoria/ (solo
lectura, solo el principal).

Cubre: el principal puede leer el log (del más reciente al más antiguo,
limitado a ese paciente); se deniega a secundarios, usuarios sin
relación y al propio paciente; y el recurso es estrictamente de solo
lectura (POST/PATCH/DELETE se rechazan y nunca tocan ninguna fila de
LogAuditoria).
"""
import datetime

import pytest

from apps.pacientes.models import LogAuditoria, RelacionCuidado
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


def _make_secundario(paciente):
    secundario = UserFactory()
    RelacionCuidado.objects.create(
        cuidador=secundario,
        paciente=paciente,
        rol=RelacionCuidado.Rol.SECUNDARIO,
        activo=True,
    )
    return secundario


def _make_log(actor, paciente, accion, creado_en):
    """`creado_en` es auto_now_add, así que aquí se fija explícitamente
    después de crear la fila, para poder controlar la línea de tiempo
    sin depender del orden de inserción."""
    log = LogAuditoria.objects.create(
        actor=actor,
        paciente=paciente,
        accion=accion,
        detalle="",
    )
    LogAuditoria.objects.filter(pk=log.pk).update(creado_en=creado_en)
    log.refresh_from_db()
    return log


@pytest.mark.django_db
def test_principal_can_read_audit_log(api_client):
    paciente = PacienteFactory()
    principal = _make_principal(paciente)
    _make_log(
        principal,
        paciente,
        LogAuditoria.Accion.CAMBIAR_AUTONOMIA,
        datetime.datetime(2026, 1, 1, 10, 0, tzinfo=datetime.timezone.utc),
    )
    api_client.force_authenticate(principal)

    resp = api_client.get(f"/api/pacientes/{paciente.id}/auditoria/")

    assert resp.status_code == 200
    assert len(resp.data) == 1
    entry = resp.data[0]
    assert entry["accion"] == "cambiar_autonomia"
    assert entry["actor"] == principal.id
    assert entry["actor_username"] == principal.username
    assert entry["paciente"] == paciente.id
    assert "creado_en" in entry


@pytest.mark.django_db
def test_secundario_cannot_read_audit_log(api_client):
    paciente = PacienteFactory()
    _make_principal(paciente)
    secundario = _make_secundario(paciente)
    api_client.force_authenticate(secundario)

    resp = api_client.get(f"/api/pacientes/{paciente.id}/auditoria/")

    assert resp.status_code == 403


@pytest.mark.django_db
def test_unrelated_user_cannot_read_audit_log(api_client):
    paciente = PacienteFactory()
    _make_principal(paciente)
    api_client.force_authenticate(UserFactory())

    resp = api_client.get(f"/api/pacientes/{paciente.id}/auditoria/")

    assert resp.status_code == 403


@pytest.mark.django_db
def test_patient_themself_cannot_read_audit_log(api_client):
    paciente = PacienteFactory()
    _make_principal(paciente)
    api_client.force_authenticate(paciente.usuario)

    resp = api_client.get(f"/api/pacientes/{paciente.id}/auditoria/")

    assert resp.status_code == 403


@pytest.mark.django_db
def test_audit_log_requires_authentication(api_client):
    paciente = PacienteFactory()
    _make_principal(paciente)

    resp = api_client.get(f"/api/pacientes/{paciente.id}/auditoria/")

    assert resp.status_code in (401, 403)


@pytest.mark.django_db
def test_principal_of_other_patient_cannot_read_audit_log(api_client):
    paciente_a = PacienteFactory()
    principal_a = _make_principal(paciente_a)
    paciente_b = PacienteFactory()
    _make_principal(paciente_b)
    api_client.force_authenticate(principal_a)

    resp = api_client.get(f"/api/pacientes/{paciente_b.id}/auditoria/")

    assert resp.status_code == 403


@pytest.mark.django_db
def test_audit_log_unknown_paciente_returns_404(api_client):
    user = UserFactory()
    api_client.force_authenticate(user)

    resp = api_client.get("/api/pacientes/999999/auditoria/")

    assert resp.status_code == 404


@pytest.mark.django_db
def test_audit_log_ordered_newest_first(api_client):
    paciente = PacienteFactory()
    principal = _make_principal(paciente)
    # Si se insertaran de más antiguo a más reciente, una implementación
    # ingenua que solo ordene por id ascendente pasaría el test por
    # casualidad -- por eso se insertan fuera de orden cronológico.
    medio = _make_log(
        principal,
        paciente,
        LogAuditoria.Accion.INVITAR_CUIDADOR,
        datetime.datetime(2026, 3, 1, 12, 0, tzinfo=datetime.timezone.utc),
    )
    antiguo = _make_log(
        principal,
        paciente,
        LogAuditoria.Accion.CAMBIAR_AUTONOMIA,
        datetime.datetime(2026, 1, 1, 9, 0, tzinfo=datetime.timezone.utc),
    )
    reciente = _make_log(
        principal,
        paciente,
        LogAuditoria.Accion.ARCHIVAR_PACIENTE,
        datetime.datetime(2026, 6, 1, 18, 0, tzinfo=datetime.timezone.utc),
    )
    api_client.force_authenticate(principal)

    resp = api_client.get(f"/api/pacientes/{paciente.id}/auditoria/")

    assert resp.status_code == 200
    ids = [entry["id"] for entry in resp.data]
    assert ids == [reciente.id, medio.id, antiguo.id]


@pytest.mark.django_db
def test_audit_log_only_returns_rows_for_requested_patient(api_client):
    paciente = PacienteFactory()
    principal = _make_principal(paciente)
    otro = PacienteFactory()
    otro_principal = _make_principal(otro)
    propio = _make_log(
        principal,
        paciente,
        LogAuditoria.Accion.CAMBIAR_AUTONOMIA,
        datetime.datetime(2026, 2, 1, tzinfo=datetime.timezone.utc),
    )
    _make_log(
        otro_principal,
        otro,
        LogAuditoria.Accion.ARCHIVAR_PACIENTE,
        datetime.datetime(2026, 2, 2, tzinfo=datetime.timezone.utc),
    )
    api_client.force_authenticate(principal)

    resp = api_client.get(f"/api/pacientes/{paciente.id}/auditoria/")

    assert resp.status_code == 200
    assert [entry["id"] for entry in resp.data] == [propio.id]


# -- Solo lectura: sin rutas de escritura ------------------------------------


@pytest.mark.django_db
@pytest.mark.parametrize("method", ["post", "patch", "put", "delete"])
def test_audit_log_rejects_write_methods_and_writes_nothing(api_client, method):
    paciente = PacienteFactory()
    principal = _make_principal(paciente)
    _make_log(
        principal,
        paciente,
        LogAuditoria.Accion.CAMBIAR_AUTONOMIA,
        datetime.datetime(2026, 2, 1, tzinfo=datetime.timezone.utc),
    )
    antes = LogAuditoria.objects.count()
    api_client.force_authenticate(principal)

    resp = getattr(api_client, method)(
        f"/api/pacientes/{paciente.id}/auditoria/",
        {"accion": "archivar_paciente", "detalle": "x"},
        format="json",
    )

    assert resp.status_code == 405
    assert LogAuditoria.objects.count() == antes
