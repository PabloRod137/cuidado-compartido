# Cuidado Compartido

Aplicación web para que varios cuidadores (hijos, familiares, allegados) coordinen el
cuidado de una persona mayor o dependiente sin perder información entre un grupo de
WhatsApp y una libreta en papel: medicación y horarios, registro de tomas, notas
compartidas y citas médicas, todo en un solo sitio.

Proyecto Final del Máster en Desarrollo Full Stack (CONQUER Blocks). Backend en
Django + Django REST Framework, panel del día construido en React y servido como
estático por el propio Django.

![Mis pacientes](docs/screenshots/mis-pacientes.jpg)

## El problema que resuelve

En España hay más de 8 millones de personas cuidando a un familiar, la mayoría sin
ningún tipo de apoyo estructurado. Lo habitual es coordinarse con un grupo de
WhatsApp y una libreta física: no hay forma de saber si alguien ya dio una
medicación, de ver cuánto se está cumpliendo el tratamiento, ni de compartir con el
médico un historial fiable. Cuidado Compartido pone estructura a eso, con un detalle
importante: **quién puede hacer qué depende de la relación real que tiene con cada
paciente**, no de si tiene o no la contraseña del grupo.

## Características principales

- **Varios cuidadores por paciente**, con roles diferenciados: principal (puede
  invitar a otros, archivar, cambiar permisos) y secundario (puede registrar tomas,
  notas y citas, pero no gestionar el acceso de otros).
- **El propio paciente puede tener cuenta**, con un interruptor de autonomía: si está
  activado, puede registrar sus propias tomas y notas; si no, todo queda en manos de
  sus cuidadores. Pensado para el caso real de un deterioro cognitivo progresivo.
- **Panel del día** (la vista en React): tomas pendientes de hoy, adherencia de los
  últimos 7 días, próxima cita y notas recientes, de un vistazo.
- **Registro de auditoría**: cada acción sensible (invitar a un cuidador, cambiar la
  autonomía del paciente, revocar un acceso) queda guardada con quién y cuándo, de
  forma que nadie puede alterar los permisos sin dejar rastro.
- **Informe exportable**: una vista en HTML imprimible con la adherencia del último
  mes y las notas recientes, para llevar impresa a la consulta médica.

![Panel del día](docs/screenshots/panel.jpg)

## Tecnologías

| Capa | Tecnología |
| --- | --- |
| Backend | Python 3.12, Django 5.2 LTS, Django REST Framework |
| Base de datos | PostgreSQL (SQLite como alternativa local, ver más abajo) |
| Autenticación | Sesión de Django + CSRF, contraseñas con Argon2 |
| Frontend | React 19 + Vite, consumiendo la API propia |
| Despliegue | Gunicorn + Whitenoise, pensado para un VPS o plataforma cloud |

## Instalación local

### Requisitos

- Python 3.12+ (ver `backend/.python-version`)
- PostgreSQL (o SQLite para desarrollo rápido, ver más abajo)
- Node.js + npm, para construir el panel React

### 1. Backend

```bash
cd backend
python -m venv .venv

# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
pip install -r requirements-dev.txt  # para desarrollo: pytest, factory_boy...
```

Copia `backend/.env.example` a `backend/.env`:

```bash
cp .env.example .env
```

Genera un `SECRET_KEY` propio (nunca reutilices el valor de ejemplo):

```bash
python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
```

Edita `.env` con tu `SECRET_KEY` y tu `DATABASE_URL`. Para probar rápido sin montar
un Postgres local, SQLite funciona igual de bien (es lo que usa este proyecto en
desarrollo):

```
DATABASE_URL=sqlite:///db.sqlite3
```

### 2. Frontend (panel del día)

```bash
cd frontend
npm install
npm run build
```

`npm run build` genera `frontend/dist/`, que Django sirve como estático
(`STATICFILES_DIRS` en `backend/config/settings/base.py` apunta ahí). Hay que
reconstruirlo cada vez que cambie el código de `frontend/src/`.

