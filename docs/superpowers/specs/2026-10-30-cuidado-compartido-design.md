# Cuidado Compartido — Spec de diseño (PFM Full Stack)

Título de trabajo: **Cuidado Compartido** (pendiente de nombre definitivo).
Fecha: 2026-10-30.
Máster: Desarrollo Full Stack — CONQUER Blocks. PFM v2, oct-2026.

## 1. Problema que resuelve

En España más de 8 millones de personas ejercen de cuidadores familiares informales
(frente a solo 83.589 dados de alta formalmente en el convenio especial del Imserso a
julio de 2024), y cerca del 74-88% son mujeres. La sobrecarga de cuidado (>20h/semana)
se asocia en la literatura con depresión y burnout documentado clínicamente.

El caso típico no es un cuidador único: son 2-4 familiares que se turnan para cuidar a
una persona con una o varias enfermedades crónicas (hipertensión, diabetes, deterioro
cognitivo incipiente...). Hoy esa coordinación se hace con WhatsApp, llamadas y una
libreta en casa del paciente, lo que produce:

- Tomas de medicación duplicadas u olvidadas, porque nadie sabe si otro cuidador ya
  actuó.
- Carga mental concentrada en un "cuidador principal" mientras el resto cree que
  "ya está controlado".
- Pérdida de información clínica relevante antes de la cita médica.
- Conflicto familiar por falta de transparencia sobre quién hizo qué.

Herramientas genéricas (WhatsApp, Google Calendar) no lo resuelven: no hay estructura
de datos consultable, no hay permisos diferenciados, no hay informe para el médico.
Apps comerciales existentes (CareZone, Lotsa Helping Hands) están pensadas para el
mercado anglosajón y no encajan con el contexto español.

Fuentes: Imserso / Alicante Plaza, Moncloa (nov-2025), XXIV Dictamen del Observatorio
Estatal de la Dependencia.

## 2. Usuarios y roles

Tres roles, todos con cuenta (`User` de Django):

- **Cuidador principal** — puede haber más de uno por paciente (p. ej. varios
  hermanos comparten la responsabilidad plena). Da de alta al paciente, da de alta
  directamente a cuidadores secundarios, gestiona la autonomía del paciente, CRUD
  completo sobre los datos del paciente.
- **Cuidador secundario** — puede registrar tomas y notas, no puede invitar/retirar
  cuidadores ni cambiar la autonomía del paciente.
- **Paciente** — cuenta propia (OneToOne con `User`), con un flag de autonomía:
  - `puede_autogestionarse = True`: puede registrar sus propias tomas y notas, el
    resto es solo lectura.
  - `puede_autogestionarse = False`: solo lectura total. Solo el cuidador principal
    puede cambiar este flag, y el cambio queda registrado en el log de auditoría.

El permiso no se decide por "qué rol global tiene este usuario", sino por **qué
relación tiene este usuario con este paciente concreto** (ver `RelacionCuidado` más
abajo). Esto es lo que garantiza que un cuidador de un paciente no pueda ver ni tocar
los datos de otro paciente distinto, aunque también sea cuidador allí.

## 3. Modelo de datos

- **`Paciente`** — OneToOne con `User`. Campos: nombre, fecha_nacimiento, condiciones
  crónicas (texto libre), `puede_autogestionarse` (bool, default `False`), `activo`
  (bool, default `True` — para archivar cuando el cuidado termina, sin borrar nada).
- **`RelacionCuidado`** — FK a `User` (cuidador) y a `Paciente`. `rol` ∈ {`principal`,
  `secundario`}. `activo` (bool) en vez de borrar el registro cuando se revoca el
  acceso, para no perder la atribución de su historial pasado.
- **`Medicacion`** — FK a `Paciente`. Fármaco, dosis, `fecha_inicio`, `fecha_fin`
  (nullable — null = indefinida/crónica), `activa` (bool).
- **`Horario`** — FK a `Medicacion`. Una fila por cada hora del día en que toca
  tomarla (permite varias tomas diarias de un mismo fármaco).
