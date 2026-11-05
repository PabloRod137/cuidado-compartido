"""Tests para el comando de gestión `seed_demo`.

Este comando es el que cubre el requisito de la guía de "datos de
ejemplo y usuarios de prueba por rol": tiene que poder ejecutarse sin
problemas contra una base de datos vacía (por ejemplo, justo después de
un `migrate` en un despliegue nuevo) y producir datos lo bastante
realistas como para hacer una demo de verdad de la app.
"""
import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command

from apps.pacientes.models import Paciente, RelacionCuidado
from apps.seguimiento.models import Cita, Horario, Medicacion, Nota, RegistroToma

User = get_user_model()

pytestmark = pytest.mark.django_db


def test_seed_demo_creates_both_autonomy_variants():
    call_command("seed_demo")
    assert Paciente.objects.filter(puede_autogestionarse=True).exists()
    assert Paciente.objects.filter(puede_autogestionarse=False).exists()


def test_seed_demo_gives_every_paciente_a_principal_and_secondary_cuidador():
    call_command("seed_demo")
    for paciente in Paciente.objects.all():
        relaciones = RelacionCuidado.objects.filter(paciente=paciente, activo=True)
        assert relaciones.filter(rol=RelacionCuidado.Rol.PRINCIPAL).exists()
        assert relaciones.filter(rol=RelacionCuidado.Rol.SECUNDARIO).exists()
        # Según lo decidido en la Tarea 9: la cuenta propia del paciente
        # siempre está separada de la cuenta de cualquiera de sus
        # cuidadores.
        cuidador_ids = set(relaciones.values_list("cuidador_id", flat=True))
        assert paciente.usuario_id not in cuidador_ids


def test_seed_demo_creates_realistic_medication_and_history():
    call_command("seed_demo")
    assert Medicacion.objects.exists()
    assert Horario.objects.exists()
    # Una semana de historial, con algunos huecos (adherencia no
    # perfecta) -- una demo donde todas las tomas se hicieran a tiempo
    # no demostraría nada.
    assert RegistroToma.objects.count() > 0
    assert RegistroToma.objects.filter(tomada=False).exists()
    assert RegistroToma.objects.filter(tomada=True).exists()


def test_seed_demo_creates_notas_and_upcoming_cita():
    call_command("seed_demo")
    assert Nota.objects.count() >= 2
    from django.utils import timezone

    assert Cita.objects.filter(fecha_hora__gte=timezone.now()).exists()


def test_seed_demo_does_not_crash_on_fresh_empty_database(capsys):
    """Volver a ejecutarlo contra la misma base de datos (ya con datos)
    no tiene que petar -- no pasa nada si crea una segunda ronda de
    datos de demo, pero no puede lanzar un error (por ejemplo, por
    chocar con una restricción de unicidad)."""
    call_command("seed_demo")
    call_command("seed_demo")


def test_seed_demo_prints_credentials(capsys):
    call_command("seed_demo")
    output = capsys.readouterr().out
    assert "username" in output.lower() or "usuario" in output.lower()
    assert "password" in output.lower() or "contrase" in output.lower()
