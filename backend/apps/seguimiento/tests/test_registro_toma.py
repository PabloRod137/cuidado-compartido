import pytest
from django.db import IntegrityError
from django.db.models import ProtectedError
from django.utils import timezone

from apps.pacientes.tests.factories import UserFactory
from apps.seguimiento.models import RegistroToma
from apps.seguimiento.tests.factories import HorarioFactory


@pytest.mark.django_db
def test_tomada_defaults_true():
    registro = RegistroToma.objects.create(
        horario=HorarioFactory(),
        fecha=timezone.localdate(),
        registrado_por=UserFactory(),
    )
    assert registro.tomada is True


@pytest.mark.django_db
def test_fecha_hora_registro_is_set_automatically():
    registro = RegistroToma.objects.create(
        horario=HorarioFactory(),
        fecha=timezone.localdate(),
        registrado_por=UserFactory(),
    )
    assert registro.fecha_hora_registro is not None


@pytest.mark.django_db
def test_unique_together_horario_fecha():
    horario = HorarioFactory()
    fecha = timezone.localdate()
    RegistroToma.objects.create(
        horario=horario, fecha=fecha, registrado_por=UserFactory()
    )
    with pytest.raises(IntegrityError):
        RegistroToma.objects.create(
            horario=horario, fecha=fecha, registrado_por=UserFactory()
        )


@pytest.mark.django_db
def test_deleting_horario_with_registro_is_protected():
    registro = RegistroToma.objects.create(
        horario=HorarioFactory(),
        fecha=timezone.localdate(),
        registrado_por=UserFactory(),
    )
    with pytest.raises(ProtectedError):
        registro.horario.delete()


@pytest.mark.django_db
def test_deleting_registrado_por_user_is_protected():
    usuario = UserFactory()
    RegistroToma.objects.create(
        horario=HorarioFactory(), fecha=timezone.localdate(), registrado_por=usuario
    )
    with pytest.raises(ProtectedError):
        usuario.delete()
