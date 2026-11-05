"""Tests de la API para apps.pacientes.

Foco de la revisión (ver el brief de la tarea): estos tests cubren
explícitamente (1) el aislamiento entre pacientes -- un cuidador del
paciente A nunca debe poder ver los datos del paciente B -- y (2) que
revocar el acceso de un cuidador secundario nunca borra ni deja
huérfano el historial (RegistroToma/Nota) que creó mientras estaba
activo; lo único que cambia es su flag RelacionCuidado.activo.
"""
import datetime

import pytest
from django.contrib.auth import get_user_model

from apps.pacientes.models import LogAuditoria, Paciente, RelacionCuidado
from apps.pacientes.permissions import puede_registrar
from apps.pacientes.tests.factories import PacienteFactory, UserFactory
from apps.seguimiento.models import RegistroToma
from apps.seguimiento.tests.factories import HorarioFactory, NotaFactory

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


# -- POST /api/pacientes/ ---------------------------------------------------


@pytest.mark.django_db
def test_crear_paciente_creates_paciente_and_relacion_principal(api_client):
    user = UserFactory()
    api_client.force_authenticate(user)

    resp = api_client.post(
        "/api/pacientes/",
        {
            "username": "abuela_rosa",
            "password": "s3cret-pass-123",
            "nombre": "Abuela Rosa",
            "fecha_nacimiento": "1940-05-10",
            "condiciones_cronicas": "Hipertension",
            "puede_autogestionarse": False,
        },
        format="json",
    )

    assert resp.status_code == 201
    paciente = Paciente.objects.get(pk=resp.data["id"])
    # El paciente tiene su propia cuenta, distinta -- nunca la del
    # cuidador que envía la petición. Si se mezclaran las dos,
    # `puede_autogestionarse` se quedaría como código muerto (ver
    # test_puede_registrar_denies_non_autonomous_patient_on_their_own_record).
    assert paciente.usuario_id != user.id
    assert paciente.usuario.username == "abuela_rosa"
    assert paciente.nombre == "Abuela Rosa"
    relacion = RelacionCuidado.objects.get(paciente=paciente, cuidador=user)
    assert relacion.rol == RelacionCuidado.Rol.PRINCIPAL
    assert relacion.activo is True


@pytest.mark.django_db
def test_crear_paciente_requires_authentication(api_client):
    resp = api_client.post(
        "/api/pacientes/",
        {"nombre": "X", "fecha_nacimiento": "1940-05-10"},
        format="json",
    )
    assert resp.status_code in (401, 403)


@pytest.mark.django_db
def test_puede_registrar_denies_non_autonomous_patient_on_their_own_record(api_client):
    """Foco de la revisión: este es el bug que señaló el controlador --
    cuando `Paciente.usuario` se ponía igual al `request.user` del
    propio cuidador que envía la petición, ese cuidador era a la vez el
    cuidador principal del paciente, así que `es_cuidador` siempre
    devolvía True y `puede_autogestionarse` nunca llegaba a consultarse
    de verdad. Ahora que el paciente tiene su propia cuenta, distinta,
    esto se puede comprobar: el principal (quien hace la llamada) puede
    actuar, pero la propia cuenta del paciente -- con
    `puede_autogestionarse=False` por defecto -- no puede."""
    principal = UserFactory()
    api_client.force_authenticate(principal)

    resp = api_client.post(
        "/api/pacientes/",
        {
            "username": "paciente_no_autonomo",
            "password": "s3cret-pass-123",
            "nombre": "Abuelo Pedro",
            "fecha_nacimiento": "1938-02-20",
        },
        format="json",
    )
    assert resp.status_code == 201
    paciente = Paciente.objects.get(pk=resp.data["id"])
    assert paciente.puede_autogestionarse is False
    assert paciente.usuario_id != principal.id

    # El cuidador principal (quien envió la petición) puede actuar.
    assert puede_registrar(principal, paciente) is True
    # La propia cuenta del paciente no puede: no tiene ninguna
    # RelacionCuidado activa propia, y puede_autogestionarse es False.
    # Registrar tomas o notas todavía no está implementado (son tareas
    # posteriores), así que esto se comprueba directamente contra la
    # función de permisos.
    assert puede_registrar(paciente.usuario, paciente) is False


