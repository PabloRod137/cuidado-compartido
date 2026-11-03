# Cuidado Compartido

Aplicacion web para que varios cuidadores (familiares, allegados) coordinen
el cuidado de una persona dependiente: medicacion y horarios, registro de
tomas, notas y citas. Backend en Django + Django REST Framework, panel del
dia construido en React y servido como estaticos por Django.

## Instalacion local

### Requisitos

- Python 3.12+ (ver `backend/.python-version`)
- PostgreSQL (o cualquier base de datos soportada por la URL de
  `DATABASE_URL`, ver mas abajo)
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
# para desarrollo (incluye pytest, factory_boy, etc.)
pip install -r requirements-dev.txt
```

Copia `backend/.env.example` a `backend/.env` y completa los valores:

```bash
cp .env.example .env
```

Genera un `SECRET_KEY` nuevo (no reutilices el valor de ejemplo):

```bash
python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
```

Edita `.env` con tu `SECRET_KEY`, la `DATABASE_URL` de tu Postgres local y
deja `DJANGO_ENV=dev` (ver "Variables de entorno" mas abajo).

### 2. Frontend (panel del dia)

```bash
cd frontend
npm install
npm run build
```

`npm run build` genera `frontend/dist/`, que Django sirve como estatico
(`STATICFILES_DIRS` en `backend/config/settings/base.py` apunta ahi). Hay
que reconstruirlo cada vez que cambie el codigo de `frontend/src/`.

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

`seed_demo` crea datos de demo listos para usar: dos pacientes (uno con
autogestion activada y otro sin ella), cada uno con un cuidador principal y
un cuidador secundario (cuentas separadas, nunca la misma que la del
paciente), medicacion y horarios realistas, una semana de historial de
tomas con algunos huecos (para que la adherencia no salga al 100%), un par
de notas y una cita proxima. El comando es idempotente: puede ejecutarse
varias veces sin fallar ni duplicar los datos.

El comando imprime en la terminal los usuarios y la contraseña de prueba
de cada cuenta creada (paciente, cuidador principal, cuidador secundario),
por ejemplo:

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

Para servir los estaticos igual que en produccion (p. ej. para probar el
panel React empaquetado), ejecuta antes `python manage.py collectstatic`.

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

| Variable | Descripcion |
| --- | --- |
| `SECRET_KEY` | Clave criptografica de Django. Genera una propia (ver arriba); nunca reutilices la de ejemplo ni la subas al repositorio. |
| `DATABASE_URL` | Cadena de conexion a la base de datos, formato `django-environ`: `postgres://USUARIO:PASSWORD@HOST:PUERTO/NOMBRE`. |
| `DEBUG` | `"True"` o `"False"`. Debe ser `"False"` fuera de desarrollo local. |
| `DJANGO_ENV` | `"dev"` o `"prod"`. Selecciona `config.settings.dev` o `config.settings.prod`. En produccion, `prod.py` fuerza `DEBUG=False` y activa `SECURE_SSL_REDIRECT`, `SESSION_COOKIE_SECURE` y `CSRF_COOKIE_SECURE`. |
| `ALLOWED_HOSTS` | Lista separada por comas de hosts permitidos, p. ej. `example.com,www.example.com`. Obligatoria en `prod` (sin valor por defecto). |

## Despliegue / URL publica

URL publica de la aplicacion desplegada: _pendiente (Task 22)_.

## Estructura del proyecto

- `backend/apps/pacientes` -- pacientes, relaciones de cuidado (principal /
  secundario) y auditoria de acciones sensibles.
- `backend/apps/seguimiento` -- medicacion, horarios, registro de tomas,
  notas y citas.
- `backend/apps/panel` -- panel del dia (API + vista imprimible de
  informe) que consume el frontend React.
- `frontend/` -- aplicacion React del panel del dia, construida con Vite.
