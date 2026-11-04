"""Serializers de DRF para la app seguimiento (la parte de
Medicacion/Horario, Nota y Cita).

Estos serializers solo dan forma a los datos de entrada/salida. Los
permisos (quién puede hacer qué) viven en `views_api.py`, reutilizando
las clases de `apps.pacientes.api_permissions` — nunca se duplica esa
lógica aquí.
"""
from django.db import transaction
from rest_framework import serializers

from apps.seguimiento.models import Cita, Horario, Medicacion, Nota, RegistroToma


class HorarioSerializer(serializers.ModelSerializer):
    """Forma anidada de lectura/escritura de un `Horario` dentro de una
    `Medicacion`."""

    class Meta:
        model = Horario
        fields = ["id", "hora"]
        read_only_fields = ["id"]


class MedicacionSerializer(serializers.ModelSerializer):
    """Forma de lectura/escritura de `Medicacion`, con `Horario` anidado
    y escribible (al crear se crean también sus horarios; al editar se
    reemplazan todos).

    `paciente` es de solo lectura aquí a propósito: la vista lo saca de
    la URL (`/api/pacientes/<id>/medicacion/`) y lo pasa a `save()`, el
    mismo truco que usa `PacienteCreateSerializer` para no fiarse nunca
    del cuerpo de la petición. Si dejáramos que `paciente` viniera en el
    body, alguien podría mandar un id de paciente distinto al de la URL
    y colarse en los datos de otro paciente que no es el que pasó la
    comprobación de permisos.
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
        # Todo esto va dentro de una transacción porque
        # `instance.horarios.all().delete()` de ahí abajo puede lanzar
        # `ProtectedError` (un `Horario` con historial de tomas
        # registradas no se puede borrar) a mitad de la función. Sin la
        # transacción, los cambios de `dosis`/`farmaco`/etc. que ya
        # había aplicado `instance.save()` se quedarían guardados aunque
        # el reemplazo de horarios fallara después — una actualización a
        # medias, con el formulario diciendo "error" pero parte de los
        # datos ya cambiados. La vista (nunca este serializer) es quien
        # se encarga de capturar ese `ProtectedError` y devolver una
        # respuesta decente al usuario; aquí simplemente dejamos que se
        # propague fuera del bloque `atomic()`, que deshace todo lo
        # hecho dentro.
        with transaction.atomic():
            horarios_data = validated_data.pop("horarios", None)
            for attr, value in validated_data.items():
                setattr(instance, attr, value)
            instance.save()
            if horarios_data is not None:
                # Reemplazo total: es la forma más simple de manejar una
                # colección anidada escribible cuando el cliente no manda
                # ningún identificador estable con el que emparejar
                # "esta fila ya existía" contra "esta es nueva".
                instance.horarios.all().delete()
                for horario_data in horarios_data:
                    Horario.objects.create(medicacion=instance, **horario_data)
        return instance


class RegistroTomaSerializer(serializers.ModelSerializer):
    """Forma de respuesta, solo lectura, de un `RegistroToma` creado por
    `POST /api/horarios/<id>/registrar/`. El cuerpo de la petición no
    lleva ningún campo -- `horario`, `fecha` y `registrado_por` los
    calcula el servidor (ver `views_api.RegistrarTomaView`), nunca se
    aceptan desde el cliente."""

    class Meta:
        model = RegistroToma
        fields = ["id", "horario", "fecha", "tomada", "fecha_hora_registro", "registrado_por"]
        read_only_fields = fields


class NotaSerializer(serializers.ModelSerializer):
    """Forma de lectura/creación de `Nota`.

    `Nota` es inmutable a nivel de API a propósito: no existe ningún
    endpoint para editarla (eso se garantiza porque esa ruta
    simplemente no existe en `urls_api.py`, no marcando el campo como
    solo lectura aquí -- mira el docstring de ese módulo). Este
    serializer solo sirve para `GET`/`POST
    /api/pacientes/<id>/notas/`. `paciente` y `autor` son de solo
    lectura: la vista saca `paciente` de la URL y `autor` de
    `request.user`, el mismo patrón que usa `MedicacionSerializer` para
    no fiarse del cuerpo de la petición.
    """

    class Meta:
        model = Nota
        fields = ["id", "paciente", "autor", "texto", "creado_en", "eliminada"]
        read_only_fields = ["id", "paciente", "autor", "creado_en", "eliminada"]


class CitaSerializer(serializers.ModelSerializer):
    """Forma de lectura/escritura de `Cita`.

    `paciente` es de solo lectura aquí, mismo patrón que
    `MedicacionSerializer` y `NotaSerializer`: la vista lo saca de la
    URL (`/api/pacientes/<id>/citas/`) y lo pasa a `save()`, nunca se
    acepta desde el cliente.
    """

    class Meta:
        model = Cita
        fields = ["id", "paciente", "motivo", "fecha_hora", "lugar", "acompana"]
        read_only_fields = ["id", "paciente"]
