"""Tests for the pacientes app's server-rendered templates (Task 16).

These are a SEPARATE surface from `test_api_pacientes.py` /
`test_api_auditoria.py` (the DRF API, Tasks 9/14): the "formularios
validados" the grading guide requires. Permission checks must reuse
the same domain functions as the API (`permissions.es_principal`), so
these tests mirror the API tests' 403-for-wrong-role coverage.
"""
import datetime

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse

from apps.pacientes.models import LogAuditoria, Paciente, RelacionCuidado
from apps.pacientes.tests.factories import PacienteFactory, UserFactory

User = get_user_model()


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


# -- GET /pacientes/ ("Mis pacientes" -- finding 2 of the final review) -----


@pytest.mark.django_db
def test_mis_pacientes_requires_login_redirects_anonymous(client):
    resp = client.get(reverse("pacientes:mis-pacientes"))
    assert resp.status_code == 302


@pytest.mark.django_db
def test_mis_pacientes_is_the_login_redirect_target(client):
    """Review Focus: before this fix, LOGIN_REDIRECT_URL always sent
    every role straight to "crear paciente", with no page listing a
    user's existing patients to navigate from."""
    User.objects.create_user(username="ana", password="s3cret-pass-123")

    resp = client.post(reverse("login"), {"username": "ana", "password": "s3cret-pass-123"})

    assert resp.status_code == 302
    assert resp.url == reverse("pacientes:mis-pacientes")


@pytest.mark.django_db
def test_principal_sees_their_patient_with_links_in_mis_pacientes(client):
    paciente = PacienteFactory(nombre="Abuela Rosa")
    principal = _make_principal(paciente)
    client.force_login(principal)

    resp = client.get(reverse("pacientes:mis-pacientes"))

    assert resp.status_code == 200
    assert b"Abuela Rosa" in resp.content
    assert reverse("seguimiento:listas", args=[paciente.id]).encode() in resp.content
    assert reverse("panel:informe", args=[paciente.id]).encode() in resp.content
    assert reverse("panel:panel-app", args=[paciente.id]).encode() in resp.content
    # Principal-only management links are offered too.
    assert reverse("pacientes:cuidadores", args=[paciente.id]).encode() in resp.content
    assert reverse("pacientes:auditoria", args=[paciente.id]).encode() in resp.content


@pytest.mark.django_db
def test_secundario_sees_patient_but_not_principal_only_links_in_mis_pacientes(client):
    paciente = PacienteFactory(nombre="Abuelo Pedro")
    secundario = _make_secundario(paciente)
    client.force_login(secundario)

    resp = client.get(reverse("pacientes:mis-pacientes"))

    assert resp.status_code == 200
    assert b"Abuelo Pedro" in resp.content
    assert reverse("seguimiento:listas", args=[paciente.id]).encode() in resp.content
    # Not a principal: no link to cuidador management/auditoria.
    assert reverse("pacientes:auditoria", args=[paciente.id]).encode() not in resp.content


@pytest.mark.django_db
def test_patient_sees_their_own_record_in_mis_pacientes(client):
    paciente = PacienteFactory(nombre="Paciente Autonomo")
    client.force_login(paciente.usuario)

    resp = client.get(reverse("pacientes:mis-pacientes"))

    assert resp.status_code == 200
    assert b"Paciente Autonomo" in resp.content
    assert reverse("seguimiento:listas", args=[paciente.id]).encode() in resp.content


@pytest.mark.django_db
def test_user_with_no_patients_sees_empty_state_in_mis_pacientes(client):
    user = UserFactory()
    client.force_login(user)

    resp = client.get(reverse("pacientes:mis-pacientes"))

    assert resp.status_code == 200
    assert b"Todav" in resp.content  # "Todavia no tienes pacientes..."


@pytest.mark.django_db
def test_mis_pacientes_never_shows_an_unrelated_users_patient(client):
    """Cross-user isolation: a caregiver must only ever see their own
    patients here, never another caregiver's."""
    paciente_ajeno = PacienteFactory(nombre="Paciente de Otro")
    _make_principal(paciente_ajeno)
    unrelated = UserFactory()
    client.force_login(unrelated)

    resp = client.get(reverse("pacientes:mis-pacientes"))

    assert resp.status_code == 200
    assert b"Paciente de Otro" not in resp.content


