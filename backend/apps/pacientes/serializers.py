"""DRF serializers for the pacientes app.

These only shape request/response data. Permission checks and audit-log
writes live in `views_api.py` (object-level permission classes from
`api_permissions.py`, and `registrar_auditoria` from `permissions.py`),
not here.
"""
from django.contrib.auth import get_user_model
from rest_framework import serializers

from apps.pacientes.models import LogAuditoria, Paciente, RelacionCuidado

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

    The patient being registered is a distinct person from the caregiver
    submitting the request (e.g. an adult child registering their elderly
    parent), so this creates a brand-new `User` for the patient themself
    -- the same pattern `InvitarCuidadorSerializer` uses for an invited
    secondary caregiver. `usuario` is never taken from the request body
    and is never `request.user`: the view creates this new `User` and
    assigns it, then creates the principal `RelacionCuidado` with
    `request.user` (the submitter) as the caregiver. `activo` is not
    writable here either -- new patients are always active.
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
        if User.objects.filter(username=value).exists():
            raise serializers.ValidationError("Ya existe un usuario con ese nombre.")
        return value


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


class LogAuditoriaSerializer(serializers.ModelSerializer):
    """Read-only shape for GET /api/pacientes/<id>/auditoria/."""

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