# -- GET /api/pacientes/<id>/ -----------------------------------------------


@pytest.mark.django_db
def test_get_paciente_allows_principal(api_client):
    paciente = PacienteFactory()
    principal = _make_principal(paciente)
    api_client.force_authenticate(principal)

    resp = api_client.get(f"/api/pacientes/{paciente.id}/")

    assert resp.status_code == 200
    assert resp.data["id"] == paciente.id


@pytest.mark.django_db
def test_get_paciente_allows_active_secundario(api_client):
    paciente = PacienteFactory()
    secundario = _make_secundario(paciente)
    api_client.force_authenticate(secundario)

    resp = api_client.get(f"/api/pacientes/{paciente.id}/")

    assert resp.status_code == 200


@pytest.mark.django_db
def test_get_paciente_allows_the_patient_themself(api_client):
    paciente = PacienteFactory()
    api_client.force_authenticate(paciente.usuario)

    resp = api_client.get(f"/api/pacientes/{paciente.id}/")

    assert resp.status_code == 200


@pytest.mark.django_db
def test_cuidador_of_other_patient_cannot_read_this_patient(api_client):
    """Foco de la revisión: aislamiento entre pacientes. Un cuidador del
    paciente A tiene que recibir 403/404 al pedir el endpoint del
    paciente B -- nunca los datos del paciente B."""
    paciente_a = PacienteFactory()
    paciente_b = PacienteFactory()
    cuidador_de_a = _make_principal(paciente_a)
    api_client.force_authenticate(cuidador_de_a)

    resp = api_client.get(f"/api/pacientes/{paciente_b.id}/")

    assert resp.status_code in (403, 404)
    assert "nombre" not in (resp.data or {})


@pytest.mark.django_db
def test_revoked_secundario_cannot_read_patient_anymore(api_client):
    paciente = PacienteFactory()
    secundario = _make_secundario(paciente, activo=False)
    api_client.force_authenticate(secundario)

    resp = api_client.get(f"/api/pacientes/{paciente.id}/")

    assert resp.status_code in (403, 404)


# -- POST /api/pacientes/<id>/cuidadores/ -----------------------------------


@pytest.mark.django_db
def test_principal_can_invite_secondary_caregiver(api_client):
    paciente = PacienteFactory()
    principal = _make_principal(paciente)
    api_client.force_authenticate(principal)

    resp = api_client.post(
        f"/api/pacientes/{paciente.id}/cuidadores/",
        {"username": "nuevo_cuidador", "password": "s3cret-pass-123"},
        format="json",
    )

    assert resp.status_code == 201
    nuevo = User.objects.get(username="nuevo_cuidador")
    relacion = RelacionCuidado.objects.get(paciente=paciente, cuidador=nuevo)
    assert relacion.rol == RelacionCuidado.Rol.SECUNDARIO
    assert relacion.activo is True
    assert LogAuditoria.objects.filter(
        paciente=paciente,
        actor=principal,
        accion=LogAuditoria.Accion.INVITAR_CUIDADOR,
    ).exists()


@pytest.mark.django_db
def test_secondary_caregiver_cannot_invite_another_caregiver(api_client):
    paciente = PacienteFactory()
    secundario = _make_secundario(paciente)
    api_client.force_authenticate(secundario)

    resp = api_client.post(
        f"/api/pacientes/{paciente.id}/cuidadores/",
        {"username": "otro_cuidador", "password": "s3cret-pass-123"},
        format="json",
    )

    assert resp.status_code == 403
    assert not User.objects.filter(username="otro_cuidador").exists()