@pytest.mark.django_db
def test_revoked_secundario_no_longer_sees_patient_in_mis_pacientes(client):
    paciente = PacienteFactory(nombre="Paciente Revocado")
    secundario = _make_secundario(paciente, activo=False)
    client.force_login(secundario)

    resp = client.get(reverse("pacientes:mis-pacientes"))

    assert resp.status_code == 200
    assert b"Paciente Revocado" not in resp.content


# -- Login / logout (django.contrib.auth.views, our own template) ----------


@pytest.mark.django_db
def test_login_page_renders_form(client):
    resp = client.get(reverse("login"))

    assert resp.status_code == 200
    assert b"<form" in resp.content


@pytest.mark.django_db
def test_login_with_valid_credentials_authenticates(client):
    User.objects.create_user(username="ana", password="s3cret-pass-123")

    resp = client.post(reverse("login"), {"username": "ana", "password": "s3cret-pass-123"})

    assert resp.status_code == 302
    resp2 = client.get(reverse("pacientes:paciente-create"))
    assert resp2.status_code == 200


@pytest.mark.django_db
def test_login_with_invalid_credentials_shows_error(client):
    User.objects.create_user(username="ana", password="s3cret-pass-123")

    resp = client.post(reverse("login"), {"username": "ana", "password": "wrong"})

    assert resp.status_code == 200
    assert b"<form" in resp.content
    resp2 = client.get(reverse("pacientes:paciente-create"))
    # Not authenticated: redirected to login.
    assert resp2.status_code == 302


@pytest.mark.django_db
def test_logout_logs_user_out(client):
    user = UserFactory()
    client.force_login(user)

    resp = client.post(reverse("logout"))

    assert resp.status_code == 302
    resp2 = client.get(reverse("pacientes:paciente-create"))
    assert resp2.status_code == 302


# -- GET/POST /pacientes/nuevo/ ----------------------------------------------


@pytest.mark.django_db
def test_paciente_create_requires_login_redirects_anonymous(client):
    resp = client.get(reverse("pacientes:paciente-create"))
    assert resp.status_code == 302


@pytest.mark.django_db
def test_authenticated_user_can_create_paciente(client):
    user = UserFactory()
    client.force_login(user)

    resp = client.post(
        reverse("pacientes:paciente-create"),
        {
            "username": "abuela_rosa",
            "password": "s3cret-pass-123",
            "nombre": "Abuela Rosa",
            "fecha_nacimiento": "1940-05-10",
            "condiciones_cronicas": "Hipertension",
        },
    )

    assert resp.status_code == 302
    paciente = Paciente.objects.get(nombre="Abuela Rosa")
    # The patient has their own, distinct account -- never the
    # submitting caregiver's (see Task 9's ruling).
    assert paciente.usuario_id != user.id
    assert paciente.usuario.username == "abuela_rosa"
    relacion = RelacionCuidado.objects.get(paciente=paciente, cuidador=user)
    assert relacion.rol == RelacionCuidado.Rol.PRINCIPAL
    assert relacion.activo is True


@pytest.mark.django_db
def test_create_paciente_rejects_duplicate_username(client):
    UserFactory(username="ya_existe")
    user = UserFactory()
    client.force_login(user)

    resp = client.post(
        reverse("pacientes:paciente-create"),
        {
            "username": "ya_existe",
            "password": "s3cret-pass-123",
            "nombre": "Alguien",
            "fecha_nacimiento": "1940-05-10",
        },
    )

    assert resp.status_code == 200
    assert not Paciente.objects.filter(nombre="Alguien").exists()


# -- GET/POST /pacientes/<id>/cuidadores/nuevo/ ------------------------------


@pytest.mark.django_db
def test_cuidador_invite_requires_login_redirects_anonymous(client):
    paciente = PacienteFactory()
    resp = client.get(reverse("pacientes:cuidador-create", args=[paciente.id]))
    assert resp.status_code == 302


@pytest.mark.django_db
def test_secundario_gets_403_on_cuidador_invite_form(client):
    paciente = PacienteFactory()
    secundario = _make_secundario(paciente)
    client.force_login(secundario)

    resp = client.post(
        reverse("pacientes:cuidador-create", args=[paciente.id]),
        {"username": "otro_cuidador", "password": "s3cret-pass-123"},
    )

    assert resp.status_code == 403
    assert not User.objects.filter(username="otro_cuidador").exists()


