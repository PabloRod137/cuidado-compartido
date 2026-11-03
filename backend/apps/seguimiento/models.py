from django.conf import settings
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


class RegistroToma(models.Model):
    """Record that a scheduled dose was (or was not) taken on a given day.

    Rows are created on demand, one per `(horario, fecha)`, only through
    `services.registrar_toma`. There is no cron/Celery in this project:
    "today's pending doses" are never pre-created — they are computed by
    comparing active `Horario`s against which already have a row here
    for today (see `services.tomas_pendientes_hoy`).
    """

    horario = models.ForeignKey(
        Horario,
        on_delete=models.PROTECT,
        related_name="registros_toma",
    )
    fecha = models.DateField()
    tomada = models.BooleanField(default=True)
    fecha_hora_registro = models.DateTimeField(auto_now_add=True)
    registrado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="registros_toma",
    )

    class Meta:
        unique_together = ("horario", "fecha")

    def __str__(self):
        return f"{self.horario} - {self.fecha}"


class Nota(models.Model):
    """A free-text note about a patient, written by an author.

    Intentionally immutable: there is no ``editado_en`` field and no update
    path. ``texto`` is set once at creation. The only mutable field is
    ``eliminada``, a soft-delete flag, which is meant to be changed through a
    dedicated action rather than a general update.
    """

    paciente = models.ForeignKey(
        Paciente,
        on_delete=models.PROTECT,
        related_name="notas",
    )
    autor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="notas",
    )
    texto = models.TextField()
    creado_en = models.DateTimeField(auto_now_add=True)
    eliminada = models.BooleanField(default=False)

    def __str__(self):
        return f"Nota de {self.paciente} ({self.creado_en:%Y-%m-%d})"


class Cita(models.Model):
    """A scheduled appointment for a patient.

    ``acompana`` is free text naming who will take the patient (it is not a
    FK to a user).
    """

    paciente = models.ForeignKey(
        Paciente,
        on_delete=models.PROTECT,
        related_name="citas",
    )
    motivo = models.CharField(max_length=200)
    fecha_hora = models.DateTimeField()
    lugar = models.CharField(max_length=200, blank=True)
    acompana = models.CharField(max_length=150, blank=True)

    class Meta:
        ordering = ["fecha_hora"]

    def __str__(self):
        return f"{self.motivo} ({self.fecha_hora:%Y-%m-%d %H:%M})"