@pytest.mark.django_db
def test_unrelated_user_cannot_invite_caregiver(api_client):
    paciente = PacienteFactory()
    unrelated = UserFactory()
    api_client.force_authenticate(unrelated)

    resp = api_client.post(
        f"/api/pacientes/{paciente.id}/cuidadores/",
        {"username": "otro_cuidador_2", "password": "s3cret-pass-123"},
        format="json",
    )

    assert resp.status_code in (403, 404)


# -- PATCH /api/pacientes/<id>/autonomia/ -----------------------------------


@pytest.mark.django_db
def test_cambiar_autonomia_writes_audit_log(api_client):
    paciente = PacienteFactory(puede_autogestionarse=False)
    principal = _make_principal(paciente)
    api_client.force_authenticate(principal)

    resp = api_client.patch(
        f"/api/pacientes/{paciente.id}/autonomia/",
        {"puede_autogestionarse": True},
        format="json",
    )

    assert resp.status_code == 200
    paciente.refresh_from_db()
    assert paciente.puede_autogestionarse is True
    assert LogAuditoria.objects.filter(
        paciente=paciente,
        actor=principal,
        accion=LogAuditoria.Accion.CAMBIAR_AUTONOMIA,
    ).exists()


@pytest.mark.django_db
def test_secondary_caregiver_cannot_change_autonomia(api_client):
    paciente = PacienteFactory(puede_autogestionarse=False)
    secundario = _make_secundario(paciente)
    api_client.force_authenticate(secundario)

    resp = api_client.patch(
        f"/api/pacientes/{paciente.id}/autonomia/",
        {"puede_autogestionarse": True},
        format="json",
    )

    assert resp.status_code == 403
    paciente.refresh_from_db()
    assert paciente.puede_autogestionarse is False


# -- PATCH /api/pacientes/<id>/archivar/ ------------------------------------


@pytest.mark.django_db
def test_principal_can_archivar_paciente(api_client):
    paciente = PacienteFactory(activo=True)
    principal = _make_principal(paciente)
    api_client.force_authenticate(principal)

    resp = api_client.patch(f"/api/pacientes/{paciente.id}/archivar/", {}, format="json")

    assert resp.status_code == 200
    paciente.refresh_from_db()
    assert paciente.activo is False
    assert LogAuditoria.objects.filter(
        paciente=paciente,
        actor=principal,
        accion=LogAuditoria.Accion.ARCHIVAR_PACIENTE,
    ).exists()


@pytest.mark.django_db
def test_secondary_caregiver_cannot_archivar_paciente(api_client):
    paciente = PacienteFactory(activo=True)
    secundario = _make_secundario(paciente)
    api_client.force_authenticate(secundario)

    resp = api_client.patch(f"/api/pacientes/{paciente.id}/archivar/", {}, format="json")

    assert resp.status_code == 403
    paciente.refresh_from_db()
    assert paciente.activo is True


# -- PATCH /api/relaciones/<id>/revocar/ ------------------------------------


@pytest.mark.django_db
def test_principal_can_revoke_secundario_access(api_client):
    paciente = PacienteFactory()
    principal = _make_principal(paciente)
    secundario = _make_secundario(paciente)
    relacion = RelacionCuidado.objects.get(paciente=paciente, cuidador=secundario)
    api_client.force_authenticate(principal)

    resp = api_client.patch(f"/api/relaciones/{relacion.id}/revocar/", {}, format="json")

    assert resp.status_code == 200
    relacion.refresh_from_db()
    assert relacion.activo is False
    # Nunca se borra -- solo se desactiva.
    assert RelacionCuidado.objects.filter(pk=relacion.id).exists()
    assert LogAuditoria.objects.filter(
        paciente=paciente,
        actor=principal,
        accion=LogAuditoria.Accion.RETIRAR_CUIDADOR,
    ).exists()


