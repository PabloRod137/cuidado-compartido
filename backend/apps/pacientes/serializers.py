"""Serializers de DRF para la app pacientes.

Solo dan forma a los datos de entrada/salida. Los permisos y la escritura
en el log de auditoría viven en `views_api.py` (las clases de
`api_permissions.py` y `registrar_auditoria` de `permissions.py`), no
aquí -- un serializer no decide quién puede hacer qué, solo qué pinta
tienen los datos.
"""
from django.contrib.auth import get_user_model
from rest_framework import serializers

from apps.pacientes.models import LogAuditoria, Paciente, RelacionCuidado

User = get_user_model()


def _validar_username_disponible(value):
    """Comprueba que no exista ya un User con ese username.

    Función compartida por `PacienteCreateSerializer` e
    `InvitarCuidadorSerializer`, que dan de alta cuentas nuevas por dos
    vías distintas pero con la misma regla -- así no hay que mantener la
    misma comprobación duplicada en dos sitios.
    """
    if User.objects.filter(username=value).exists():
        raise serializers.ValidationError("Ya existe un usuario con ese nombre.")
    return value


class PacienteSerializer(serializers.ModelSerializer):
    """Forma de lectura de un `Paciente` (GET detalle, y la respuesta del
    objeto creado en POST /api/pacientes/)."""

    class Meta:
        model = Paciente
        fields = [
            "id",
            "nombre",
            "fecha_nacimiento",
            "condiciones_cronicas",
            "puede_autogestionarse",
            "activo",
        ]
        read_only_fields = ["id", "activo"]


class PacienteCreateSerializer(serializers.ModelSerializer):
    """Forma de escritura de POST /api/pacientes/.

    El paciente que se da de alta es una persona distinta del cuidador
    que hace la petición (por ejemplo, un hijo dando de alta a su madre),
    así que aquí se crea una cuenta `User` completamente nueva para el
    paciente -- el mismo patrón que `InvitarCuidadorSerializer` usa para
    un cuidador secundario invitado. `usuario` nunca sale del cuerpo de
    la petición ni es nunca `request.user`: la vista crea este `User`
    nuevo, lo asigna, y después crea la `RelacionCuidado` principal con
    `request.user` (quien hace la petición) como cuidador. `activo`
    tampoco es escribible aquí -- un paciente recién creado siempre
    empieza activo.
    """

    username = serializers.CharField(max_length=150, write_only=True)
    password = serializers.CharField(write_only=True, min_length=8)

    class Meta:
        model = Paciente
        fields = [
            "id",
            "username",
            "password",
            "nombre",
            "fecha_nacimiento",
            "condiciones_cronicas",
            "puede_autogestionarse",
        ]
        read_only_fields = ["id"]

    def validate_username(self, value):
        return _validar_username_disponible(value)


class RelacionCuidadoSerializer(serializers.ModelSerializer):
    cuidador_username = serializers.CharField(source="cuidador.username", read_only=True)

    class Meta:
        model = RelacionCuidado
        fields = [
            "id",
            "paciente",
            "cuidador",
            "cuidador_username",
            "rol",
            "activo",
            "creado_en",
        ]
        read_only_fields = fields


class InvitarCuidadorSerializer(serializers.Serializer):
    """Forma de escritura de POST /api/pacientes/<id>/cuidadores/.

    Crea la cuenta `User` del cuidador invitado con una contraseña
    provisional que el principal le pasa directamente -- el proyecto no
    tiene (ni necesita) un flujo de invitación por email: depender de un
    servidor de correo configurado correctamente es justo el tipo de cosa
    que puede fallar el día de la defensa sin avisar.
    """

    username = serializers.CharField(max_length=150)
    password = serializers.CharField(write_only=True, min_length=8)

    def validate_username(self, value):
        return _validar_username_disponible(value)


class AutonomiaSerializer(serializers.Serializer):
    puede_autogestionarse = serializers.BooleanField()


class LogAuditoriaSerializer(serializers.ModelSerializer):
    """Forma de solo lectura de GET /api/pacientes/<id>/auditoria/."""

    actor_username = serializers.CharField(source="actor.username", read_only=True)

    class Meta:
        model = LogAuditoria
        fields = [
            "id",
            "paciente",
            "actor",
            "actor_username",
            "accion",
            "detalle",
            "creado_en",
        ]
        read_only_fields = fields
