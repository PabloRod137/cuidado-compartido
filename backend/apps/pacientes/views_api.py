"""Vistas de la API para la app pacientes.

Cada vista que modifica algo llama a `registrar_auditoria` ella misma,
justo después de guardar el cambio, en el mismo método -- nunca mediante
una señal de Django -- para que quede fácil de señalar en la revisión
de dónde sale cada entrada del log.

Los permisos a nivel de objeto siempre pasan por las clases ya existentes
`EsCuidadorPrincipal` / `EsCuidadorDelPaciente` de `api_permissions.py`
(nunca una comprobación nueva metida a mano aquí), llamando a
`check_object_permissions` -- es justo eso lo que convierte un permiso
fallido en un 403 limpio en vez de, por error, dejar ver datos de otro
paciente.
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
    """POST /api/pacientes/ -- da de alta al paciente con una cuenta
    `User` nueva (una persona distinta de quien hace la petición, por
    ejemplo un hijo dando de alta a su madre) y convierte a quien hace la
    petición en su cuidador principal.

    `Paciente.usuario` nunca es `request.user` -- ver el porqué en
    `PacienteCreateSerializer` y en `permissions.puede_registrar`, que es
    donde esa separación evita que se salte el control de autonomía.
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
    """GET /api/pacientes/<id>/ -- cualquier cuidador activo de este
    paciente, o el propio paciente."""

    permission_classes = [IsAuthenticated, EsCuidadorDelPaciente]

    def get(self, request, pk):
        paciente = get_object_or_404(Paciente, pk=pk)
        self.check_object_permissions(request, paciente)
        return Response(PacienteSerializer(paciente).data)


class PacienteCuidadoresView(APIView):
    """POST /api/pacientes/<id>/cuidadores/ -- solo el cuidador principal.

    Crea un `User` nuevo para el cuidador invitado y una
    `RelacionCuidado` secundaria que lo vincula con el paciente.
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
    """PATCH /api/pacientes/<id>/autonomia/ -- solo el cuidador principal.
    Cambia `Paciente.puede_autogestionarse`."""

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
    """PATCH /api/pacientes/<id>/archivar/ -- solo el cuidador principal.
    Pone `Paciente.activo = False`."""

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
    """PATCH /api/relaciones/<id>/revocar/ -- solo el cuidador principal.

    Pone `RelacionCuidado.activo = False`. Nunca borra la fila: las
    `RegistroToma`/`Nota` que ese cuidador creó en el pasado apuntan
    directamente a su `User` (no a la `RelacionCuidado`), y tienen que
    quedar intactas.
    """

    permission_classes = [IsAuthenticated, EsCuidadorPrincipal]

    def patch(self, request, pk):
        relacion = get_object_or_404(RelacionCuidado, pk=pk)
        # EsCuidadorPrincipal comprueba sobre un Paciente, no sobre una
        # RelacionCuidado -- por eso se resuelve el paciente a mano aquí.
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
    """GET /api/pacientes/<id>/auditoria/ -- solo el cuidador principal.

    Solo lectura: esta vista solo define `get`, así que un
    POST/PATCH/PUT/DELETE a esta ruta lo rechaza DRF con un 405 y nunca
    llega a escribir nada. El log se muestra del más reciente al más
    antiguo.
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
