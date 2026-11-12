from datetime import date, timedelta

import pytest
from django.core.exceptions import ValidationError
from django.utils import timezone

from apps.pacientes.tests.factories import UserFactory
from apps.seguimiento.models import RegistroToma
from apps.seguimiento.services import (
    adherencia_tendencia,
    adherencia_ultimo_mes,
    adherencia_ultimos_7_dias,
    registrar_toma,
    tomas_pendientes_hoy,
)
from apps.seguimiento.tests.factories import HorarioFactory, MedicacionFactory


@pytest.mark.django_db
def test_tomas_pendientes_hoy_excludes_medicacion_vencida():
    medicacion_vencida = MedicacionFactory(fecha_fin=date.today() - timedelta(days=1))
    HorarioFactory(medicacion=medicacion_vencida, hora="08:00")
    assert tomas_pendientes_hoy(medicacion_vencida.paciente) == []


@pytest.mark.django_db
def test_tomas_pendientes_hoy_excludes_already_registered():
    horario = HorarioFactory()
    registrar_toma(horario, usuario=UserFactory())
    assert tomas_pendientes_hoy(horario.medicacion.paciente) == []


@pytest.mark.django_db
def test_tomas_pendientes_hoy_includes_active_unregistered_horario():
    horario = HorarioFactory(hora="09:00")
    horario.refresh_from_db()
    pendientes = tomas_pendientes_hoy(horario.medicacion.paciente)
    assert pendientes == [
        {
            "horario_id": horario.id,
            "farmaco": horario.medicacion.farmaco,
            "hora": horario.hora,
        }
    ]


@pytest.mark.django_db
def test_tomas_pendientes_hoy_excludes_medicacion_not_yet_started():
    medicacion_futura = MedicacionFactory(
        fecha_inicio=date.today() + timedelta(days=1)
    )
    HorarioFactory(medicacion=medicacion_futura)
    assert tomas_pendientes_hoy(medicacion_futura.paciente) == []


@pytest.mark.django_db
def test_tomas_pendientes_hoy_excludes_medicacion_inactiva():
    medicacion_inactiva = MedicacionFactory(activa=False)
    HorarioFactory(medicacion=medicacion_inactiva)
    assert tomas_pendientes_hoy(medicacion_inactiva.paciente) == []


@pytest.mark.django_db
def test_adherencia_ultimos_7_dias_computes_percentage():
    # 1 horario diario, 7 días esperados, 5 registradas -> 71.4
    today = timezone.localdate()
    horario = HorarioFactory(
        medicacion__fecha_inicio=today - timedelta(days=30)
    )
    for i in range(5):
        RegistroToma.objects.create(
            horario=horario,
            fecha=today - timedelta(days=i),
            registrado_por=UserFactory(),
        )
    assert adherencia_ultimos_7_dias(horario.medicacion.paciente) == 71.4


@pytest.mark.django_db
def test_adherencia_ultimos_7_dias_is_zero_when_nothing_expected():
    paciente = MedicacionFactory(activa=False).paciente
    assert adherencia_ultimos_7_dias(paciente) == 0.0


@pytest.mark.django_db
def test_adherencia_ultimo_mes_computes_percentage():
    # 1 horario diario, 30 días esperados, 20 registradas -> 66.7
    today = timezone.localdate()
    horario = HorarioFactory(
        medicacion__fecha_inicio=today - timedelta(days=60)
    )
    for i in range(20):
        RegistroToma.objects.create(
            horario=horario,
            fecha=today - timedelta(days=i),
            registrado_por=UserFactory(),
        )
    assert adherencia_ultimo_mes(horario.medicacion.paciente) == 66.7


@pytest.mark.django_db
def test_adherencia_ultimo_mes_is_zero_when_nothing_expected():
    paciente = MedicacionFactory(activa=False).paciente
    assert adherencia_ultimo_mes(paciente) == 0.0


@pytest.mark.django_db
def test_adherencia_not_over_100_when_other_medicacion_deactivated():
    """Foco de revisión (finding 4): la implementación antigua contaba
    "esperadas" solo a partir de los horarios activos EN ESTE MOMENTO,
    pero contaba "tomadas" a partir de las filas de `RegistroToma` de
    TODOS los horarios, incluyendo los de una medicación que luego se
    desactivó. Dos medicaciones, tomadas perfectamente todos los días del
    periodo; desactivar una de ellas no debe hacer que el porcentaje se
    pase de 100%."""
    today = timezone.localdate()
    horario_a = HorarioFactory(medicacion__fecha_inicio=today - timedelta(days=30))
    paciente = horario_a.medicacion.paciente
    horario_b = HorarioFactory(
        medicacion__paciente=paciente,
        medicacion__fecha_inicio=today - timedelta(days=30),
    )
    for i in range(7):
        dia = today - timedelta(days=i)
        RegistroToma.objects.create(horario=horario_a, fecha=dia, registrado_por=UserFactory())
        RegistroToma.objects.create(horario=horario_b, fecha=dia, registrado_por=UserFactory())

    horario_b.medicacion.activa = False
    horario_b.medicacion.save(update_fields=["activa"])

    resultado = adherencia_ultimos_7_dias(paciente)
    assert resultado <= 100.0
    assert resultado == 100.0


