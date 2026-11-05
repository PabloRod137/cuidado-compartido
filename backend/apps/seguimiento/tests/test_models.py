import pytest
from django.db import IntegrityError
from django.db.models import ProtectedError

from apps.seguimiento.models import Horario
from apps.seguimiento.tests.factories import HorarioFactory, MedicacionFactory


@pytest.mark.django_db
def test_medicacion_without_fecha_fin_is_indefinida():
    m = MedicacionFactory(fecha_fin=None)
    assert m.fecha_fin is None


@pytest.mark.django_db
def test_horario_requires_medicacion():
    with pytest.raises(IntegrityError):
        Horario.objects.create(hora="08:00")  # sin medicacion


@pytest.mark.django_db
def test_deleting_medicacion_with_horarios_is_protected():
    horario = HorarioFactory()
    with pytest.raises(ProtectedError):
        horario.medicacion.delete()
    assert Horario.objects.filter(pk=horario.pk).exists()
