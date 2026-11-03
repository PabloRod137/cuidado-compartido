"""API views for the seguimiento app (Medicacion/Horario parts).

Object-level permission checks always go through the existing
`EsCuidadorDelPaciente` / `EsCuidadorPrincipal` classes from
`apps.pacientes.api_permissions` (never a new inline check), via
`check_object_permissions`, matching apps.pacientes' views_api.py.

Per spec §5's permission matrix ("CRUD medicación/horarios"): create,
update and delete are principal-only; GET (list/detail) is open to any
active cuidador (principal or secundario) or the patient themself.
"""
from django.core.exceptions import ValidationError
from django.db.models import ProtectedError
from rest_framework import status
from rest_framework.generics import get_object_or_404
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.pacientes.api_permissions import (
    EsCuidadorDelPaciente,
    EsCuidadorPrincipal,
    PuedeRegistrar,
)
from apps.pacientes.models import Paciente
from apps.seguimiento import services
from apps.seguimiento.models import Horario, Medicacion
from apps.seguimiento.serializers import MedicacionSerializer, RegistroTomaSerializer


class MedicacionListCreateView(APIView):
    """GET/POST /api/pacientes/<id>/medicacion/

    GET: any active cuidador of the patient, or the patient themself.
    POST: principal cuidador only.
    """

    def get_permissions(self):
        if self.request.method == "POST":
            return [IsAuthenticated(), EsCuidadorPrincipal()]
        return [IsAuthenticated(), EsCuidadorDelPaciente()]

    def get(self, request, pk):
        paciente = get_object_or_404(Paciente, pk=pk)
        self.check_object_permissions(request, paciente)

        medicaciones = Medicacion.objects.filter(paciente=paciente).prefetch_related(
            "horarios"
        )
        return Response(MedicacionSerializer(medicaciones, many=True).data)

    def post(self, request, pk):
        paciente = get_object_or_404(Paciente, pk=pk)
        self.check_object_permissions(request, paciente)

        serializer = MedicacionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        medicacion = serializer.save(paciente=paciente)
        return Response(
            MedicacionSerializer(medicacion).data, status=status.HTTP_201_CREATED
        )


class MedicacionDetailView(APIView):
    """PATCH/DELETE /api/medicacion/<id>/ -- principal cuidador only."""

    permission_classes = [IsAuthenticated, EsCuidadorPrincipal]

    def patch(self, request, pk):
        medicacion = get_object_or_404(Medicacion, pk=pk)
        self.check_object_permissions(request, medicacion.paciente)

        serializer = MedicacionSerializer(
            medicacion, data=request.data, partial=True
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(MedicacionSerializer(medicacion).data)

    def delete(self, request, pk):
        medicacion = get_object_or_404(Medicacion, pk=pk)
        self.check_object_permissions(request, medicacion.paciente)

        try:
            medicacion.delete()
        except ProtectedError:
            return Response(
                {"detail": "No se puede eliminar: tiene horarios asociados."},
                status=status.HTTP_409_CONFLICT,
            )
        return Response(status=status.HTTP_204_NO_CONTENT)


class RegistrarTomaView(APIView):
    """POST /api/horarios/<id>/registrar/

    Records that `horario`'s dose was taken today by the requesting
    user. Allowed for any active cuidador of the patient, or the
    patient themself when `puede_autogestionarse` -- the exact
    `PuedeRegistrar` contract (Task 8), checked here against the
    `Paciente` resolved from the `Horario` (`horario.medicacion.paciente`),
    never a new inline check.
    """

    permission_classes = [IsAuthenticated, PuedeRegistrar]

    def post(self, request, pk):
        horario = get_object_or_404(Horario, pk=pk)
        paciente = horario.medicacion.paciente
        self.check_object_permissions(request, paciente)

        try:
            registro = services.registrar_toma(horario, request.user)
        except ValidationError as exc:
            return Response(
                {"detail": exc.messages}, status=status.HTTP_400_BAD_REQUEST
            )
        return Response(
            RegistroTomaSerializer(registro).data, status=status.HTTP_201_CREATED
        )