@pytest.mark.django_db
def test_adherencia_counts_only_days_medicacion_was_actually_active():
    """Foco de revisión (finding 4): una medicación que empezó a mitad
    del periodo solo debe contar los días en los que de verdad tocaba
    tomarla. La implementación antigua multiplicaba el número de
    horarios activos en este momento por la duración COMPLETA del
    periodo, sin importar cuándo había empezado la medicación, lo que
    hacía que saliera una adherencia más baja de la real para una
    medicación que empezó a mitad del periodo."""
    today = timezone.localdate()
    horario = HorarioFactory(medicacion__fecha_inicio=today - timedelta(days=3))
    paciente = horario.medicacion.paciente
    # Solo toca (y se toma) hoy, hoy-1, hoy-2 y hoy-3 -- 4 días, no el
    # periodo completo de 7 días.
    for i in range(4):
        RegistroToma.objects.create(
            horario=horario, fecha=today - timedelta(days=i), registrado_por=UserFactory()
        )
    assert adherencia_ultimos_7_dias(paciente) == 100.0


@pytest.mark.django_db
def test_tendencia_mejor_cuando_sube_mas_de_5_puntos():
    today = timezone.localdate()
    horario = HorarioFactory(medicacion__fecha_inicio=today - timedelta(days=20))
    paciente = horario.medicacion.paciente
    # Semana pasada (dias 8-14): nada tomado. Esta semana: todo tomado.
    for i in range(7):
        RegistroToma.objects.create(
            horario=horario, fecha=today - timedelta(days=i), registrado_por=UserFactory()
        )
    assert adherencia_tendencia(paciente) == "mejor"


@pytest.mark.django_db
def test_tendencia_peor_cuando_baja_mas_de_5_puntos():
    today = timezone.localdate()
    horario = HorarioFactory(medicacion__fecha_inicio=today - timedelta(days=20))
    paciente = horario.medicacion.paciente
    # Semana pasada (dias 8-14): todo tomado. Esta semana: nada tomado.
    for i in range(7, 14):
        RegistroToma.objects.create(
            horario=horario, fecha=today - timedelta(days=i), registrado_por=UserFactory()
        )
    assert adherencia_tendencia(paciente) == "peor"


@pytest.mark.django_db
def test_tendencia_igual_dentro_del_margen_de_5_puntos():
    today = timezone.localdate()
    horario = HorarioFactory(medicacion__fecha_inicio=today - timedelta(days=20))
    paciente = horario.medicacion.paciente
    # Las dos semanas con el 100% de adherencia -- diferencia 0.
    for i in range(14):
        RegistroToma.objects.create(
            horario=horario, fecha=today - timedelta(days=i), registrado_por=UserFactory()
        )
    assert adherencia_tendencia(paciente) == "igual"


@pytest.mark.django_db
def test_tendencia_igual_sin_horarios_en_el_periodo_anterior():
    today = timezone.localdate()
    # La medicacion empezo hace solo 3 dias: el periodo anterior
    # (dias 8-14) no tiene ningun horario activo, asi que no hay nada
    # con que comparar -- se trata como "igual", no como una mejora
    # artificial.
    horario = HorarioFactory(medicacion__fecha_inicio=today - timedelta(days=3))
    paciente = horario.medicacion.paciente
    for i in range(4):
        RegistroToma.objects.create(
            horario=horario, fecha=today - timedelta(days=i), registrado_por=UserFactory()
        )
    assert adherencia_tendencia(paciente) == "igual"


@pytest.mark.django_db
def test_registrar_toma_creates_registro_for_today_by_default():
    horario = HorarioFactory()
    usuario = UserFactory()
    registro = registrar_toma(horario, usuario=usuario)
    assert registro.horario == horario
    assert registro.fecha == timezone.localdate()
    assert registro.registrado_por == usuario
    assert registro.tomada is True


@pytest.mark.django_db
def test_registrar_toma_rejects_duplicate_for_same_day():
    horario = HorarioFactory()
    registrar_toma(horario, usuario=UserFactory())
    with pytest.raises(ValidationError):
        registrar_toma(horario, usuario=UserFactory())


@pytest.mark.django_db
def test_registrar_toma_rejects_when_medicacion_vencida():
    medicacion_vencida = MedicacionFactory(
        fecha_inicio=date.today() - timedelta(days=10),
        fecha_fin=date.today() - timedelta(days=1),
    )
    horario = HorarioFactory(medicacion=medicacion_vencida)
    with pytest.raises(ValidationError):
        registrar_toma(horario, usuario=UserFactory())


@pytest.mark.django_db
def test_registrar_toma_rejects_when_medicacion_inactiva():
    # fecha_fin es None (el valor por defecto de la factory -- indefinida),
    # así que el único responsable de que esto se rechace puede ser la
    # comprobación de `activa`.
    medicacion_inactiva = MedicacionFactory(activa=False)
    horario = HorarioFactory(medicacion=medicacion_inactiva)
    with pytest.raises(ValidationError):
        registrar_toma(horario, usuario=UserFactory())
