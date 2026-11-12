"""Serializers de DRF para apps.panel.

apps.panel no tiene modelos propios: lo único que hace es darle forma
a datos que la vista ya calcula u obtiene de los servicios y modelos
de `apps.seguimiento` (`Medicacion`/`Horario` a través de
`services.tomas_pendientes_hoy`, `Cita`, `Nota`). Por eso aquí no hay
ningún `ModelSerializer`.
"""
from rest_framework import serializers

from apps.seguimiento.serializers import CitaSerializer, NotaSerializer


class TomaPendienteSerializer(serializers.Serializer):
    """La forma de una entrada de `services.tomas_pendientes_hoy` -- es
    un diccionario normal, no una instancia de modelo, así que esto es
    un `Serializer` plano (no un `ModelSerializer`)."""

    horario_id = serializers.IntegerField()
    farmaco = serializers.CharField()
    hora = serializers.TimeField()


class PanelDiaSerializer(serializers.Serializer):
    """Forma agregada de solo lectura para `GET /api/pacientes/<id>/panel/`.

    `proximas_citas` y `notas_recientes` reutilizan `CitaSerializer` /
    `NotaSerializer` de `apps.seguimiento` en vez de redefinir sus
    campos aquí otra vez.
    """

    tomas_pendientes = TomaPendienteSerializer(many=True)
    adherencia_7_dias = serializers.FloatField()
    adherencia_tendencia = serializers.CharField()
    proximas_citas = CitaSerializer(many=True)
    notas_recientes = NotaSerializer(many=True)
