from django.conf import settings
from django.db import models

# Convención de todo el proyecto: las relaciones que guardan "quién hizo
# qué" (cuidador, paciente, autor de una nota, etc.) siempre usan
# on_delete=PROTECT, nunca CASCADE. Con CASCADE, dar de baja una cuenta
# borraría en cadena su historial de tomas, notas y auditoría — justo lo
# que no queremos en una app pensada para llevar un registro fiable. Por
# eso las cuentas se desactivan (is_active=False) pero nunca se eliminan.


class Paciente(models.Model):
    """La persona que recibe los cuidados, con su propia cuenta de acceso.

    `usuario` SIEMPRE es una cuenta distinta de la del cuidador que da de
    alta al paciente (ver `PacienteCreateView`/`PacienteCreateSerializer`,
    que crean un `User` nuevo a propósito). Si alguna vez se reutilizara la
    cuenta del propio cuidador como `usuario` del paciente, ese cuidador
    pasaría a ser "cuidador de sí mismo" y `es_cuidador()` le daría acceso
    completo sin pasar por `puede_autogestionarse` — es decir, se saltaría
    el control de autonomía sin que nadie lo note. Por eso el formulario y
    el endpoint de alta exigen credenciales nuevas para el paciente.
    """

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
    """Da acceso a un cuidador (`User`) sobre la ficha de un paciente.

    A propósito NO hay restricción de que solo pueda haber un cuidador
    `PRINCIPAL` por paciente: en la vida real suele haber varios hermanos
    o familiares compartiendo esa responsabilidad a partes iguales, así
    que el modelo lo permite sin problema.
    """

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
    """Registro de auditoría de las acciones sensibles sobre un paciente.

    Solo se escribe desde `permissions.registrar_auditoria` — nunca se crea
    una fila "a mano" desde una vista. Es de solo lectura por diseño: no
    hay ningún endpoint que permita editar o borrar un registro ya creado,
    porque el valor de una auditoría está precisamente en que nadie pueda
    manipularla después de los hechos.
    """

    class Accion(models.TextChoices):
        INVITAR_CUIDADOR = "invitar_cuidador", "Invitar cuidador"
        RETIRAR_CUIDADOR = "retirar_cuidador", "Retirar cuidador"
        CAMBIAR_AUTONOMIA = "cambiar_autonomia", "Cambiar autonomía"
        ARCHIVAR_PACIENTE = "archivar_paciente", "Archivar paciente"
        ASCENDER_CUIDADOR = "ascender_cuidador", "Ascender cuidador"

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
