"""Vistas de la API para apps.panel: el endpoint agregado del panel del
dia.

Esta es la única "vista React" explícita que pide el proyecto -- un
único GET de solo lectura que junta datos que ya existen en
`apps.seguimiento` (servicios + modelos). apps.panel no añade modelos
propios ni lógica de permisos nueva: el chequeo a nivel de objeto es
`EsCuidadorDelPaciente`, reutilizado tal cual desde
`apps.pacientes.api_permissions` (la misma regla de acceso GET que
usan `MedicacionListCreateView.get`, `NotaListCreateView.get` y
`CitaListCreateView.get`), a través de `check_object_permissions`,
siguiendo el mismo patrón que `apps.seguimiento.views_api`.
"""
from datetime import timedelta

from django.utils import timezone
from rest_framework.generics import get_object_or_404
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.pacientes.api_permissions import EsCuidadorDelPaciente
from apps.pacientes.models import Paciente
from apps.panel.serializers import PanelDiaSerializer
from apps.seguimiento import services
from apps.seguimiento.models import Cita, Nota


class PanelDiaView(APIView):
    """GET /api/pacientes/<id>/panel/

    Devuelve, para `paciente`:
    - `tomas_pendientes`: las tomas pendientes de hoy
      (`services.tomas_pendientes_hoy`).
    - `adherencia_7_dias`: la adherencia de los últimos 7 días
      (`services.adherencia_ultimos_7_dias`).
    - `proxima_cita`: la `Cita` más próxima cuya `fecha_hora` caiga
      dentro de los próximos 7 días (desde ahora, inclusive, hasta +7
      días), o `null` si no hay ninguna.
    - `notas_recientes`: las últimas 5 `Nota`s no marcadas como
      `eliminada`, de más reciente a más antigua.

    Abierto a cualquier cuidador activo del paciente, o al propio
    paciente -- el mismo acceso que para ver medicacion/notas/citas.
    """

    permission_classes = [IsAuthenticated, EsCuidadorDelPaciente]

    def get(self, request, pk):
        paciente = get_object_or_404(Paciente, pk=pk)
        self.check_object_permissions(request, paciente)

        ahora = timezone.now()
        proxima_cita = (
            Cita.objects.filter(
                paciente=paciente,
                fecha_hora__gte=ahora,
                fecha_hora__lte=ahora + timedelta(days=7),
            )
            .order_by("fecha_hora")
            .first()
        )

        notas_recientes = Nota.objects.filter(
            paciente=paciente, eliminada=False
        ).order_by("-creado_en")[:5]

        data = {
            "tomas_pendientes": services.tomas_pendientes_hoy(paciente),
            "adherencia_7_dias": services.adherencia_ultimos_7_dias(paciente),
            "proxima_cita": proxima_cita,
            "notas_recientes": notas_recientes,
        }
        return Response(PanelDiaSerializer(data).data)
