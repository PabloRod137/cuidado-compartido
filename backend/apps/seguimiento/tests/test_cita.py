from datetime import timedelta

import pytest
from django.utils import timezone

from apps.pacientes.tests.factories import PacienteFactory
from apps.seguimiento.models import Cita
from apps.seguimiento.tests.factories import CitaFactory


@pytest.mark.django_db
def test_cita_orders_by_fecha_hora_ascending():
    paciente = PacienteFactory()
    lejana = CitaFactory(paciente=paciente, fecha_hora=timezone.now() + timedelta(days=30))
    cercana = CitaFactory(paciente=paciente, fecha_hora=timezone.now() + timedelta(days=1))
    assert list(Cita.objects.filter(paciente=paciente)) == [cercana, lejana]
