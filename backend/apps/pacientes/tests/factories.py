"""Test factories for apps.pacientes.

Kept alongside the app's own tests (rather than a top-level conftest.py)
so later tasks in other apps can import ``PacienteFactory`` the same way
they import the ``Paciente`` model itself: ``from apps.pacientes.tests.factories
import PacienteFactory``.
"""
import factory
from django.contrib.auth import get_user_model

from apps.pacientes.models import Paciente


class PacienteFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Paciente

    usuario = factory.SubFactory(
        "apps.pacientes.tests.factories.UserFactory"
    )
    nombre = factory.Sequence(lambda n: f"Paciente {n}")
    fecha_nacimiento = "1950-01-01"
    condiciones_cronicas = ""
    puede_autogestionarse = False
    activo = True


class UserFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = get_user_model()
        django_get_or_create = ("username",)

    username = factory.Sequence(lambda n: f"user{n}")
