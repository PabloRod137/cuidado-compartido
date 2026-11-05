"""Factories de test para apps.seguimiento.

Reutiliza ``PacienteFactory`` de apps.pacientes para la FK del paciente,
en vez de duplicarla aquí.
"""
import datetime

import factory
from django.utils import timezone

from apps.pacientes.tests.factories import PacienteFactory, UserFactory
from apps.seguimiento.models import Cita, Horario, Medicacion, Nota


class MedicacionFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Medicacion

    paciente = factory.SubFactory(PacienteFactory)
    farmaco = factory.Sequence(lambda n: f"Farmaco {n}")
    dosis = "1 comprimido"
    fecha_inicio = datetime.date(2026, 1, 1)
    # Indefinida por defecto -- coincide con lo que significa en el
    # modelo no tener fecha de fin. Si aquí pusiéramos una fecha futura
    # fija, la suite de tests empezaría a fallar en cuanto el calendario
    # la superase (ver la tanda de fixes de la revisión final, finding 5).
    fecha_fin = None
    activa = True


class HorarioFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Horario

    medicacion = factory.SubFactory(MedicacionFactory)
    hora = datetime.time(8, 0)


class NotaFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Nota

    paciente = factory.SubFactory(PacienteFactory)
    autor = factory.SubFactory(UserFactory)
    texto = factory.Sequence(lambda n: f"Nota {n}")
    eliminada = False


class CitaFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Cita

    paciente = factory.SubFactory(PacienteFactory)
    motivo = factory.Sequence(lambda n: f"Cita {n}")
    fecha_hora = factory.LazyFunction(timezone.now)
    lugar = "Centro de salud"
    acompana = ""