- **`RegistroToma`** — FK a `Horario`, `fecha` (día concreto), `tomada` (bool),
  `fecha_hora_registro`, **`registrado_por`** (FK a `User`, `on_delete=PROTECT` —
  guarda si fue el propio paciente o qué cuidador). No se precrean filas: el panel
  calcula "qué tocaba hoy" a partir de `Horario` + fecha actual, y lo que no tiene
  `RegistroToma` es "pendiente". Evita depender de un scheduler/cron.
- **`Nota`** — FK a `Paciente` y autor (`on_delete=PROTECT`). Texto, fecha de
  creación. **Inmutable** (sin edición); baja lógica (`eliminada`) si hace falta
  retirarla, nunca borrado físico.
- **`Cita`** — FK a `Paciente`. Motivo, fecha/hora, lugar, quién acompaña.
- **`LogAuditoria`** — se genera solo, de solo lectura. Registra acciones sensibles:
  invitar/retirar cuidador, cambiar `puede_autogestionarse`. Quién, qué acción, sobre
  qué paciente, cuándo.

Reglas transversales:
- Nunca se borran cuentas de usuario; se desactivan (`is_active=False`).
- FK que referencian autoría de historial usan `PROTECT`, nunca `CASCADE`.
- Datos de salud = categoría especial (RGPD/LOPDGDD): minimizar datos, no compartir
  con terceros — se documenta explícitamente en la memoria (apartado 3.6).

## 4. Funcionalidades (8 — el máximo que marca la guía)

1. **Alta de paciente y cuidadores** — el principal crea el perfil del paciente y da
   de alta directamente a cuidadores secundarios (cuenta + contraseña provisional;
   sin flujo de invitación por email, para no depender de un SMTP el día de la
   defensa). Incluye poder archivar el paciente (`activo=False`) cuando el cuidado
   termina.
2. **Gestión de autonomía del paciente** — activar/desactivar
   `puede_autogestionarse`, solo el principal, visible en una pantalla de historial
   de auditoría (no una funcionalidad aparte, vive dentro de esta misma gestión).
3. **Gestión de medicación y horarios** — CRUD de `Medicacion` + `Horario`.
4. **Registro de tomas** — marcar una toma como hecha; quién puede hacerlo depende
   del rol y de la autonomía del paciente.
5. **Bitácora de notas** — inmutable, con baja lógica.
6. **Gestión de citas médicas** — alta y consulta.
7. **Panel del día (vista React)** — tomas pendientes de hoy, adherencia de los
   últimos 7 días (%), aviso si hay una cita en los próximos 7 días, notas
   recientes. Consume la API REST propia en producción.
8. **Informe exportable** — vista HTML "imprimible" (CSS `@media print`, sin
   dependencias nativas de generación de PDF en servidor) con adherencia del mes y
   notas relevantes, pensada para guardar como PDF desde el navegador o llevar a la
   consulta médica.

## 5. Matriz de permisos (resumen)

| Acción | Principal | Secundario | Paciente autónomo | Paciente no autónomo |
|---|---|---|---|---|
| Invitar/retirar cuidador | Sí | No | No | No |
| Cambiar autonomía del paciente | Sí | No | No | No |
| Archivar paciente | Sí | No | No | No |
| CRUD medicación/horarios | Sí | No | No | No |
| Registrar toma | Sí | Sí | Sí (la suya) | No |
| Añadir nota | Sí | Sí | Sí | No |
| CRUD citas médicas | Sí | Sí | No | No |
| Ver panel/datos del paciente | Sí | Sí | Sí (lo suyo) | Sí (lo suyo) |
| Ver historial de auditoría | Sí | No | No | No |

Aplicado siempre a nivel de API (permission classes de DRF comprobando
`RelacionCuidado` real), no solo ocultando botones en la interfaz.

## 6. Arquitectura técnica

- **Backend:** Python 3.12 + Django 5.2 LTS.
- **API:** Django REST Framework, con permission classes a medida sobre
  `RelacionCuidado`.
