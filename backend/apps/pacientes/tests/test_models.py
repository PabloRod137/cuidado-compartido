import pytest
from django.db.models import ProtectedError

from apps.pacientes.models import LogAuditoria, RelacionCuidado
from apps.pacientes.tests.factories import PacienteFactory


def test_ascender_cuidador_es_una_accion_valida():
    assert LogAuditoria.Accion.ASCENDER_CUIDADOR == "ascender_cuidador"


@pytest.mark.django_db
def test_relacion_cuidado_allows_two_principals_for_same_patient(django_user_model):
    paciente = PacienteFactory()
    u1, u2 = django_user_model.objects.create_user("a"), django_user_model.objects.create_user("b")
    RelacionCuidado.objects.create(cuidador=u1, paciente=paciente, rol=RelacionCuidado.Rol.PRINCIPAL)
    RelacionCuidado.objects.create(cuidador=u2, paciente=paciente, rol=RelacionCuidado.Rol.PRINCIPAL)
    assert RelacionCuidado.objects.filter(paciente=paciente, rol="principal").count() == 2


@pytest.mark.django_db
def test_deleting_user_with_history_is_protected(django_user_model):
    # on_delete=PROTECT tiene que lanzar un error, no borrar en cascada
    # el historial del cuidador
    paciente = PacienteFactory()
    cuidador = django_user_model.objects.create_user("cuidador_con_historial")
    RelacionCuidado.objects.create(
        cuidador=cuidador, paciente=paciente, rol=RelacionCuidado.Rol.SECUNDARIO
    )

    with pytest.raises(ProtectedError):
        cuidador.delete()

    assert RelacionCuidado.objects.filter(cuidador=cuidador).exists()
