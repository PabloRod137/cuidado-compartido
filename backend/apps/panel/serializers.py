"""DRF serializers for apps.panel.

apps.panel has no models of its own: it only shapes data already
computed or fetched by the view from `apps.seguimiento`'s services and
models (`Medicacion`/`Horario` via `services.tomas_pendientes_hoy`,
`Cita`, `Nota`). Nothing here is a `ModelSerializer`.
"""
from rest_framework import serializers

from apps.seguimiento.serializers import CitaSerializer, NotaSerializer


class TomaPendienteSerializer(serializers.Serializer):
    """Shape of one entry from `services.tomas_pendientes_hoy` -- a plain
    dict, not a model instance, so this is a plain `Serializer`."""

    horario_id = serializers.IntegerField()
    farmaco = serializers.CharField()
    hora = serializers.TimeField()


class PanelDiaSerializer(serializers.Serializer):
    """Read-only aggregate shape for `GET /api/pacientes/<id>/panel/`.

    `proxima_cita` and `notas_recientes` reuse `CitaSerializer` /
    `NotaSerializer` from `apps.seguimiento` rather than redefining their
    fields here.
    """

    tomas_pendientes = TomaPendienteSerializer(many=True)
    adherencia_7_dias = serializers.FloatField()
    proxima_cita = CitaSerializer(allow_null=True)
    notas_recientes = NotaSerializer(many=True)
