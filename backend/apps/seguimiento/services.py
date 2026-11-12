"""Lógica de negocio sobre medicación y adherencia al tratamiento.

Aquí no hay ningún cron ni Celery. Las "tomas pendientes de hoy" nunca
se precrean como filas en la base de datos: `tomas_pendientes_hoy` las
calcula al vuelo cada vez que se llama, comparando cada `Horario` activo
contra si ya existe un `RegistroToma` para hoy. Que quede así, por
favor: no merece la pena meter un scheduler en un proyecto de este
tamaño, y es justo el tipo de pieza extra que podría fallar en el peor
momento posible (el día de la demo).

Este módulo no comprueba permisos (quién puede registrar una toma de
qué paciente) — eso es cosa de la capa de la API/vistas, no de aquí.
Mantener la lógica de negocio separada de quién tiene permiso para
ejecutarla hace que cada pieza se pueda testear por separado.
"""
from datetime import timedelta

from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.utils import timezone
from django.utils.dateparse import parse_date

from apps.seguimiento.models import Horario, RegistroToma


def _horarios_activos(paciente, fecha):
    """Horarios de las medicaciones de `paciente` que estaban activos en
    `fecha`: la medicación tiene `activa=True`, ya había empezado
    (`fecha_inicio` <= `fecha`) y todavía no había acabado (sin
    `fecha_fin`, o `fecha_fin` en o después de `fecha`)."""
    return Horario.objects.filter(
        medicacion__paciente=paciente,
        medicacion__activa=True,
        medicacion__fecha_inicio__lte=fecha,
    ).exclude(medicacion__fecha_fin__lt=fecha)


def tomas_pendientes_hoy(paciente):
    """Lista de tomas pendientes de hoy para `paciente`: un diccionario
    por cada `Horario` activo que todavía no tiene un `RegistroToma`
    registrado hoy.

    Devuelve una lista de dicts con las claves `horario_id`, `farmaco`
    y `hora`.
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


def _adherencia_en_periodo(paciente, dias, hasta=None):
    """Porcentaje de adherencia de `paciente` en los `dias` días hasta
    `hasta` inclusive (si no se indica, hasta hoy): `tomadas / esperadas
    * 100`, redondeado a 1 decimal. Devuelve `0.0` si no se esperaba
    ninguna toma (sin horarios activos).

    Punto importante, y motivo de un bug real que hubo que arreglar:
    "esperadas" y "tomadas" tienen que salir siempre del mismo conjunto
    de horarios para cada día, o el porcentaje puede dispararse por
    encima del 100% (por ejemplo, si una medicación que se tomó siempre
    perfectamente se desactiva a mitad de la ventana) o quedarse corto
    con una medicación que empezó a mitad de camino. Por eso esta
    función recorre la ventana día a día: para cada día calcula qué
    horarios estaban realmente activos ESE día en concreto
    (`_horarios_activos`) y solo cuenta como "tomadas" los registros
    atados a esos mismos horarios de ese día.

    Un detalle que conviene tener claro si te preguntan en la defensa:
    `Medicacion.activa` es un interruptor del momento actual, no algo
    con fecha ("desactivada el día X") — el modelo de datos no guarda
    cuándo se desactivó. Así que una medicación que se desactiva a
    mitad de la ventana se trata como inactiva en TODA la ventana, no
    solo a partir de ese punto. Es la interpretación más razonable que
    se puede hacer con los datos que tenemos, pero es una simplificación
    consciente, no un descuido.
    """
    hasta = hasta or timezone.localdate()
    desde = hasta - timedelta(days=dias - 1)

    esperadas = 0
    tomadas = 0
    dia = desde
    while dia <= hasta:
        horario_ids = list(_horarios_activos(paciente, dia).values_list("id", flat=True))
        esperadas += len(horario_ids)
        if horario_ids:
            tomadas += RegistroToma.objects.filter(
                horario_id__in=horario_ids, fecha=dia, tomada=True
            ).count()
        dia += timedelta(days=1)

    if esperadas == 0:
        return 0.0
    return round(tomadas / esperadas * 100, 1)


def adherencia_ultimos_7_dias(paciente):
    """Porcentaje de adherencia de `paciente` en los últimos 7 días. Ver
    `_adherencia_en_periodo`."""
    return _adherencia_en_periodo(paciente, 7)


def adherencia_ultimo_mes(paciente):
    """Porcentaje de adherencia de `paciente` en los últimos 30 días.
    Mismo cálculo que `adherencia_ultimos_7_dias`, solo que con una
    ventana más larga (la usa el informe exportable). Ver
    `_adherencia_en_periodo`."""
    return _adherencia_en_periodo(paciente, 30)


def registrar_toma(horario, usuario, fecha=None):
    """Registra que la toma de `horario` se hizo en `fecha` (hoy, si no
    se indica otra), a nombre de `usuario`.

    Lanza `ValidationError` si ya existe un `RegistroToma` para ese
    `(horario, fecha)`, si la `fecha_fin` de la medicación ya pasó en
    esa `fecha`, o si la medicación está desactivada (`activa=False`).
    No comprueba si `usuario` tiene permiso para registrar tomas de
    este paciente — eso es responsabilidad de la vista que llama a esta
    función, no de este servicio.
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
        # Condición de carrera: otra petición ha creado la fila justo
        # entre que comprobamos que no existía y que intentamos crearla.
        # Con tráfico real (dos cuidadores registrando la misma toma a
        # la vez) esto puede pasar de verdad, así que lo cubrimos en vez
        # de confiar solo en el `.exists()` de arriba.
        raise ValidationError(
            "Ya existe un registro de toma para este horario en esta fecha."
        )