@pytest.mark.django_db
def test_unrelated_user_gets_403_on_cuidador_invite_form(client):
    paciente = PacienteFactory()
    unrelated = UserFactory()
    client.force_login(unrelated)

    resp = client.get(reverse("pacientes:cuidador-create", args=[paciente.id]))

    assert resp.status_code == 403


@pytest.mark.django_db
def test_principal_can_invite_cuidador_via_form(client):
    paciente = PacienteFactory()
    principal = _make_principal(paciente)
    client.force_login(principal)

    resp = client.post(
        reverse("pacientes:cuidador-create", args=[paciente.id]),
        {"username": "nuevo_cuidador", "password": "s3cret-pass-123"},
    )

    assert resp.status_code == 302
    nuevo = User.objects.get(username="nuevo_cuidador")
    relacion = RelacionCuidado.objects.get(paciente=paciente, cuidador=nuevo)
    assert relacion.rol == RelacionCuidado.Rol.SECUNDARIO
    assert relacion.activo is True
    assert LogAuditoria.objects.filter(
        paciente=paciente,
        actor=principal,
        accion=LogAuditoria.Accion.INVITAR_CUIDADOR,
    ).exists()


# -- GET/POST /pacientes/<id>/autonomia/ -------------------------------------
# (the two tests explicitly named in the task brief, plus coverage of the
# success path)


@pytest.mark.django_db
def test_login_required_redirects_anonymous_user(client):
    paciente = PacienteFactory()
    resp = client.get(reverse("pacientes:autonomia", args=[paciente.id]))
    assert resp.status_code == 302


@pytest.mark.django_db
def test_secundario_gets_403_on_autonomia_form(client):
    paciente = PacienteFactory(puede_autogestionarse=False)
    secundario = _make_secundario(paciente)
    client.force_login(secundario)

    resp = client.post(
        reverse("pacientes:autonomia", args=[paciente.id]),
        {"puede_autogestionarse": True},
    )

    assert resp.status_code == 403
    paciente.refresh_from_db()
    assert paciente.puede_autogestionarse is False


@pytest.mark.django_db
def test_principal_can_update_autonomia_via_form(client):
    paciente = PacienteFactory(puede_autogestionarse=False)
    principal = _make_principal(paciente)
    client.force_login(principal)

    resp = client.post(
        reverse("pacientes:autonomia", args=[paciente.id]),
        {"puede_autogestionarse": True},
    )

    assert resp.status_code == 302
    paciente.refresh_from_db()
    assert paciente.puede_autogestionarse is True
    assert LogAuditoria.objects.filter(
        paciente=paciente,
        actor=principal,
        accion=LogAuditoria.Accion.CAMBIAR_AUTONOMIA,
    ).exists()


@pytest.mark.django_db
def test_unrelated_user_gets_403_on_autonomia_form(client):
    paciente = PacienteFactory()
    unrelated = UserFactory()
    client.force_login(unrelated)

    resp = client.get(reverse("pacientes:autonomia", args=[paciente.id]))

    assert resp.status_code == 403


# -- GET /pacientes/<id>/auditoria/ ------------------------------------------


@pytest.mark.django_db
def test_auditoria_requires_login_redirects_anonymous(client):
    paciente = PacienteFactory()
    resp = client.get(reverse("pacientes:auditoria", args=[paciente.id]))
    assert resp.status_code == 302


@pytest.mark.django_db
def test_secundario_gets_403_on_auditoria_view(client):
    paciente = PacienteFactory()
    _make_principal(paciente)
    secundario = _make_secundario(paciente)
    client.force_login(secundario)

    resp = client.get(reverse("pacientes:auditoria", args=[paciente.id]))

    assert resp.status_code == 403


@pytest.mark.django_db
def test_patient_themself_gets_403_on_auditoria_view(client):
    paciente = PacienteFactory()
    _make_principal(paciente)
    client.force_login(paciente.usuario)

    resp = client.get(reverse("pacientes:auditoria", args=[paciente.id]))

    assert resp.status_code == 403


