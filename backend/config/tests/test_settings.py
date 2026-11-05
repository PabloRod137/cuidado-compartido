import importlib
import os

import environ
from django.conf import settings


def test_argon2_is_primary_hasher():
    assert settings.PASSWORD_HASHERS[0] == "django.contrib.auth.hashers.Argon2PasswordHasher"


def test_debug_is_false_by_default_in_prod_settings():
    # Importado directamente, no a través de DJANGO_SETTINGS_MODULE,
    # para comprobar el valor por defecto en crudo.
    from config.settings import prod
    assert prod.DEBUG is False


def test_prod_settings_enforce_https():
    # Importado directamente, no a través de DJANGO_SETTINGS_MODULE,
    # para comprobar los valores en crudo.
    from config.settings import prod
    assert prod.SECURE_SSL_REDIRECT is True
    assert prod.SESSION_COOKIE_SECURE is True
    assert prod.CSRF_COOKIE_SECURE is True


def test_prod_settings_trust_the_proxy_https_header():
    # Render (y la mayoría de proveedores PaaS) termina el TLS en su
    # propio proxy y reenvía internamente HTTP normal con la cabecera
    # `X-Forwarded-Proto: https`. Sin esto, SECURE_SSL_REDIRECT=True
    # entra en un bucle infinito de redirecciones, porque Django nunca
    # llega a ver la petición como segura.
    from config.settings import prod
    assert prod.SECURE_PROXY_SSL_HEADER == ("HTTP_X_FORWARDED_PROTO", "https")


def test_django_env_set_only_via_dotenv_resolves_to_prod_settings(monkeypatch):
    """`DJANGO_ENV` definida solo en `.env` (no como una variable de
    entorno real del proceso) debe seguir seleccionando
    `config.settings.prod`.

    Antes del fix, `config/settings/__init__.py` leía `DJANGO_ENV` de
    `os.environ` ANTES de que `base.py` hubiera llamado a
    `environ.Env.read_env()` para cargar `.env`, así que una línea
    `DJANGO_ENV=prod` en `.env` se ignoraba silenciosamente y la app
    siempre caía en `dev`. Este test simula exactamente ese caso: sin
    una variable de entorno `DJANGO_ENV` real en el proceso, y una
    lectura de `.env` (simulada aquí, en sustitución del fichero real)
    que la proporciona.
    """
    import config.settings as settings_module

    monkeypatch.delenv("DJANGO_ENV", raising=False)

    def fake_read_env(cls, *args, **kwargs):
        # Sustituye a la lectura de un fichero `.env` que contuviera
        # DJANGO_ENV=prod. El `read_env()` real de django-environ solo
        # pone un valor en una variable que todavía no está en
        # os.environ, nunca pisa una ya real -- `setdefault` refleja
        # exactamente ese comportamiento.
        os.environ.setdefault("DJANGO_ENV", "prod")

    monkeypatch.setattr(environ.Env, "read_env", classmethod(fake_read_env))

    try:
        importlib.reload(settings_module)
        assert settings_module.DJANGO_ENV == "prod"
        # Confirma que realmente se seleccionó la rama *prod*, no solo
        # que el atributo DJANGO_ENV tenga ese valor.
        assert settings_module.SECURE_SSL_REDIRECT is True
    finally:
        # Se restaura antes de deshacer el monkeypatch, para que el
        # .env real (que fija DJANGO_ENV=dev) sea lo que vean todos los
        # tests posteriores.
        monkeypatch.setenv("DJANGO_ENV", "dev")
        importlib.reload(settings_module)
