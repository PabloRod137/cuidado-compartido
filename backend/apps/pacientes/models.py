from django.conf import settings
from django.db import models


class Paciente(models.Model):
    """A patient being cared for, linked to their own login account."""

    usuario = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="paciente",
    )
    nombre = models.CharField(max_length=150)
    fecha_nacimiento = models.DateField()
    condiciones_cronicas = models.TextField(blank=True)
    puede_autogestionarse = models.BooleanField(default=False)
    activo = models.BooleanField(default=True)

    def __str__(self):
        return self.nombre


class RelacionCuidado(models.Model):
    """Grants a caregiver (User) access to a patient's record."""

    class Rol(models.TextChoices):
        PRINCIPAL = "principal", "Principal"
        SECUNDARIO = "secundario", "Secundario"

    cuidador = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="relaciones_cuidado",
    )
    paciente = models.ForeignKey(
        Paciente,
        on_delete=models.PROTECT,
        related_name="relaciones_cuidado",
    )
    rol = models.CharField(max_length=20, choices=Rol.choices)
    activo = models.BooleanField(default=True)
    creado_en = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.cuidador} -> {self.paciente} ({self.rol})"


class LogAuditoria(models.Model):
    """Append-only record of a sensitive action taken on a patient's record.

    Rows are created only through `permissions.registrar_auditoria`.
    """

    class Accion(models.TextChoices):
        INVITAR_CUIDADOR = "invitar_cuidador", "Invitar cuidador"
        RETIRAR_CUIDADOR = "retirar_cuidador", "Retirar cuidador"
        CAMBIAR_AUTONOMIA = "cambiar_autonomia", "Cambiar autonomía"
        ARCHIVAR_PACIENTE = "archivar_paciente", "Archivar paciente"

    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="logs_auditoria",
    )
    paciente = models.ForeignKey(
        Paciente,
        on_delete=models.PROTECT,
        related_name="logs_auditoria",
    )
    accion = models.CharField(max_length=20, choices=Accion.choices)
    detalle = models.TextField(blank=True)
    creado_en = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.accion} by {self.actor} on {self.paciente}"
