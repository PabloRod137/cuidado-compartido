from django.conf import settings
from django.db import models

from apps.pacientes.models import Paciente


class Medicacion(models.Model):
    """Un fármaco pautado a un paciente. ``fecha_fin`` puede quedar en
    blanco a propósito: una medicación crónica (de por vida) no tiene
    fecha de fin, así que null aquí significa "indefinida", no "se me
    olvidó rellenarlo"."""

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
    """Una hora concreta del día a la que toca una medicación. Una misma
    ``Medicacion`` puede tener varios ``Horario`` (por ejemplo, "3 veces
    al día" son 3 filas aquí, no un único campo de texto libre)."""

    medicacion = models.ForeignKey(
        Medicacion,
        on_delete=models.PROTECT,
        related_name="horarios",
    )
    hora = models.TimeField()

    def __str__(self):
        return f"{self.medicacion} a las {self.hora}"


class RegistroToma(models.Model):
    """Deja constancia de que una toma programada se hizo (o no) un día
    concreto.

    Ojo con una cosa importante: estas filas NO se crean solas ni por
    adelantado. No hay ningún Celery ni cron corriendo en segundo plano
    que vaya generando "la toma de mañana a las 8". En vez de eso, cada
    fila se crea solo cuando alguien la registra de verdad, a través de
    `services.registrar_toma`. Para saber "qué le toca hoy" simplemente
    se comparan los `Horario` activos del paciente contra qué filas de
    `RegistroToma` ya existen para la fecha de hoy (eso lo hace
    `services.tomas_pendientes_hoy`). Es una decisión deliberada: así
    nos ahorramos depender de un worker en segundo plano que podría
    fallar justo el día de la demo.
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
    """Una anotación de texto libre sobre un paciente, firmada por quien
    la escribe.

    Es inmutable a propósito: no hay campo ``editado_en`` ni ningún
    sitio del código donde se pueda modificar ``texto`` una vez creada.
    Piénsalo como un diario clínico compartido entre la familia: si
    cualquiera pudiera editar o borrar lo que escribió otro, perderías
    justo la información que más importa en una urgencia ("ayer la vi
    rara"). El único campo que sí cambia es ``eliminada``, una baja
    lógica pensada para usarse solo a través de una acción específica
    (ver el endpoint de eliminar), nunca como una edición normal.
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
    """Una cita médica programada para un paciente.

    ``acompana`` es texto libre (quién va a acompañar al paciente), no
    una referencia a un usuario del sistema: a veces quien acompaña ni
    siquiera es un cuidador dado de alta aquí (un vecino, un familiar
    externo...), así que forzarlo a ser un FK habría sido más rígido de
    lo necesario para lo que aporta.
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