@pytest.mark.django_db
def test_principal_can_view_auditoria(client):
    paciente = PacienteFactory()
    principal = _make_principal(paciente)
    log_antiguo = LogAuditoria.objects.create(
        actor=principal,
        paciente=paciente,
        accion=LogAuditoria.Accion.CAMBIAR_AUTONOMIA,
        detalle="False -> True",
    )
    LogAuditoria.objects.filter(pk=log_antiguo.pk).update(
        creado_en=datetime.datetime(2026, 1, 1, tzinfo=datetime.timezone.utc)
    )
    log_reciente = LogAuditoria.objects.create(
        actor=principal,
        paciente=paciente,
        accion=LogAuditoria.Accion.INVITAR_CUIDADOR,
        detalle="Invitado: x",
    )
    LogAuditoria.objects.filter(pk=log_reciente.pk).update(
        creado_en=datetime.datetime(2026, 6, 1, tzinfo=datetime.timezone.utc)
    )
    client.force_login(principal)

    resp = client.get(reverse("pacientes:auditoria", args=[paciente.id]))

    assert resp.status_code == 200
    logs = list(resp.context["logs"])
    assert [log.id for log in logs] == [log_reciente.id, log_antiguo.id]


@pytest.mark.django_db
def test_auditoria_only_shows_rows_for_requested_patient(client):
    paciente = PacienteFactory()
    principal = _make_principal(paciente)
    otro_paciente = PacienteFactory()
    otro_principal = _make_principal(otro_paciente)
    LogAuditoria.objects.create(
        actor=otro_principal,
        paciente=otro_paciente,
        accion=LogAuditoria.Accion.ARCHIVAR_PACIENTE,
    )
    client.force_login(principal)

    resp = client.get(reverse("pacientes:auditoria", args=[paciente.id]))

    assert resp.status_code == 200
    assert list(resp.context["logs"]) == []


@pytest.mark.django_db
def test_auditoria_view_rejects_post(client):
    paciente = PacienteFactory()
    principal = _make_principal(paciente)
    client.force_login(principal)

    resp = client.post(reverse("pacientes:auditoria", args=[paciente.id]), {})

    assert resp.status_code == 405


# -- GET /pacientes/<id>/cuidadores/ and POST /pacientes/relaciones/<id>/revocar/
# (finding 7 of the final review: minimal UI to revoke a secundario's access)


@pytest.mark.django_db
def test_cuidadores_list_requires_login_redirects_anonymous(client):
    paciente = PacienteFactory()
    resp = client.get(reverse("pacientes:cuidadores", args=[paciente.id]))
    assert resp.status_code == 302


@pytest.mark.django_db
def test_secundario_gets_403_on_cuidadores_list(client):
    paciente = PacienteFactory()
    secundario = _make_secundario(paciente)
    client.force_login(secundario)

    resp = client.get(reverse("pacientes:cuidadores", args=[paciente.id]))

    assert resp.status_code == 403


@pytest.mark.django_db
def test_principal_sees_principal_and_secundario_in_cuidadores_list(client):
    paciente = PacienteFactory()
    principal = _make_principal(paciente)
    secundario = _make_secundario(paciente)
    client.force_login(principal)

    resp = client.get(reverse("pacientes:cuidadores", args=[paciente.id]))

    assert resp.status_code == 200
    assert principal.username.encode() in resp.content
    assert secundario.username.encode() in resp.content


@pytest.mark.django_db
def test_principal_can_revoke_secundario_via_template_action(client):
    paciente = PacienteFactory()
    principal = _make_principal(paciente)
    secundario = _make_secundario(paciente)
    relacion = RelacionCuidado.objects.get(paciente=paciente, cuidador=secundario)
    client.force_login(principal)

    resp = client.post(reverse("pacientes:relacion-revocar", args=[relacion.id]))

    assert resp.status_code == 302
    relacion.refresh_from_db()
    assert relacion.activo is False


@pytest.mark.django_db
def test_revoking_last_active_principal_via_template_action_is_rejected(client):
    paciente = PacienteFactory()
    principal = _make_principal(paciente)
    relacion = RelacionCuidado.objects.get(paciente=paciente, cuidador=principal)
    client.force_login(principal)

    resp = client.post(reverse("pacientes:relacion-revocar", args=[relacion.id]))

    assert resp.status_code == 302
    relacion.refresh_from_db()
    assert relacion.activo is True


@pytest.mark.django_db
def test_secundario_cannot_revoke_via_template_action(client):
    paciente = PacienteFactory()
    principal = _make_principal(paciente)
    secundario = _make_secundario(paciente)
    relacion_principal = RelacionCuidado.objects.get(paciente=paciente, cuidador=principal)
    client.force_login(secundario)

    resp = client.post(reverse("pacientes:relacion-revocar", args=[relacion_principal.id]))

    assert resp.status_code == 403
    relacion_principal.refresh_from_db()
    assert relacion_principal.activo is True
