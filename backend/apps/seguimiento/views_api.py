"""Vistas de la API para la app seguimiento (Medicacion/Horario,
RegistroToma, Nota y Cita).

Las comprobaciones de permisos a nivel de objeto siempre pasan por las
clases ya existentes `EsCuidadorDelPaciente` / `EsCuidadorPrincipal` de
`apps.pacientes.api_permissions` (nunca se monta una comprobación nueva
a mano aquí), llamando a `check_object_permissions` -- el mismo patrón
que usa `apps.pacientes/views_api.py`.

Según la matriz de permisos del apartado 5 de la memoria ("CRUD
medicación/horarios"): crear, editar y borrar es solo para el cuidador
principal; el GET (listar/detalle) está abierto a cualquier cuidador
activo (principal o secundario) o al propio paciente.

La matriz de `Cita` es distinta (mira `CitaListCreateView`/
`CitaDetailView`): crear/editar/borrar está abierto a cualquier
cuidador activo, principal o secundario, a través de la clase de
permiso `EsCuidadorActivo`; el paciente se queda solo con el GET.
"""
from django.core.exceptions import ValidationError
from django.db.models import ProtectedError
from django.utils import timezone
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
from apps.seguimiento.models import Cita, Horario, Medicacion, Nota, RegistroToma
from apps.seguimiento.serializers import (
    CitaSerializer,
    MedicacionSerializer,
    NotaSerializer,
    RegistroTomaSerializer,
)


class MedicacionListCreateView(APIView):
    """GET/POST /api/pacientes/<id>/medicacion/

    GET: cualquier cuidador activo del paciente, o el propio paciente.
    POST: solo el cuidador principal.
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
    """PATCH/DELETE /api/medicacion/<id>/ -- solo el cuidador
    principal."""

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
            # El reemplazo de `horarios` ha intentado borrar uno que
            # todavía tiene historial de tomas registradas -- se
            # rechaza en vez de dejarlo caer en silencio y perder ese
            # historial. `serializer.update()` envuelve todo en una
            # transacción, así que tampoco se ha guardado ningún otro
            # cambio de este mismo request (por ejemplo, la `dosis`).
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

    Registra que la toma de `horario` se ha hecho hoy, a nombre de
    quien hace la petición. Permitido para cualquier cuidador activo
    del paciente, o para el propio paciente cuando tiene
    `puede_autogestionarse` -- exactamente el contrato de
    `PuedeRegistrar`, comprobado aquí contra el `Paciente` que se saca
    del `Horario` (`horario.medicacion.paciente`); nunca una
    comprobación nueva hecha a mano.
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

    def delete(self, request, pk):
        """Deshace la toma de hoy de `horario`, solo si fuiste tú quien
        la registró. `RegistroToma` tiene `unique_together =
        ("horario", "fecha")`, así que solo puede existir una fila por
        horario y día -- "la tuya, de hoy" y "la última tuya de hoy" son,
        por construcción, la misma fila."""
        horario = get_object_or_404(Horario, pk=pk)
        paciente = horario.medicacion.paciente
        self.check_object_permissions(request, paciente)

        registro = RegistroToma.objects.filter(
            horario=horario,
            fecha=timezone.localdate(),
            registrado_por=request.user,
        ).first()
        if registro is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        registro.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class NotaListCreateView(APIView):
    """GET/POST /api/pacientes/<id>/notas/

    GET: cualquier cuidador activo del paciente, o el propio paciente
    (las notas dadas de baja lógica quedan excluidas).
    POST: cualquier cuidador activo, o el propio paciente cuando puede
    autogestionarse -- el mismo contrato de `PuedeRegistrar` que se usa
    para registrar una toma.
    """

    def get_permissions(self):
        if self.request.method == "POST":
            return [IsAuthenticated(), PuedeRegistrar(), PacienteActivo()]
        return [IsAuthenticated(), EsCuidadorDelPaciente()]

    def get(self, request, pk):
        paciente = get_object_or_404(Paciente, pk=pk)
        self.check_object_permissions(request, paciente)

        notas = Nota.objects.filter(paciente=paciente, eliminada=False)
        notas = services.filtrar_notas_por_fecha(
            notas, request.GET.get("desde"), request.GET.get("hasta")
        )
        return Response(NotaSerializer(notas, many=True).data)

    def post(self, request, pk):
        paciente = get_object_or_404(Paciente, pk=pk)
        self.check_object_permissions(request, paciente)

        serializer = NotaSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        nota = serializer.save(paciente=paciente, autor=request.user)
        return Response(NotaSerializer(nota).data, status=status.HTTP_201_CREATED)


class NotaEliminarView(APIView):
    """PATCH /api/notas/<id>/eliminar/ -- la ÚNICA ruta que modifica una
    `Nota`. Le hace una baja lógica (pone `eliminada=True`) y nada más:
    no se lee ni se aplica ningún campo del cuerpo de la petición, así
    que no hay forma de colar un cambio de `texto` por aquí. Solo el
    cuidador principal -- a propósito más restrictivo que la regla de
    creación de `PuedeRegistrar`.

    No existe, a propósito, ninguna vista ni ruta general para editar
    una `Nota`, ni en este módulo ni en `urls_api.py`: `texto` es
    inmutable una vez creada. Esta es una de las garantías de
    integridad más importantes del proyecto, así que si tocas algo de
    notas, revisa que esto siga siendo cierto.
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

    Según la matriz de permisos del apartado 5 ("CRUD citas"): a
    diferencia de medicación, aquí tanto el principal como el
    secundario pueden crear/editar/borrar -- solo el propio paciente se
    queda en solo lectura. El POST usa `EsCuidadorActivo` (cualquier
    cuidador activo, nunca el paciente), no `EsCuidadorDelPaciente`
    (que también dejaría pasar al paciente) ni `EsCuidadorPrincipal`
    (que dejaría fuera, por error, al secundario).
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
    """PATCH/DELETE /api/citas/<id>/ -- cualquier cuidador activo
    (principal o secundario), nunca el propio paciente."""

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
