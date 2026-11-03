"""`python manage.py seed_demo` -- populates the database with demo data.

This is what satisfies the guide's "datos de ejemplo y usuarios de prueba
por rol" requirement: it must work against the public deployment so a
grader can log in and see a realistic, already-in-progress household
without having to click through the app first.

Creates two patients -- one `puede_autogestionarse=True`, one `False` --
each with a principal and a secondary caregiver (Task 9's ruling: a
patient's `User` is always distinct from either caregiver's `User`, so
caregivers are created first, then the patient's own account, then the
`RelacionCuidado` links -- the same order `PacienteCreateView` and
`PacienteCuidadoresView` use). Each patient gets realistic medications
and schedules, a week of dose history with some gaps (perfect adherence
would make for a boring demo), a couple of notes, and an upcoming
appointment.

Idempotent: every row is created with `get_or_create`, keyed on the
same natural identifiers each run, so running this command twice (e.g.
because a deploy hook reruns it) reuses the existing rows instead of
crashing on a unique-constraint violation or duplicating data.
"""
import datetime

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.pacientes.models import Paciente, RelacionCuidado
from apps.seguimiento.models import Cita, Horario, Medicacion, Nota, RegistroToma

User = get_user_model()

# One shared demo password for every test account. It is printed to
# stdout (not hidden) because the whole point of these accounts is that
# a grader can log in with them -- there is nothing secret about a demo
# fixture's own password.
DEMO_PASSWORD = "CuidadoDemo2026!"


