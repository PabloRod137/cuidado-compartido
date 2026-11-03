import pytest

from apps.pacientes.models import RelacionCuidado
from apps.pacientes.permissions import puede_registrar
from apps.pacientes.tests.factories import PacienteFactory


@pytest.mark.django_db
def test_puede_registrar_true_for_active_secundario(django_user_model):
    paciente = PacienteFactory()
    cuidador = django_user_model.objects.create_user("secundario_activo")
    RelacionCuidado.objects.create(
        cuidador=cuidador,
        paciente=paciente,
        rol=RelacionCuidado.Rol.SECUNDARIO,
        activo=True,
    )

    assert puede_registrar(cuidador, paciente) is True


@pytest.mark.django_db
def test_puede_registrar_false_for_revoked_relacion(django_user_model):
    paciente = PacienteFactory()
    cuidador = django_user_model.objects.create_user("secundario_revocado")
    RelacionCuidado.objects.create(
        cuidador=cuidador,
        paciente=paciente,
        rol=RelacionCuidado.Rol.SECUNDARIO,
        activo=False,
    )

    assert puede_registrar(cuidador, paciente) is False


@pytest.mark.django_db
def test_puede_registrar_false_for_patient_without_autonomia():
    paciente = PacienteFactory(puede_autogestionarse=False)

    assert puede_registrar(paciente.usuario, paciente) is False


@pytest.mark.django_db
def test_puede_registrar_true_for_patient_with_autonomia_for_themselves_only(django_user_model):
    paciente = PacienteFactory(puede_autogestionarse=True)
    otro_usuario = django_user_model.objects.create_user("vecino_sin_relacion")

    assert puede_registrar(paciente.usuario, paciente) is True
    assert puede_registrar(otro_usuario, paciente) is False
