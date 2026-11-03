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