@pytest.mark.django_db
def test_secondary_caregiver_cannot_revoke_access(api_client):
    paciente = PacienteFactory()
    principal = _make_principal(paciente)
    secundario = _make_secundario(paciente)
    relacion_principal = RelacionCuidado.objects.get(paciente=paciente, cuidador=principal)
    api_client.force_authenticate(secundario)

    resp = api_client.patch(
        f"/api/relaciones/{relacion_principal.id}/revocar/", {}, format="json"
    )

    assert resp.status_code == 403
    relacion_principal.refresh_from_db()
    assert relacion_principal.activo is True


@pytest.mark.django_db
def test_revoking_access_keeps_past_registrotoma_and_nota_intact(api_client):
    """Foco de la revisión: revocar el acceso de un cuidador nunca debe
    borrar ni dejar huérfano el historial que creó mientras estaba
    activo."""
    paciente = PacienteFactory()
    principal = _make_principal(paciente)
    secundario = _make_secundario(paciente)
    relacion = RelacionCuidado.objects.get(paciente=paciente, cuidador=secundario)

    horario = HorarioFactory(medicacion__paciente=paciente)
    registro = RegistroToma.objects.create(
        horario=horario,
        fecha=datetime.date(2026, 1, 15),
        tomada=True,
        registrado_por=secundario,
    )
    nota = NotaFactory(paciente=paciente, autor=secundario, texto="Tomo bien su medicacion")

    api_client.force_authenticate(principal)
    resp = api_client.patch(f"/api/relaciones/{relacion.id}/revocar/", {}, format="json")
    assert resp.status_code == 200

    # Las filas de historial creadas por el cuidador ya revocado
    # sobreviven intactas.
    registro.refresh_from_db()
    nota.refresh_from_db()
    assert registro.registrado_por_id == secundario.id
    assert nota.autor_id == secundario.id
    assert RegistroToma.objects.filter(pk=registro.pk).exists()
    assert nota.texto == "Tomo bien su medicacion"

    # El cuidador revocado ya no puede leer la ficha del paciente.
    api_client.force_authenticate(secundario)
    resp = api_client.get(f"/api/pacientes/{paciente.id}/")
    assert resp.status_code in (403, 404)


@pytest.mark.django_db
def test_revoking_last_active_principal_is_rejected(api_client):
    """Foco de la revisión (finding 7 de la revisión final): revocar al
    último principal activo que queda -- incluso si te revocas a ti
    mismo -- tiene que rechazarse, o el paciente se queda sin nadie que
    pueda gestionar su ficha."""
    paciente = PacienteFactory()
    principal = _make_principal(paciente)
    relacion = RelacionCuidado.objects.get(paciente=paciente, cuidador=principal)
    api_client.force_authenticate(principal)

    resp = api_client.patch(f"/api/relaciones/{relacion.id}/revocar/", {}, format="json")

    assert resp.status_code in (400, 409)
    relacion.refresh_from_db()
    assert relacion.activo is True


@pytest.mark.django_db
def test_revoking_secundario_with_another_active_principal_succeeds(api_client):
    """Comprobación de cordura junto a la protección del autobloqueo:
    revocar a un SECUNDARIO tiene que seguir funcionando con normalidad
    mientras quede un principal activo."""
    paciente = PacienteFactory()
    principal = _make_principal(paciente)
    secundario = _make_secundario(paciente)
    relacion = RelacionCuidado.objects.get(paciente=paciente, cuidador=secundario)
    api_client.force_authenticate(principal)

    resp = api_client.patch(f"/api/relaciones/{relacion.id}/revocar/", {}, format="json")

    assert resp.status_code == 200
    relacion.refresh_from_db()
    assert relacion.activo is False


@pytest.mark.django_db
def test_revoking_nonexistent_relacion_returns_404(api_client):
    paciente = PacienteFactory()
    principal = _make_principal(paciente)
    api_client.force_authenticate(principal)

    resp = api_client.patch("/api/relaciones/999999/revocar/", {}, format="json")

    assert resp.status_code == 404
