"""API views for the seguimiento app (Medicacion/Horario parts).

Object-level permission checks always go through the existing
`EsCuidadorDelPaciente` / `EsCuidadorPrincipal` classes from
`apps.pacientes.api_permissions` (never a new inline check), via
`check_object_permissions`, matching apps.pacientes' views_api.py.

Per spec §5's permission matrix ("CRUD medicación/horarios"): create,
update and delete are principal-only; GET (list/detail) is open to any
active cuidador (principal or secundario) or the patient themself.

`Cita`'s matrix differs (see `CitaListCreateView`/`CitaDetailView`):
create/update/delete are open to any active cuidador, principal or
secundario, via the `EsCuidadorActivo` permission class; the patient is
restricted to GET.
"""
from django.core.exceptions import ValidationError
from django.db.models import ProtectedError
from rest_framework import status
from rest_framework.generics import get_object_or_404
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.pacientes.api_permissions import (
    EsCuidadorActivo,
    EsCuidadorDelPaciente,
    EsCuidadorPrincipal,
    PacienteActivo,
    PuedeRegistrar,
)
from apps.pacientes.models import Paciente
from apps.seguimiento import services
from apps.seguimiento.models import Cita, Horario, Medicacion, Nota
from apps.seguimiento.serializers import (
    CitaSerializer,
    MedicacionSerializer,
    NotaSerializer,
    RegistroTomaSerializer,
)


class MedicacionListCreateView(APIView):
    """GET/POST /api/pacientes/<id>/medicacion/

    GET: any active cuidador of the patient, or the patient themself.
    POST: principal cuidador only.
    """

    def get_permissions(self):
        if self.request.method == "POST":
            return [IsAuthenticated(), EsCuidadorPrincipal(), PacienteActivo()]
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
        try:
            serializer.save()
        except ProtectedError:
            # A `horarios` replace-all tried to delete a `Horario` that
            # still has `RegistroToma` history attached -- rejected
            # rather than silently dropped. `serializer.update()` wraps
            # its work in a transaction, so none of this request's other
            # field changes (e.g. `dosis`) were committed either.
            return Response(
                {
                    "detail": (
                        "No se puede actualizar: uno de los horarios "
                        "tiene registros de toma asociados."
                    )
                },
                status=status.HTTP_409_CONFLICT,
            )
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

    permission_classes = [IsAuthenticated, PuedeRegistrar, PacienteActivo]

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


class NotaListCreateView(APIView):
    """GET/POST /api/pacientes/<id>/notas/

    GET: any active cuidador of the patient, or the patient themself
    (soft-deleted notas are excluded).
    POST: any active cuidador, or the patient themself when they may
    self-manage -- the exact `PuedeRegistrar` contract (Task 8), same
    rule as registering a toma.
    """

    def get_permissions(self):
        if self.request.method == "POST":
            return [IsAuthenticated(), PuedeRegistrar(), PacienteActivo()]
        return [IsAuthenticated(), EsCuidadorDelPaciente()]

    def get(self, request, pk):
        paciente = get_object_or_404(Paciente, pk=pk)
        self.check_object_permissions(request, paciente)

        notas = Nota.objects.filter(paciente=paciente, eliminada=False)
        return Response(NotaSerializer(notas, many=True).data)

    def post(self, request, pk):
        paciente = get_object_or_404(Paciente, pk=pk)
        self.check_object_permissions(request, paciente)

        serializer = NotaSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        nota = serializer.save(paciente=paciente, autor=request.user)
        return Response(NotaSerializer(nota).data, status=status.HTTP_201_CREATED)


class NotaEliminarView(APIView):
    """PATCH /api/notas/<id>/eliminar/ -- the *only* mutation route for
    `Nota`. Soft-deletes it (sets `eliminada=True`) and nothing else:
    no request body field is read or applied, so there is no way to
    smuggle a `texto` change through this action. Principal cuidador
    only -- deliberately stricter than `PuedeRegistrar`'s create rule.

    There is intentionally no general update view/route for `Nota`
    anywhere in this module or in `urls_api.py`: `texto` is immutable
    once created, per the task brief's Review Focus.
    """

    permission_classes = [IsAuthenticated, EsCuidadorPrincipal]

    def patch(self, request, pk):
        nota = get_object_or_404(Nota, pk=pk)
        self.check_object_permissions(request, nota.paciente)

        nota.eliminada = True
        nota.save(update_fields=["eliminada"])
        return Response(NotaSerializer(nota).data)


class CitaListCreateView(APIView):
    """GET/POST /api/pacientes/<id>/citas/

    Per spec §5's permission matrix ("CRUD citas"): unlike medicación,
    both principal and secundario cuidadores may create/edit/delete --
    only the patient themself is read-only. POST uses `EsCuidadorActivo`
    (any active cuidador, never the patient), not `EsCuidadorDelPaciente`
    (which would also allow the patient) or `EsCuidadorPrincipal` (which
    would wrongly exclude secundario).
    """

    def get_permissions(self):
        if self.request.method == "POST":
            return [IsAuthenticated(), EsCuidadorActivo(), PacienteActivo()]
        return [IsAuthenticated(), EsCuidadorDelPaciente()]

    def get(self, request, pk):
        paciente = get_object_or_404(Paciente, pk=pk)
        self.check_object_permissions(request, paciente)

        citas = Cita.objects.filter(paciente=paciente)
        return Response(CitaSerializer(citas, many=True).data)

    def post(self, request, pk):
        paciente = get_object_or_404(Paciente, pk=pk)
        self.check_object_permissions(request, paciente)

        serializer = CitaSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        cita = serializer.save(paciente=paciente)
        return Response(CitaSerializer(cita).data, status=status.HTTP_201_CREATED)


class CitaDetailView(APIView):
    """PATCH/DELETE /api/citas/<id>/ -- any active cuidador (principal or
    secundario), never the patient themself."""

    permission_classes = [IsAuthenticated, EsCuidadorActivo]

    def patch(self, request, pk):
        cita = get_object_or_404(Cita, pk=pk)
        self.check_object_permissions(request, cita.paciente)

        serializer = CitaSerializer(cita, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(CitaSerializer(cita).data)

    def delete(self, request, pk):
        cita = get_object_or_404(Cita, pk=pk)
        self.check_object_permissions(request, cita.paciente)

        cita.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
