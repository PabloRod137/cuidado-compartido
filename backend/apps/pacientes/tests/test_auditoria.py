import pytest

from apps.pacientes.models import LogAuditoria
from apps.pacientes.permissions import registrar_auditoria
from apps.pacientes.tests.factories import PacienteFactory


@pytest.mark.django_db
def test_registrar_auditoria_persists_actor_accion_and_detalle(django_user_model):
    paciente = PacienteFactory()
    cuidador = django_user_model.objects.create_user("cuidador_auditoria")

    log = registrar_auditoria(
        actor=cuidador,
        paciente=paciente,
        accion=LogAuditoria.Accion.CAMBIAR_AUTONOMIA,
        detalle="True -> False",
    )

    assert log.pk is not None
    assert log.actor == cuidador
    assert log.accion == "cambiar_autonomia"
    assert log.detalle == "True -> False"
