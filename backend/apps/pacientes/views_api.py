"""API views for the pacientes app.

Every mutating view calls `registrar_auditoria` itself, right after the
model change, in the same method -- never via a signal -- so the audit
trail stays easy to point at in review.

Object-level permission checks always go through the existing
`EsCuidadorPrincipal` / `EsCuidadorDelPaciente` classes from
`api_permissions.py` (never a new inline check), via
`check_object_permissions`, which is what turns a failed check into a
403 rather than silently leaking another patient's data.
"""
from django.contrib.auth import get_user_model
from rest_framework import status
from rest_framework.generics import get_object_or_404
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.pacientes.api_permissions import EsCuidadorDelPaciente, EsCuidadorPrincipal
from apps.pacientes.models import LogAuditoria, Paciente, RelacionCuidado
from apps.pacientes.permissions import (
    RevocarUltimoPrincipalError,
    registrar_auditoria,
    revocar_relacion,
)
from apps.pacientes.serializers import (
    AutonomiaSerializer,
    InvitarCuidadorSerializer,
    LogAuditoriaSerializer,
    PacienteCreateSerializer,
    PacienteSerializer,
    RelacionCuidadoSerializer,
)

User = get_user_model()


class PacienteCreateView(APIView):
    """POST /api/pacientes/ -- creates a brand-new `User` for the patient
    being registered (a distinct person from the caller, e.g. an adult
    child registering their elderly parent) and makes `request.user` --
    the caller -- its principal caregiver.

    `Paciente.usuario` is never `request.user`: see
    `PacienteCreateSerializer` for why, and `permissions.puede_registrar`
    for the autonomy-gating bug this separation keeps alive.
    """

    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = PacienteCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        validated_data = dict(serializer.validated_data)
        username = validated_data.pop("username")
        password = validated_data.pop("password")

        paciente_usuario = User.objects.create_user(username=username, password=password)
        paciente = Paciente.objects.create(usuario=paciente_usuario, **validated_data)
        RelacionCuidado.objects.create(
            cuidador=request.user,
            paciente=paciente,
            rol=RelacionCuidado.Rol.PRINCIPAL,
            activo=True,
        )
        return Response(PacienteSerializer(paciente).data, status=status.HTTP_201_CREATED)


class PacienteDetailView(APIView):
    """GET /api/pacientes/<id>/ -- any active caregiver of this patient,
    or the patient themself."""

    permission_classes = [IsAuthenticated, EsCuidadorDelPaciente]

    def get(self, request, pk):
        paciente = get_object_or_404(Paciente, pk=pk)
        self.check_object_permissions(request, paciente)
        return Response(PacienteSerializer(paciente).data)


class PacienteCuidadoresView(APIView):
    """POST /api/pacientes/<id>/cuidadores/ -- principal caregiver only.

    Creates a new `User` for the invited caregiver and a secondary
    `RelacionCuidado` linking them to the patient.
    """

    permission_classes = [IsAuthenticated, EsCuidadorPrincipal]

    def post(self, request, pk):
        paciente = get_object_or_404(Paciente, pk=pk)
        self.check_object_permissions(request, paciente)

        serializer = InvitarCuidadorSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        nuevo_cuidador = User.objects.create_user(
            username=serializer.validated_data["username"],
            password=serializer.validated_data["password"],
        )
        relacion = RelacionCuidado.objects.create(
            cuidador=nuevo_cuidador,
            paciente=paciente,
            rol=RelacionCuidado.Rol.SECUNDARIO,
            activo=True,
        )
        registrar_auditoria(
            actor=request.user,
            paciente=paciente,
            accion=LogAuditoria.Accion.INVITAR_CUIDADOR,
            detalle=f"Invitado: {nuevo_cuidador.username}",
        )
        return Response(
            RelacionCuidadoSerializer(relacion).data, status=status.HTTP_201_CREATED
        )


class PacienteAutonomiaView(APIView):
    """PATCH /api/pacientes/<id>/autonomia/ -- principal caregiver only.
    Sets `Paciente.puede_autogestionarse`."""

    permission_classes = [IsAuthenticated, EsCuidadorPrincipal]

    def patch(self, request, pk):
        paciente = get_object_or_404(Paciente, pk=pk)
        self.check_object_permissions(request, paciente)

        serializer = AutonomiaSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        valor_anterior = paciente.puede_autogestionarse
        valor_nuevo = serializer.validated_data["puede_autogestionarse"]
        paciente.puede_autogestionarse = valor_nuevo
        paciente.save(update_fields=["puede_autogestionarse"])
        registrar_auditoria(
            actor=request.user,
            paciente=paciente,
            accion=LogAuditoria.Accion.CAMBIAR_AUTONOMIA,
            detalle=f"{valor_anterior} -> {valor_nuevo}",
        )
        return Response(PacienteSerializer(paciente).data)


class PacienteArchivarView(APIView):
    """PATCH /api/pacientes/<id>/archivar/ -- principal caregiver only.
    Sets `Paciente.activo = False`."""

    permission_classes = [IsAuthenticated, EsCuidadorPrincipal]

    def patch(self, request, pk):
        paciente = get_object_or_404(Paciente, pk=pk)
        self.check_object_permissions(request, paciente)

        paciente.activo = False
        paciente.save(update_fields=["activo"])
        registrar_auditoria(
            actor=request.user,
            paciente=paciente,
            accion=LogAuditoria.Accion.ARCHIVAR_PACIENTE,
        )
        return Response(PacienteSerializer(paciente).data)


class RelacionRevocarView(APIView):
    """PATCH /api/relaciones/<id>/revocar/ -- principal caregiver only.

    Sets `RelacionCuidado.activo = False`. Never deletes the row: past
    `RegistroToma`/`Nota` rows created by that caregiver reference their
    `User` directly (not the `RelacionCuidado`), and must stay intact.
    """

    permission_classes = [IsAuthenticated, EsCuidadorPrincipal]

    def patch(self, request, pk):
        relacion = get_object_or_404(RelacionCuidado, pk=pk)
        # The permission class checks against the Paciente, not the
        # RelacionCuidado -- resolve it explicitly.
        self.check_object_permissions(request, relacion.paciente)

        try:
            revocar_relacion(relacion)
        except RevocarUltimoPrincipalError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)

        registrar_auditoria(
            actor=request.user,
            paciente=relacion.paciente,
            accion=LogAuditoria.Accion.RETIRAR_CUIDADOR,
            detalle=f"Revocado: {relacion.cuidador.username}",
        )
        return Response(RelacionCuidadoSerializer(relacion).data)


class PacienteAuditoriaView(APIView):
    """GET /api/pacientes/<id>/auditoria/ -- principal caregiver only.

    Read-only: this view defines only `get`, so POST/PATCH/PUT/DELETE on
    this path are rejected by DRF with 405 and never reach a write. The
    log is newest first.
    """

    permission_classes = [IsAuthenticated, EsCuidadorPrincipal]

    def get(self, request, pk):
        paciente = get_object_or_404(Paciente, pk=pk)
        self.check_object_permissions(request, paciente)

        logs = (
            LogAuditoria.objects.filter(paciente=paciente)
            .select_related("actor")
            .order_by("-creado_en", "-id")
        )
        return Response(LogAuditoriaSerializer(logs, many=True).data)
