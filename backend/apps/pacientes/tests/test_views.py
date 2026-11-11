"""Tests para las plantillas renderizadas en servidor de la app de
pacientes (Tarea 16).

Esta es una superficie SEPARADA de `test_api_pacientes.py` /
`test_api_auditoria.py` (la API de DRF, Tareas 9/14): son los
"formularios validados" que pide la guía de evaluación. Las
comprobaciones de permisos tienen que reutilizar las mismas funciones
de dominio que la API (`permissions.es_principal`), así que estos
tests reflejan la misma cobertura de 403-por-rol-incorrecto que los
tests de la API.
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


# -- GET /pacientes/ ("Mis pacientes" -- finding 2 de la revisión final) ---


@pytest.mark.django_db
def test_mis_pacientes_requires_login_redirects_anonymous(client):
    resp = client.get(reverse("pacientes:mis-pacientes"))
    assert resp.status_code == 302


@pytest.mark.django_db
def test_mis_pacientes_is_the_login_redirect_target(client):
    """Foco de la revisión: antes de este arreglo, LOGIN_REDIRECT_URL
    mandaba siempre a cualquier rol directamente a "crear paciente",
    sin ninguna página que listara los pacientes ya existentes del
    usuario desde la que navegar."""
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
    # También se ofrecen los enlaces de gestión que son solo para el
    # principal.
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
    # No es principal: no hay enlace a la gestión de cuidadores ni a la
    # auditoría.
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
    assert b"Todav" in resp.content  # "Todavia no tienes pacientes..." (el mensaje del estado vacío)


@pytest.mark.django_db
def test_mis_pacientes_never_shows_an_unrelated_users_patient(client):
    """Aislamiento entre usuarios: un cuidador solo debe ver aquí sus
    propios pacientes, nunca los de otro cuidador."""
    paciente_ajeno = PacienteFactory(nombre="Paciente de Otro")
    _make_principal(paciente_ajeno)
    unrelated = UserFactory()
    client.force_login(unrelated)

    resp = client.get(reverse("pacientes:mis-pacientes"))

    assert resp.status_code == 200
    assert b"Paciente de Otro" not in resp.content


@pytest.mark.django_db
def test_mis_pacientes_enlaza_al_panel_por_nombre(client):
    paciente = PacienteFactory(nombre="Abuela Rosa")
    principal = _make_principal(paciente)
    client.force_login(principal)

    resp = client.get(reverse("pacientes:mis-pacientes"))

    assert resp.status_code == 200
    assert reverse("panel:panel-app", args=[paciente.id]).encode() in resp.content
    assert "Seguimiento clínico".encode() in resp.content
    assert b"Cuidadores y permisos" in resp.content
    assert "Informe para el médico".encode() in resp.content
    assert "Historial de cambios".encode() in resp.content


@pytest.mark.django_db
def test_revoked_secundario_no_longer_sees_patient_in_mis_pacientes(client):
    paciente = PacienteFactory(nombre="Paciente Revocado")
    secundario = _make_secundario(paciente, activo=False)
    client.force_login(secundario)

    resp = client.get(reverse("pacientes:mis-pacientes"))

    assert resp.status_code == 200
    assert b"Paciente Revocado" not in resp.content


# -- Login / logout (django.contrib.auth.views, con nuestra propia plantilla) --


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
    # No está autenticado: se le redirige al login.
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
    # El paciente tiene su propia cuenta, distinta -- nunca la del
    # cuidador que envía el formulario (ver lo decidido en la Tarea 9).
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
# (los dos tests que se piden explícitamente en el brief de la tarea,
# más la cobertura del camino en el que todo sale bien)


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


@pytest.mark.django_db
def test_historial_tiene_enlace_de_vuelta_al_panel(client):
    paciente = PacienteFactory()
    principal = _make_principal(paciente)
    client.force_login(principal)

    resp = client.get(reverse("pacientes:auditoria", args=[paciente.id]))

    assert reverse("panel:panel-app", args=[paciente.id]).encode() in resp.content


# -- GET /pacientes/<id>/cuidadores/ y POST /pacientes/relaciones/<id>/revocar/
# (finding 7 de la revisión final: interfaz mínima para revocar el
# acceso de un secundario)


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
def test_cuidador_form_tiene_enlace_de_vuelta_al_panel(client):
    paciente = PacienteFactory()
    principal = _make_principal(paciente)
    client.force_login(principal)

    resp = client.get(reverse("pacientes:cuidador-create", args=[paciente.id]))

    assert reverse("panel:panel-app", args=[paciente.id]).encode() in resp.content


@pytest.mark.django_db
def test_autonomia_tiene_enlace_de_vuelta_al_panel(client):
    paciente = PacienteFactory()
    principal = _make_principal(paciente)
    client.force_login(principal)

    resp = client.get(reverse("pacientes:autonomia", args=[paciente.id]))

    assert reverse("panel:panel-app", args=[paciente.id]).encode() in resp.content


@pytest.mark.django_db
def test_cuidadores_y_permisos_usa_la_etiqueta_consistente_con_el_hub(client):
    """Hallazgo de la revisión final: el pill de 'Cuidadores y permisos'
    seguía diciendo 'Ver auditoría' en vez de 'Historial de cambios',
    el mismo tipo de inconsistencia (misma URL, dos nombres distintos
    en dos pantallas) que esta ronda se propuso arreglar."""
    paciente = PacienteFactory()
    principal = _make_principal(paciente)
    client.force_login(principal)

    resp = client.get(reverse("pacientes:cuidadores", args=[paciente.id]))

    assert b"Historial de cambios" in resp.content
    assert b"Ver auditor" not in resp.content


@pytest.mark.django_db
def test_cuidador_form_usa_la_etiqueta_consistente_con_el_hub(client):
    paciente = PacienteFactory()
    principal = _make_principal(paciente)
    client.force_login(principal)

    resp = client.get(reverse("pacientes:cuidador-create", args=[paciente.id]))

    assert b"Historial de cambios" in resp.content
    assert b"Ver historial" not in resp.content


@pytest.mark.django_db
def test_cuidadores_incluye_formulario_de_autonomia(client):
    paciente = PacienteFactory()
    principal = _make_principal(paciente)
    client.force_login(principal)

    resp = client.get(reverse("pacientes:cuidadores", args=[paciente.id]))

    assert resp.status_code == 200
    assert "autonomia_form" in resp.context


@pytest.mark.django_db
def test_secundario_no_accede_a_cuidadores_y_permisos(client):
    paciente = PacienteFactory()
    _make_principal(paciente)
    secundario = _make_secundario(paciente)
    client.force_login(secundario)

    resp = client.get(reverse("pacientes:cuidadores", args=[paciente.id]))

    assert resp.status_code == 403


@pytest.mark.django_db
def test_guardar_autonomia_redirige_a_cuidadores(client):
    paciente = PacienteFactory()
    principal = _make_principal(paciente)
    client.force_login(principal)

    resp = client.post(
        reverse("pacientes:autonomia", args=[paciente.id]),
        {"puede_autogestionarse": True},
    )

    assert resp.status_code == 302
    assert resp.url == reverse("pacientes:cuidadores", args=[paciente.id])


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


# -- POST /pacientes/relaciones/<id>/ascender/ -------------------------------


@pytest.mark.django_db
def test_principal_puede_ascender_a_secundario(client):
    paciente = PacienteFactory()
    principal = _make_principal(paciente)
    secundario = _make_secundario(paciente)
    relacion = RelacionCuidado.objects.get(paciente=paciente, cuidador=secundario)
    client.force_login(principal)

    resp = client.post(reverse("pacientes:relacion-ascender", args=[relacion.id]))

    relacion.refresh_from_db()
    assert resp.status_code == 302
    assert relacion.rol == RelacionCuidado.Rol.PRINCIPAL
    assert LogAuditoria.objects.filter(
        paciente=paciente, accion=LogAuditoria.Accion.ASCENDER_CUIDADOR
    ).exists()


@pytest.mark.django_db
def test_secundario_no_puede_ascender_a_nadie(client):
    paciente = PacienteFactory()
    _make_principal(paciente)
    secundario = _make_secundario(paciente)
    otro_secundario = _make_secundario(paciente)
    relacion = RelacionCuidado.objects.get(paciente=paciente, cuidador=otro_secundario)
    client.force_login(secundario)

    resp = client.post(reverse("pacientes:relacion-ascender", args=[relacion.id]))

    assert resp.status_code == 403
    relacion.refresh_from_db()
    assert relacion.rol == RelacionCuidado.Rol.SECUNDARIO


@pytest.mark.django_db
def test_no_se_puede_ascender_una_relacion_de_otro_paciente(client):
    paciente_propio = PacienteFactory()
    principal = _make_principal(paciente_propio)
    paciente_ajeno = PacienteFactory()
    secundario_ajeno = _make_secundario(paciente_ajeno)
    relacion_ajena = RelacionCuidado.objects.get(
        paciente=paciente_ajeno, cuidador=secundario_ajeno
    )
    client.force_login(principal)

    resp = client.post(reverse("pacientes:relacion-ascender", args=[relacion_ajena.id]))

    assert resp.status_code == 403
    relacion_ajena.refresh_from_db()
    assert relacion_ajena.rol == RelacionCuidado.Rol.SECUNDARIO


# -- GET/POST /pacientes/<id>/archivar/ --------------------------------------


@pytest.mark.django_db
def test_principal_puede_ver_confirmacion_de_archivar(client):
    paciente = PacienteFactory()
    principal = _make_principal(paciente)
    client.force_login(principal)

    resp = client.get(reverse("pacientes:paciente-archivar", args=[paciente.id]))

    assert resp.status_code == 200


@pytest.mark.django_db
def test_secundario_no_puede_archivar(client):
    paciente = PacienteFactory()
    _make_principal(paciente)
    secundario = _make_secundario(paciente)
    client.force_login(secundario)

    resp = client.post(reverse("pacientes:paciente-archivar", args=[paciente.id]))

    assert resp.status_code == 403


@pytest.mark.django_db
def test_post_archiva_y_registra_auditoria(client):
    paciente = PacienteFactory()
    principal = _make_principal(paciente)
    client.force_login(principal)

    resp = client.post(reverse("pacientes:paciente-archivar", args=[paciente.id]))

    paciente.refresh_from_db()
    assert resp.status_code == 302
    assert paciente.activo is False
    assert LogAuditoria.objects.filter(
        paciente=paciente, accion=LogAuditoria.Accion.ARCHIVAR_PACIENTE
    ).exists()


@pytest.mark.django_db
def test_post_reactiva_un_paciente_archivado(client):
    paciente = PacienteFactory(activo=False)
    principal = _make_principal(paciente)
    client.force_login(principal)

    resp = client.post(reverse("pacientes:paciente-archivar", args=[paciente.id]))

    paciente.refresh_from_db()
    assert resp.status_code == 302
    assert paciente.activo is True
