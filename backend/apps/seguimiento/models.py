from django.db import models

from apps.pacientes.models import Paciente


class Medicacion(models.Model):
    """A medication prescribed to a patient, optionally open-ended."""

    paciente = models.ForeignKey(
        Paciente,
        on_delete=models.PROTECT,
        related_name="medicaciones",
    )
    farmaco = models.CharField(max_length=150)
    dosis = models.CharField(max_length=100)
    fecha_inicio = models.DateField()
    fecha_fin = models.DateField(null=True, blank=True)
    activa = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.farmaco} {self.dosis}"


class Horario(models.Model):
    """A scheduled time of day at which a medication is due."""

    medicacion = models.ForeignKey(
        Medicacion,
        on_delete=models.PROTECT,
        related_name="horarios",
    )
    hora = models.TimeField()

    def __str__(self):
        return f"{self.medicacion} a las {self.hora}"