def adherencia_tendencia(paciente):
    """Compara la adherencia de los últimos 7 días con la de los 7 días
    anteriores a esos (días 8-14): "mejor", "igual" o "peor".

    Un margen de ±5 puntos cuenta como "igual" -- evita que una
    diferencia de un par de décimas, fruto del redondeo, se lea como una
    mejora o un empeoramiento real. Si en el periodo anterior no había
    ningún horario activo (por ejemplo, la medicación empezó hace menos
    de una semana), no hay con qué comparar: se devuelve "igual" en vez
    de inventar una tendencia a partir de un periodo vacío.
    """
    today = timezone.localdate()
    hace_una_semana = today - timedelta(days=7)

    hubo_horarios_en_periodo_anterior = any(
        _horarios_activos(paciente, hace_una_semana - timedelta(days=i)).exists()
        for i in range(7)
    )
    if not hubo_horarios_en_periodo_anterior:
        return "igual"

    actual = _adherencia_en_periodo(paciente, 7)
    anterior = _adherencia_en_periodo(paciente, 7, hasta=hace_una_semana)
    diferencia = actual - anterior
    if diferencia > 5:
        return "mejor"
    if diferencia < -5:
        return "peor"
    return "igual"


def _parse_fecha_segura(valor):
    """Como `parse_date`, pero nunca lanza: una fecha con el formato
    correcto (AAAA-MM-DD) pero imposible -- "2026-02-30" -- no devuelve
    `None` como un formato mal escrito, lanza `ValueError`. Aquí se
    trata exactamente igual que cualquier otra fecha inválida: se
    ignora en vez de tumbar la vista con un 500."""
    try:
        return parse_date(valor)
    except ValueError:
        return None


def filtrar_notas_por_fecha(queryset, desde=None, hasta=None):
    """Aplica un filtro opcional de rango de fechas sobre `creado_en` de
    un queryset de `Nota`. Una fecha mal formada o imposible se ignora
    (no se aplica ese límite); si el rango queda invertido (`desde` >
    `hasta`), Django simplemente no encuentra nada, sin lanzar ningún
    error."""
    if desde:
        parsed = _parse_fecha_segura(desde)
        if parsed:
            queryset = queryset.filter(creado_en__date__gte=parsed)
    if hasta:
        parsed = _parse_fecha_segura(hasta)
        if parsed:
            queryset = queryset.filter(creado_en__date__lte=parsed)
    return queryset