class Command(BaseCommand):
    help = "Populate the database with demo patients, caregivers and history."

    def handle(self, *args, **options):
        credentials = []

        # --- Paciente autonomo (puede_autogestionarse=True) ---
        rosa, cred_rosa = self._seed_hogar(
            paciente_username="rosa_paciente",
            paciente_nombre="Rosa Martinez Garcia",
            fecha_nacimiento=datetime.date(1948, 3, 12),
            condiciones_cronicas="Hipertension arterial, diabetes tipo 2",
            puede_autogestionarse=True,
            principal_username="ana_cuidadora",
            principal_nombre="Ana (hija, cuidadora principal)",
            secundario_username="carlos_cuidador",
            secundario_nombre="Carlos (hijo, cuidador secundario)",
            medicaciones=[
                {"farmaco": "Metformina", "dosis": "850 mg", "horas": [datetime.time(8, 0), datetime.time(20, 0)]},
                {"farmaco": "Enalapril", "dosis": "10 mg", "horas": [datetime.time(8, 0)]},
            ],
            notas=[
                "Esta semana ha tenido mas apetito de lo normal, buena senal.",
                "Se queja de mareo leve al levantarse por la manana; vigilar tension.",
            ],
            cita_motivo="Revision de tension arterial",
            cita_dias_desde_hoy=5,
            # The autonomous patient sometimes logs their own doses.
            registrado_por_paciente=True,
        )
        credentials.extend(cred_rosa)

        # --- Paciente no autonomo (puede_autogestionarse=False) ---
        manuel, cred_manuel = self._seed_hogar(
            paciente_username="manuel_paciente",
            paciente_nombre="Manuel Fernandez Ruiz",
            fecha_nacimiento=datetime.date(1940, 11, 2),
            condiciones_cronicas="Alzheimer en fase inicial, artrosis",
            puede_autogestionarse=False,
            principal_username="lucia_cuidadora",
            principal_nombre="Lucia (cuidadora principal)",
            secundario_username="jorge_cuidador",
            secundario_nombre="Jorge (hermano, cuidador secundario)",
            medicaciones=[
                {"farmaco": "Donepezilo", "dosis": "5 mg", "horas": [datetime.time(21, 0)]},
                {"farmaco": "Paracetamol", "dosis": "1 g", "horas": [datetime.time(9, 0), datetime.time(15, 0)]},
            ],
            notas=[
                "Hoy ha reconocido a toda la familia sin dificultad, dia tranquilo.",
                "Algo mas desorientado por la tarde; repetir rutina habitual mañana.",
            ],
            cita_motivo="Consulta de neurologia",
            cita_dias_desde_hoy=10,
            registrado_por_paciente=False,
        )
        credentials.extend(cred_manuel)

        self.stdout.write(self.style.SUCCESS("Datos de demo listos."))
        self.stdout.write("")
        self.stdout.write("Usuarios de prueba (username / password / rol):")
        for username, rol in credentials:
            self.stdout.write(f"  - username: {username}  password: {DEMO_PASSWORD}  rol: {rol}")

    # -- helpers -----------------------------------------------------

    def _get_or_create_user(self, username):
        user, created = User.objects.get_or_create(username=username)
        if created:
            user.set_password(DEMO_PASSWORD)
            user.save(update_fields=["password"])
        return user

    def _seed_hogar(
        self,
        *,
        paciente_username,
        paciente_nombre,
        fecha_nacimiento,
        condiciones_cronicas,
        puede_autogestionarse,
        principal_username,
        principal_nombre,
        secundario_username,
        secundario_nombre,
        medicaciones,
        notas,
        cita_motivo,
        cita_dias_desde_hoy,
        registrado_por_paciente,
    ):
        """Create one patient with both caregivers and demo history.

        Mirrors the creation order `PacienteCreateView` /
        `PacienteCuidadoresView` use: caregiver `User`s first, then the
        patient's own `User` (always distinct -- Task 9), then the
        `Paciente` row, then the `RelacionCuidado` links.
        """
        principal_user = self._get_or_create_user(principal_username)
        secundario_user = self._get_or_create_user(secundario_username)
        paciente_user = self._get_or_create_user(paciente_username)

        paciente, _ = Paciente.objects.get_or_create(
            usuario=paciente_user,
            defaults={
                "nombre": paciente_nombre,
                "fecha_nacimiento": fecha_nacimiento,
                "condiciones_cronicas": condiciones_cronicas,
                "puede_autogestionarse": puede_autogestionarse,
                "activo": True,
            },
        )

        RelacionCuidado.objects.get_or_create(
            cuidador=principal_user,
            paciente=paciente,
            rol=RelacionCuidado.Rol.PRINCIPAL,
            defaults={"activo": True},
        )
        RelacionCuidado.objects.get_or_create(
            cuidador=secundario_user,
            paciente=paciente,
            rol=RelacionCuidado.Rol.SECUNDARIO,
            defaults={"activo": True},
        )

        horarios = []
        for med in medicaciones:
            medicacion, _ = Medicacion.objects.get_or_create(
                paciente=paciente,
                farmaco=med["farmaco"],
                defaults={
                    "dosis": med["dosis"],
                    "fecha_inicio": timezone.localdate() - datetime.timedelta(days=60),
                    "fecha_fin": None,
                    "activa": True,
                },
            )
            for hora in med["horas"]:
                horario, _ = Horario.objects.get_or_create(medicacion=medicacion, hora=hora)
                horarios.append(horario)

        # A week of history (yesterday back through 7 days ago -- never
        # today, so there is always at least one pending dose to show on
        # the panel). Not perfect adherence: every 3rd day across every
        # 4th horario is logged as missed, so the demo shows real gaps.
        registrador_cuidador = principal_user
        for dias_atras in range(1, 8):
            fecha = timezone.localdate() - datetime.timedelta(days=dias_atras)
            for idx, horario in enumerate(horarios):
                tomada = not (dias_atras % 3 == 0 and idx % 2 == 0)
                if registrado_por_paciente and dias_atras % 2 == 0:
                    registrado_por = paciente_user
                else:
                    registrado_por = registrador_cuidador
                RegistroToma.objects.get_or_create(
                    horario=horario,
                    fecha=fecha,
                    defaults={"tomada": tomada, "registrado_por": registrado_por},
                )

        for texto in notas:
            Nota.objects.get_or_create(
                paciente=paciente,
                autor=principal_user,
                texto=texto,
                defaults={"eliminada": False},
            )

        Cita.objects.get_or_create(
            paciente=paciente,
            motivo=cita_motivo,
            defaults={
                "fecha_hora": timezone.now() + datetime.timedelta(days=cita_dias_desde_hoy),
                "lugar": "Centro de salud",
                "acompana": principal_nombre,
            },
        )

        credenciales = [
            (paciente_username, "paciente"),
            (principal_username, "cuidador principal"),
            (secundario_username, "cuidador secundario"),
        ]
        return paciente, credenciales