- **Base de datos:** PostgreSQL (local y producción; Docker Compose opcional en
  local, SQLite aceptable como fallback si Docker da fricción).
- **Frontend:** React (Vite), una única mini-app para `/panel/` — no una SPA con
  router. El build se integra en los estáticos de Django.
- **Autenticación:** sesión de Django (cookies httpOnly) + CSRF token también para
  las llamadas de React a la API (header `X-CSRFToken`).
- **Hashing:** Argon2 (`argon2-cffi`).
- **Secretos:** `django-environ`, `.env` fuera del repo, `.env.example` committeado.
- **Despliegue:** Render (Postgres gestionado con backups automáticos, HTTPS
  automático).
- **Estructura del repo:** monorepo con `backend/` (proyecto Django) y `frontend/`
  (código fuente React).

## 7. Checklist de seguridad (mapeado al apartado 3.6 de la guía)

- CSRF: middleware de Django + token explícito en peticiones de React.
- XSS: autoescape por defecto en plantillas y en React; nunca `|safe` ni
  `dangerouslySetInnerHTML` con contenido de usuario.
- Hashing: Argon2.
- Secretos: variables de entorno, nunca en el historial de git.
- HTTPS: forzado en producción (`SECURE_SSL_REDIRECT`, `SESSION_COOKIE_SECURE`,
  `CSRF_COOKIE_SECURE`).
- Permisos a nivel de objeto, no solo de interfaz.
- `DEBUG=False` en producción, `ALLOWED_HOSTS` configurado.
- Dependencias: `pip-audit` antes de entregar, documentado en la memoria.
- Copias de seguridad: backup gestionado de la plataforma de despliegue, no
  construido a medida.

## 8. Testing (enfocado)

1. **Permisos** (prioridad máxima): un cuidador secundario no puede invitar/retirar
   cuidadores ni cambiar la autonomía; un paciente sin autonomía no puede registrar
   tomas ni notas; un cuidador de un paciente no ve ni toca los datos de otro
   paciente.
2. **Lógica de negocio**: cálculo correcto de "tomas pendientes de hoy" y de la
   adherencia de los últimos 7 días.
3. **API**: los endpoints que consume el panel React devuelven lo esperado y
   respetan los permisos.

## 9. Limitaciones conscientes (para la memoria, apartado de limitaciones)

- No hay notificaciones push ni email si se olvida una toma — requeriría un worker
  en segundo plano (Celery + broker) sin beneficio claro para el alcance de un PFM.
  El panel es "pull", no "push".
- El informe exportable es una vista HTML imprimible, no un PDF generado en
  servidor — decisión consciente para evitar dependencias nativas frágiles en el
  despliegue (WeasyPrint). Generación real de PDF con `reportlab` (sin
  dependencias de sistema) queda como posible mejora futura.
- Sin flujo de invitación por email para cuidadores secundarios — alta directa por
  el principal, para no depender de un SMTP configurado correctamente el día de la
  defensa.

## 10. Datos de prueba necesarios (para el despliegue y la defensa)

La guía exige usuarios de prueba por rol funcionando en la URL pública. Con 3 roles
se necesitan fixtures con, como mínimo: un paciente autónomo y uno no autónomo, cada
uno con cuidador principal y secundario, e historial realista ya cargado (medicación,
tomas de los últimos días, notas, una cita próxima) para que la demo no arranque
vacía.

## 11. Mapeo a los requisitos de la guía oficial

- Backend Django con modelos relacionados, migraciones, autenticación con ≥2 roles,
  persistencia: cubierto (3 roles, 8 entidades).
- Vista React consumiendo API propia en la URL pública: cubierto (panel del día).
- Seguridad e integridad de datos (apartado 3.6): cubierto explícitamente en la
  sección 7 de este documento.
- 4-8 funcionalidades: exactamente 8.
- Autoría intelectual (definición del problema, modelo de datos, decisiones de
  arquitectura): elaborado en este documento, de forma que se pueda defender punto
  por punto.
