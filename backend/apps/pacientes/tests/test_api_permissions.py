import pytest

from apps.pacientes.api_permissions import (
    EsCuidadorActivo,
    EsCuidadorDelPaciente,
    EsCuidadorPrincipal,
    PuedeRegistrar,
)
from apps.pacientes.models import RelacionCuidado
from apps.pacientes.tests.factories import PacienteFactory


# -- EsCuidadorDelPaciente -------------------------------------------------


@pytest.mark.django_db
def test_es_cuidador_del_paciente_denies_unrelated_user(api_rf, django_user_model):
    paciente = PacienteFactory()
    unrelated_user = django_user_model.objects.create_user("vecino_sin_relacion")
    request = api_rf.get("/")
    request.user = unrelated_user

    assert (
        EsCuidadorDelPaciente().has_object_permission(request, None, paciente)
        is False
    )


@pytest.mark.django_db
def test_es_cuidador_del_paciente_allows_active_cuidador(api_rf, django_user_model):
    paciente = PacienteFactory()
    cuidador = django_user_model.objects.create_user("cuidador_activo")
    RelacionCuidado.objects.create(
        cuidador=cuidador,
        paciente=paciente,
        rol=RelacionCuidado.Rol.SECUNDARIO,
        activo=True,
    )
    request = api_rf.get("/")
    request.user = cuidador

    assert (
        EsCuidadorDelPaciente().has_object_permission(request, None, paciente) is True
    )


@pytest.mark.django_db
def test_es_cuidador_del_paciente_denies_revoked_relacion(api_rf, django_user_model):
    paciente = PacienteFactory()
    cuidador = django_user_model.objects.create_user("cuidador_revocado")
    RelacionCuidado.objects.create(
        cuidador=cuidador,
        paciente=paciente,
        rol=RelacionCuidado.Rol.SECUNDARIO,
        activo=False,
    )
    request = api_rf.get("/")
    request.user = cuidador

    assert (
        EsCuidadorDelPaciente().has_object_permission(request, None, paciente)
        is False
    )


@pytest.mark.django_db
def test_es_cuidador_del_paciente_allows_the_patient_themself(api_rf):
    paciente = PacienteFactory()
    request = api_rf.get("/")
    request.user = paciente.usuario

    assert (
        EsCuidadorDelPaciente().has_object_permission(request, None, paciente) is True
    )


# -- EsCuidadorPrincipal ----------------------------------------------------


@pytest.mark.django_db
def test_es_cuidador_principal_allows_principal(api_rf, django_user_model):
    paciente = PacienteFactory()
    principal = django_user_model.objects.create_user("principal_activo")
    RelacionCuidado.objects.create(
        cuidador=principal,
        paciente=paciente,
        rol=RelacionCuidado.Rol.PRINCIPAL,
        activo=True,
    )
    request = api_rf.get("/")
    request.user = principal

    assert EsCuidadorPrincipal().has_object_permission(request, None, paciente) is True


@pytest.mark.django_db
def test_es_cuidador_principal_denies_secundario(api_rf, django_user_model):
    paciente = PacienteFactory()
    secundario = django_user_model.objects.create_user("secundario_activo")
    RelacionCuidado.objects.create(
        cuidador=secundario,
        paciente=paciente,
        rol=RelacionCuidado.Rol.SECUNDARIO,
        activo=True,
    )
    request = api_rf.get("/")
    request.user = secundario

    assert (
        EsCuidadorPrincipal().has_object_permission(request, None, paciente) is False
    )


@pytest.mark.django_db
def test_es_cuidador_principal_denies_unrelated_user(api_rf, django_user_model):
    paciente = PacienteFactory()
    unrelated_user = django_user_model.objects.create_user("vecino_sin_relacion_2")
    request = api_rf.get("/")
    request.user = unrelated_user

    assert (
        EsCuidadorPrincipal().has_object_permission(request, None, paciente) is False
    )


# -- PuedeRegistrar ----------------------------------------------------------


