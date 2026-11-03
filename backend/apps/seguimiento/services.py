"""Medication-adherence business logic.

There is no cron/Celery job in this project. "Today's pending doses" are
never pre-created as rows: `tomas_pendientes_hoy` computes them on every
call by comparing each active `Horario` against whether a `RegistroToma`
already exists for today. Keep it that way — do not add a scheduler or
pre-create `RegistroToma` rows for future dates.

Permission checks (who may call `registrar_toma` for a given patient) are
the API layer's responsibility (Task 11), not this module's.
"""
from datetime import timedelta

from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.utils import timezone

from apps.seguimiento.models import Horario, RegistroToma


def _horarios_activos(paciente, fecha):
    """`Horario`s of `paciente`'s medications that are active as of `fecha`:
    `activa=True`, started on or before `fecha`, and not yet ended (no
    `fecha_fin`, or `fecha_fin` on or after `fecha`)."""
    return Horario.objects.filter(
        medicacion__paciente=paciente,
        medicacion__activa=True,
        medicacion__fecha_inicio__lte=fecha,
    ).exclude(medicacion__fecha_fin__lt=fecha)


def tomas_pendientes_hoy(paciente):
    """List today's pending doses for `paciente`: one dict per active
    `Horario` with no `RegistroToma` for today yet.

    Returns a list of dicts with keys `horario_id`, `farmaco`, `hora`.
    """
    today = timezone.localdate()
    horarios = (
        _horarios_activos(paciente, today)
        .exclude(registros_toma__fecha=today)
        .select_related("medicacion")
    )
    return [
        {
            "horario_id": horario.id,
            "farmaco": horario.medicacion.farmaco,
            "hora": horario.hora,
        }
        for horario in horarios
    ]


def _adherencia_en_periodo(paciente, dias):
    """Adherence percentage for `paciente` over the last `dias` days
    (today inclusive): `tomadas / esperadas * 100`, rounded to 1
    decimal. `0.0` if nothing was expected (no active horarios)."""
    today = timezone.localdate()
    esperadas = _horarios_activos(paciente, today).count() * dias
    if esperadas == 0:
        return 0.0
    desde = today - timedelta(days=dias - 1)
    tomadas = RegistroToma.objects.filter(
        horario__medicacion__paciente=paciente,
        fecha__gte=desde,
        fecha__lte=today,
        tomada=True,
    ).count()
    return round(tomadas / esperadas * 100, 1)


def adherencia_ultimos_7_dias(paciente):
    """Adherence percentage for `paciente` over the last 7 days. See
    `_adherencia_en_periodo`."""
    return _adherencia_en_periodo(paciente, 7)


def adherencia_ultimo_mes(paciente):
    """Adherence percentage for `paciente` over the last 30 days. Same
    computation as `adherencia_ultimos_7_dias`, just over a longer
    window. See `_adherencia_en_periodo`."""
    return _adherencia_en_periodo(paciente, 30)


def registrar_toma(horario, usuario, fecha=None):
    """Record that `horario`'s dose was taken on `fecha` (today, if not
    given), registered by `usuario`.

    Raises `ValidationError` if a `RegistroToma` already exists for that
    `(horario, fecha)`, if the medication's `fecha_fin` has already
    passed as of `fecha`, or if the medication is not `activa`. Does not
    check whether `usuario` is allowed to register for this patient —
    that is the API layer's job (Task 11).
    """
    if fecha is None:
        fecha = timezone.localdate()

    if not horario.medicacion.activa:
        raise ValidationError(
            "No se puede registrar una toma: la medicación no está activa."
        )

    fecha_fin = horario.medicacion.fecha_fin
    if fecha_fin is not None and fecha_fin < fecha:
        raise ValidationError(
            "No se puede registrar una toma: la medicación ya ha finalizado."
        )

    if RegistroToma.objects.filter(horario=horario, fecha=fecha).exists():
        raise ValidationError(
            "Ya existe un registro de toma para este horario en esta fecha."
        )

    try:
        return RegistroToma.objects.create(
            horario=horario, fecha=fecha, registrado_por=usuario
        )
    except IntegrityError:
        # Race condition: another request created the row between our
        # existence check and this create().
        raise ValidationError(
            "Ya existe un registro de toma para este horario en esta fecha."
        )
