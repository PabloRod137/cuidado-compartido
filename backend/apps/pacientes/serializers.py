"""DRF serializers for the pacientes app.

These only shape request/response data. Permission checks and audit-log
writes live in `views_api.py` (object-level permission classes from
`api_permissions.py`, and `registrar_auditoria` from `permissions.py`),
not here.
"""
from django.contrib.auth import get_user_model
from rest_framework import serializers

from apps.pacientes.models import Paciente, RelacionCuidado

User = get_user_model()


class PacienteSerializer(serializers.ModelSerializer):
    """Read shape for a `Paciente` (GET detail, and the created-object
    response for POST /api/pacientes/)."""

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
    """Write shape for POST /api/pacientes/.

    `usuario` is never taken from the request body: the view sets it to
    `request.user`, and creates the principal `RelacionCuidado` alongside
    it. `activo` is not writable here either -- new patients are always
    active.
    """

    class Meta:
        model = Paciente
        fields = [
            "id",
            "nombre",
            "fecha_nacimiento",
            "condiciones_cronicas",
            "puede_autogestionarse",
        ]
        read_only_fields = ["id"]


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
    """Write shape for POST /api/pacientes/<id>/cuidadores/.

    Creates the invited caregiver's own `User` account (this project has
    no separate invitation/onboarding flow yet) alongside the secondary
    `RelacionCuidado`.
    """

    username = serializers.CharField(max_length=150)
    password = serializers.CharField(write_only=True, min_length=8)

    def validate_username(self, value):
        if User.objects.filter(username=value).exists():
            raise serializers.ValidationError("Ya existe un usuario con ese nombre.")
        return value


class AutonomiaSerializer(serializers.Serializer):
    puede_autogestionarse = serializers.BooleanField()
