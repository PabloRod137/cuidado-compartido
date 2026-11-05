"""
Settings base de Django para el proyecto Cuidado Compartido.

Aquí viven los settings que comparten todos los entornos. Las
sobrescrituras específicas de cada entorno (DEBUG, ALLOWED_HOSTS, etc.)
viven en dev.py y prod.py.
"""
from pathlib import Path

import environ

# Para construir rutas dentro del proyecto se usa este patrón:
# BASE_DIR / 'subdir'.
# base.py -> settings -> config -> backend
BASE_DIR = Path(__file__).resolve().parent.parent.parent

env = environ.Env(
    DEBUG=(bool, False),
)
# Lee el fichero .env (si existe) en backend/.env; las variables de
# entorno reales siempre tienen prioridad sobre los valores de este
# fichero.
environ.Env.read_env(str(BASE_DIR / ".env"))

SECRET_KEY = env("SECRET_KEY")

DEBUG = env("DEBUG")

ALLOWED_HOSTS = env.list("ALLOWED_HOSTS", default=[])


# Definición de la aplicación

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "apps.pacientes",
    "apps.seguimiento",
    "apps.panel",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"


# Base de datos
# https://docs.djangoproject.com/en/stable/ref/settings/#databases

DATABASES = {
    "default": env.db("DATABASE_URL"),
}


# Hashing de contraseñas
# Argon2 va primero para que las contraseñas nuevas se hasheen con él;
# Django sigue siendo capaz de verificar hashes creados con los demás
# hashers de la lista (por compatibilidad con contraseñas antiguas).
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2SHA1PasswordHasher",
    "django.contrib.auth.hashers.BCryptSHA256PasswordHasher",
    "django.contrib.auth.hashers.ScryptPasswordHasher",
]


# Validación de contraseñas
# https://docs.djangoproject.com/en/stable/ref/settings/#auth-password-validators

AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.CommonPasswordValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.NumericPasswordValidator",
    },
]


# Internacionalización
# https://docs.djangoproject.com/en/stable/topics/i18n/

LANGUAGE_CODE = "es"

TIME_ZONE = "Europe/Madrid"

USE_I18N = True

USE_TZ = True


# Ficheros estáticos (CSS, JavaScript, imágenes)
# https://docs.djangoproject.com/en/stable/howto/static-files/

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

# La app de React del panel (Tarea 19) se construye dentro de
# frontend/dist, que es una carpeta hermana de backend/ en la raíz del
# repo -- de ahí BASE_DIR.parent. Hay que ejecutar `npm run build`
# antes de que `collectstatic` pueda recogerla; este directorio no
# existe en un checkout recién clonado hasta que ese build se ha
# corrido al menos una vez.
STATICFILES_DIRS = [BASE_DIR.parent / "frontend" / "dist"]

STORAGES = {
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    },
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage",
    },
}


# Tipo de campo por defecto para la clave primaria
# https://docs.djangoproject.com/en/stable/ref/settings/#default-auto-field

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"


# Django REST Framework
# Autenticación por sesión (el proyecto todavía no tiene autenticación
# separada por token/JWT) y una postura de "denegar por defecto": todos
# los endpoints requieren autenticación salvo que una vista la relaje
# explícitamente.
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
}


# Auth -- templates renderizados en el servidor (Tarea 16). LOGIN_URL
# es el valor por defecto de Django ("/accounts/login/"), que coincide
# con la ruta explícita en config.urls; LOGIN_REDIRECT_URL apunta a una
# página que realmente existe, en vez del valor por defecto de Django
# ("/accounts/profile/").
#
# Antes esto apuntaba directamente a "crear paciente" para todos los
# roles, lo que significaba que no había forma de volver a navegar
# hacia las listas/informe/panel de un paciente YA EXISTENTE después
# de iniciar sesión -- ver el hallazgo 2 de la ronda final de
# revisión. Ahora apunta a "Mis pacientes"
# (`apps.pacientes.views.MisPacientesView`), que lista los pacientes
# del usuario con enlaces hacia adelante, y mantiene "crear paciente"
# accesible desde ahí como un enlace normal más, en vez de forzarlo
# como página de llegada.
LOGIN_REDIRECT_URL = "/pacientes/"
