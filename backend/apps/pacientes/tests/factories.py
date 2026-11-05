"""Factories de test para apps.pacientes.

Se guardan junto a los propios tests de la app (en vez de en un
conftest.py de nivel superior) para que tareas posteriores en otras apps
puedan importar ``PacienteFactory`` igual que importan el propio modelo
``Paciente``: ``from apps.pacientes.tests.factories import
PacienteFactory``.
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