Para desarrollar el panel con recarga en caliente, en otra terminal:

```bash
cd frontend
npm run dev
```

### 3. Migraciones y datos de ejemplo

Desde `backend/` (con el entorno virtual activado):

```bash
python manage.py migrate
python manage.py seed_demo
```

`seed_demo` crea datos de demo listos para usar: dos pacientes (uno con autogestión
activada y otro sin ella), cada uno con un cuidador principal y un cuidador
secundario (cuentas siempre separadas de la del paciente), medicación y horarios
realistas, una semana de historial de tomas con algunos huecos (para que la
adherencia no salga al 100%), un par de notas y una cita próxima. El comando es
idempotente: se puede ejecutar varias veces sin fallar ni duplicar datos.

El comando imprime en la terminal los usuarios y la contraseña de prueba de cada
cuenta creada:

```
Usuarios de prueba (username / password / rol):
  - username: rosa_paciente       password: CuidadoDemo2026!  rol: paciente
  - username: ana_cuidadora       password: CuidadoDemo2026!  rol: cuidador principal
  - username: carlos_cuidador     password: CuidadoDemo2026!  rol: cuidador secundario
  ...
```

### 4. Levantar el servidor

```bash
python manage.py runserver
```

Y entra en `http://localhost:8000/accounts/login/` con cualquiera de los usuarios de
prueba. Para servir los estáticos igual que en producción (por ejemplo, para probar
el panel React ya empaquetado), ejecuta antes `python manage.py collectstatic`.

## Tests

Backend (desde `backend/`, con el entorno virtual activado):

```bash
pytest
```

Frontend (desde `frontend/`):

```bash
npm test
```

## Variables de entorno

Definidas en `backend/.env` (ver `backend/.env.example`):

| Variable | Descripción |
| --- | --- |
| `SECRET_KEY` | Clave criptográfica de Django. Genera una propia (ver arriba); nunca reutilices la de ejemplo ni la subas al repositorio. |
| `DATABASE_URL` | Cadena de conexión a la base de datos, formato `django-environ`: `postgres://USUARIO:PASSWORD@HOST:PUERTO/NOMBRE` (o `sqlite:///db.sqlite3` para desarrollo local). |
| `DEBUG` | `"True"` o `"False"`. Debe ser `"False"` fuera de desarrollo local. |
| `DJANGO_ENV` | `"dev"` o `"prod"`. Selecciona `config.settings.dev` o `config.settings.prod`. En producción, `prod.py` fuerza `DEBUG=False` y activa `SECURE_SSL_REDIRECT`, `SESSION_COOKIE_SECURE` y `CSRF_COOKIE_SECURE`. |
| `ALLOWED_HOSTS` | Lista separada por comas de hosts permitidos, p. ej. `example.com,www.example.com`. Obligatoria en `prod` (sin valor por defecto). |

## Despliegue / URL pública

URL pública de la aplicación desplegada: _pendiente_.

## Estructura del proyecto

```
backend/
  apps/
    pacientes/     pacientes, relaciones de cuidado (principal/secundario) y
                    auditoría de acciones sensibles
    seguimiento/    medicación, horarios, registro de tomas, notas y citas
    panel/          panel del día (API + vista imprimible de informe) que
                    consume el frontend React
  config/           settings, urls y wsgi del proyecto Django
frontend/           aplicación React del panel del día, construida con Vite
docs/
  specs/            documento de diseño original del proyecto
  plans/            plan de implementación paso a paso
```

## Sobre el proyecto

Desarrollado como Proyecto Final del Máster en Desarrollo Full Stack de CONQUER
Blocks. El diseño, las decisiones de arquitectura y la autoría intelectual del
proyecto son de su autor; se ha usado asistencia de IA como apoyo para programar,
depurar y documentar, tal y como se detalla en la memoria del proyecto.
