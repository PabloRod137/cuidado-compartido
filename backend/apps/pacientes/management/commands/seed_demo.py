"""`python manage.py seed_demo` -- rellena la base de datos con datos de
demostración.

Esto es lo que cumple el requisito de la guía de "datos de ejemplo y
usuarios de prueba por rol": tiene que funcionar también contra el
despliegue público, para que quien lo revise pueda entrar directamente y
ver un hogar realista ya en marcha, sin tener que ir creando cosas a mano
primero.

Crea dos pacientes -- uno con `puede_autogestionarse=True` y otro con
`False` --, cada uno con un cuidador principal y uno secundario (la regla
de que la cuenta del paciente es siempre distinta de la de cualquier
cuidador: por eso aquí se crean primero los cuidadores, luego la cuenta
propia del paciente, y al final los enlaces de `RelacionCuidado` -- el
mismo orden que siguen `PacienteCreateView` y `PacienteCuidadoresView`).
Cada paciente recibe medicación y horarios realistas, una semana de
historial de tomas con algún hueco (una adherencia perfecta haría que la
demo pareciese de mentira), un par de notas y una cita próxima.

Es idempotente: cada fila se crea con `get_or_create` usando las mismas
claves naturales en cada ejecución, así que lanzar el comando dos veces
(por ejemplo, porque el script de despliegue lo vuelve a ejecutar) reutiliza
lo que ya existe en vez de fallar por una restricción de unicidad o
duplicar datos.
"""
import datetime

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.pacientes.models import Paciente, RelacionCuidado
from apps.seguimiento.models import Cita, Horario, Medicacion, Nota, RegistroToma

User = get_user_model()

# Una única contraseña de demo compartida por todas las cuentas de prueba.
# Se imprime en pantalla a propósito (no se oculta) porque el objetivo de
# estas cuentas es precisamente que cualquiera pueda entrar con ellas para
# revisar el proyecto -- no tiene sentido esconder la contraseña de unos
# datos que son de mentira.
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
            # La paciente autónoma a veces registra ella misma sus tomas.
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
        """Crea un paciente completo con sus dos cuidadores e historial.

        Sigue el mismo orden de creación que `PacienteCreateView` /
        `PacienteCuidadoresView`: primero los `User` de los cuidadores,
        luego el `User` propio del paciente (siempre distinto de los
        anteriores), después la fila de `Paciente`, y al final los
        enlaces de `RelacionCuidado`.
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

        # Una semana de historial (desde ayer hasta hace 7 días -- nunca
        # hoy, para que siempre quede al menos una toma pendiente que
        # mostrar en el panel). La adherencia no es perfecta a propósito:
        # cada 3 días, en horarios alternos, se marca como no tomada, así
        # la demo enseña huecos reales en vez de un historial de mentira.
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
