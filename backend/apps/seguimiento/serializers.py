"""DRF serializers for the seguimiento app (Medicacion/Horario parts).

These only shape request/response data. Permission checks live in
`views_api.py` (object-level permission classes reused from
`apps.pacientes.api_permissions`, never duplicated here).
"""
from django.db import transaction
from rest_framework import serializers

from apps.seguimiento.models import Cita, Horario, Medicacion, Nota, RegistroToma


class HorarioSerializer(serializers.ModelSerializer):
    """Nested read/write shape for a `Horario` of a `Medicacion`."""

    class Meta:
        model = Horario
        fields = ["id", "hora"]
        read_only_fields = ["id"]


class MedicacionSerializer(serializers.ModelSerializer):
    """Read/write shape for `Medicacion`, with `Horario` nested and
    writable (create and replace-on-update).

    `paciente` is read-only here: the view resolves it from the URL
    (`/api/pacientes/<id>/medicacion/`) and passes it into `save()`, the
    same way `PacienteCreateSerializer` keeps `usuario` out of the
    writable body -- never trusted from client input, to avoid a caller
    smuggling a different patient id into the request body than the one
    in the URL/permission check.
    """

    horarios = HorarioSerializer(many=True, required=False)

    class Meta:
        model = Medicacion
        fields = [
            "id",
            "paciente",
            "farmaco",
            "dosis",
            "fecha_inicio",
            "fecha_fin",
            "activa",
            "horarios",
        ]
        read_only_fields = ["id", "paciente"]

    def create(self, validated_data):
        horarios_data = validated_data.pop("horarios", [])
        medicacion = Medicacion.objects.create(**validated_data)
        for horario_data in horarios_data:
            Horario.objects.create(medicacion=medicacion, **horario_data)
        return medicacion

    def update(self, instance, validated_data):
        # Wrapped in a transaction: `instance.horarios.all().delete()`
        # below can raise `ProtectedError` (a `Horario` with
        # `RegistroToma` history is protected from deletion) partway
        # through this method. Without this, the `dosis`/`farmaco`/etc.
        # field changes already applied by `instance.save()` would
        # commit even though the horarios replacement failed, leaving a
        # half-applied update. The view (never this serializer) is
        # responsible for catching `ProtectedError` and turning it into
        # a clean response -- it propagates out of this `atomic()` block
        # untouched, rolling back everything done here.
        with transaction.atomic():
            horarios_data = validated_data.pop("horarios", None)
            for attr, value in validated_data.items():
                setattr(instance, attr, value)
            instance.save()
            if horarios_data is not None:
                # Replace-all: simplest semantics for a nested writable
                # collection with no stable client-supplied identity to
                # match existing rows against.
                instance.horarios.all().delete()
                for horario_data in horarios_data:
                    Horario.objects.create(medicacion=instance, **horario_data)
        return instance


class RegistroTomaSerializer(serializers.ModelSerializer):
    """Read-only response shape for a `RegistroToma` created by
    `POST /api/horarios/<id>/registrar/`. The request body takes no
    fields -- `horario`, `fecha` and `registrado_por` are all derived
    server-side by the view (see `views_api.RegistrarTomaView`)."""

    class Meta:
        model = RegistroToma
        fields = ["id", "horario", "fecha", "tomada", "fecha_hora_registro", "registrado_por"]
        read_only_fields = fields


class NotaSerializer(serializers.ModelSerializer):
    """Read/create shape for `Nota`.

    `Nota` is intentionally immutable at the API level: there is no
    update endpoint anywhere (enforced by the absence of a route in
    `urls_api.py`, not by a read-only field here -- see that module's
    docstring). This serializer only ever backs `GET`/`POST
    /api/pacientes/<id>/notas/`. `paciente` and `autor` are read-only:
    the view resolves `paciente` from the URL and `autor` from
    `request.user`, the same pattern as `MedicacionSerializer` keeps
    `paciente` out of the writable body.
    """

    class Meta:
        model = Nota
        fields = ["id", "paciente", "autor", "texto", "creado_en", "eliminada"]
        read_only_fields = ["id", "paciente", "autor", "creado_en", "eliminada"]


class CitaSerializer(serializers.ModelSerializer):
    """Read/write shape for `Cita`.

    `paciente` is read-only here, same pattern as `MedicacionSerializer`
    and `NotaSerializer`: the view resolves it from the URL
    (`/api/pacientes/<id>/citas/`) and passes it into `save()`, never
    trusted from client input.
    """

    class Meta:
        model = Cita
        fields = ["id", "paciente", "motivo", "fecha_hora", "lugar", "acompana"]
        read_only_fields = ["id", "paciente"]
