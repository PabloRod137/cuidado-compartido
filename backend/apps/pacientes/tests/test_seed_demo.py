"""Tests for the `seed_demo` management command.

This command is what satisfies the guide's "datos de ejemplo y usuarios de
prueba por rol" requirement: it must be safe to run against an empty
database (e.g. right after `migrate` on a fresh deploy) and produce data
realistic enough to actually demo the app.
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
        # Task 9's ruling: the patient's own account is always separate
        # from either caregiver's account.
        cuidador_ids = set(relaciones.values_list("cuidador_id", flat=True))
        assert paciente.usuario_id not in cuidador_ids


def test_seed_demo_creates_realistic_medication_and_history():
    call_command("seed_demo")
    assert Medicacion.objects.exists()
    assert Horario.objects.exists()
    # A week of history, with some gaps (not perfect adherence) -- a
    # demo where every dose was taken on time proves nothing.
    assert RegistroToma.objects.count() > 0
    assert RegistroToma.objects.filter(tomada=False).exists()
    assert RegistroToma.objects.filter(tomada=True).exists()


def test_seed_demo_creates_notas_and_upcoming_cita():
    call_command("seed_demo")
    assert Nota.objects.count() >= 2
    from django.utils import timezone

    assert Cita.objects.filter(fecha_hora__gte=timezone.now()).exists()


def test_seed_demo_does_not_crash_on_fresh_empty_database(capsys):
    """Re-running against the same (now populated) database must not
    crash -- it is fine for it to create a second round of demo data, but
    it must not raise (e.g. on a stray unique constraint)."""
    call_command("seed_demo")
    call_command("seed_demo")


def test_seed_demo_prints_credentials(capsys):
    call_command("seed_demo")
    output = capsys.readouterr().out
    assert "username" in output.lower() or "usuario" in output.lower()
    assert "password" in output.lower() or "contrase" in output.lower()