@pytest.mark.django_db
def test_puede_registrar_allows_active_cuidador(api_rf, django_user_model):
    paciente = PacienteFactory()
    cuidador = django_user_model.objects.create_user("cuidador_registra")
    RelacionCuidado.objects.create(
        cuidador=cuidador,
        paciente=paciente,
        rol=RelacionCuidado.Rol.SECUNDARIO,
        activo=True,
    )
    request = api_rf.get("/")
    request.user = cuidador

    assert PuedeRegistrar().has_object_permission(request, None, paciente) is True


@pytest.mark.django_db
def test_puede_registrar_denies_non_autonomous_patient(api_rf):
    paciente = PacienteFactory(puede_autogestionarse=False)
    request = api_rf.get("/")
    request.user = paciente.usuario

    assert PuedeRegistrar().has_object_permission(request, None, paciente) is False


@pytest.mark.django_db
def test_puede_registrar_allows_autonomous_patient_for_self(api_rf):
    paciente = PacienteFactory(puede_autogestionarse=True)
    request = api_rf.get("/")
    request.user = paciente.usuario

    assert PuedeRegistrar().has_object_permission(request, None, paciente) is True


@pytest.mark.django_db
def test_puede_registrar_denies_unrelated_user(api_rf, django_user_model):
    paciente = PacienteFactory(puede_autogestionarse=True)
    unrelated_user = django_user_model.objects.create_user("vecino_sin_relacion_3")
    request = api_rf.get("/")
    request.user = unrelated_user

    assert PuedeRegistrar().has_object_permission(request, None, paciente) is False


# -- EsCuidadorActivo ---------------------------------------------------------


@pytest.mark.django_db
def test_es_cuidador_activo_allows_principal(api_rf, django_user_model):
    paciente = PacienteFactory()
    principal = django_user_model.objects.create_user("principal_activo_2")
    RelacionCuidado.objects.create(
        cuidador=principal,
        paciente=paciente,
        rol=RelacionCuidado.Rol.PRINCIPAL,
        activo=True,
    )
    request = api_rf.get("/")
    request.user = principal

    assert EsCuidadorActivo().has_object_permission(request, None, paciente) is True


@pytest.mark.django_db
def test_es_cuidador_activo_allows_secundario(api_rf, django_user_model):
    paciente = PacienteFactory()
    secundario = django_user_model.objects.create_user("secundario_activo_2")
    RelacionCuidado.objects.create(
        cuidador=secundario,
        paciente=paciente,
        rol=RelacionCuidado.Rol.SECUNDARIO,
        activo=True,
    )
    request = api_rf.get("/")
    request.user = secundario

    assert EsCuidadorActivo().has_object_permission(request, None, paciente) is True


@pytest.mark.django_db
def test_es_cuidador_activo_denies_revoked_relacion(api_rf, django_user_model):
    paciente = PacienteFactory()
    revocado = django_user_model.objects.create_user("secundario_revocado_2")
    RelacionCuidado.objects.create(
        cuidador=revocado,
        paciente=paciente,
        rol=RelacionCuidado.Rol.SECUNDARIO,
        activo=False,
    )
    request = api_rf.get("/")
    request.user = revocado

    assert EsCuidadorActivo().has_object_permission(request, None, paciente) is False


@pytest.mark.django_db
def test_es_cuidador_activo_denies_the_patient_themself(api_rf):
    paciente = PacienteFactory(puede_autogestionarse=True)
    request = api_rf.get("/")
    request.user = paciente.usuario

    assert EsCuidadorActivo().has_object_permission(request, None, paciente) is False


@pytest.mark.django_db
def test_es_cuidador_activo_denies_unrelated_user(api_rf, django_user_model):
    paciente = PacienteFactory()
    unrelated_user = django_user_model.objects.create_user("vecino_sin_relacion_4")
    request = api_rf.get("/")
    request.user = unrelated_user

    assert EsCuidadorActivo().has_object_permission(request, None, paciente) is False
