"""API views for apps.panel: the panel-del-dia aggregate endpoint.

This is the one explicit "React view" the project requires -- a single
read-only GET assembling data that already exists in `apps.seguimiento`
(services + models). apps.panel adds no models and no new permission
logic: the object-level check is `EsCuidadorDelPaciente`, reused as-is
from `apps.pacientes.api_permissions` (same GET-access rule used by
`MedicacionListCreateView.get`, `NotaListCreateView.get` and
`CitaListCreateView.get`), via `check_object_permissions`, matching the
pattern in `apps.seguimiento.views_api`.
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

    Returns, for `paciente`:
    - `tomas_pendientes`: today's pending doses (`services.tomas_pendientes_hoy`).
    - `adherencia_7_dias`: adherence over the last 7 days
      (`services.adherencia_ultimos_7_dias`).
    - `proxima_cita`: the earliest `Cita` with `fecha_hora` within the
      next 7 days (now, inclusive, through +7 days), or `null` if there
      is none.
    - `notas_recientes`: the last 5 non-`eliminada` `Nota`s, most recent
      first.

    Open to any active cuidador of the patient, or the patient
    themself -- the same access as viewing medicacion/notas/citas.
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
