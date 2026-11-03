import importlib
import os

import environ
from django.conf import settings


def test_argon2_is_primary_hasher():
    assert settings.PASSWORD_HASHERS[0] == "django.contrib.auth.hashers.Argon2PasswordHasher"


def test_debug_is_false_by_default_in_prod_settings():
    # imported directly, not via DJANGO_SETTINGS_MODULE, to check the raw default
    from config.settings import prod
    assert prod.DEBUG is False


def test_prod_settings_enforce_https():
    # imported directly, not via DJANGO_SETTINGS_MODULE, to check the raw values
    from config.settings import prod
    assert prod.SECURE_SSL_REDIRECT is True
    assert prod.SESSION_COOKIE_SECURE is True
    assert prod.CSRF_COOKIE_SECURE is True


def test_prod_settings_trust_the_proxy_https_header():
    # Render (and most PaaS providers) terminate TLS at their own proxy
    # and forward plain HTTP internally with `X-Forwarded-Proto: https`.
    # Without this, SECURE_SSL_REDIRECT=True redirect-loops forever,
    # since Django never sees the request as secure.
    from config.settings import prod
    assert prod.SECURE_PROXY_SSL_HEADER == ("HTTP_X_FORWARDED_PROTO", "https")


def test_django_env_set_only_via_dotenv_resolves_to_prod_settings(monkeypatch):
    """`DJANGO_ENV` set only in `.env` (not a real process env var) must
    still select `config.settings.prod`.

    Before the fix, `config/settings/__init__.py` read `DJANGO_ENV` from
    `os.environ` BEFORE `base.py` had called `environ.Env.read_env()` to
    load `.env`, so a `DJANGO_ENV=prod` line in `.env` was silently
    ignored and the app always fell back to `dev`. This simulates that
    exact case: no real `DJANGO_ENV` process env var, and a `.env` read
    (faked here, standing in for the real file) that supplies it.
    """
    import config.settings as settings_module

    monkeypatch.delenv("DJANGO_ENV", raising=False)

    def fake_read_env(cls, *args, **kwargs):
        # Stands in for reading a `.env` file containing DJANGO_ENV=prod.
        # Real django-environ `read_env()` only ever sets a var that
        # isn't already in os.environ, never overrides a real one --
        # `setdefault` mirrors that.
        os.environ.setdefault("DJANGO_ENV", "prod")

    monkeypatch.setattr(environ.Env, "read_env", classmethod(fake_read_env))

    try:
        importlib.reload(settings_module)
        assert settings_module.DJANGO_ENV == "prod"
        # Confirms the *prod* branch was actually selected, not just the
        # DJANGO_ENV attribute.
        assert settings_module.SECURE_SSL_REDIRECT is True
    finally:
        # Restore before undoing the monkeypatch so the real .env (which
        # sets DJANGO_ENV=dev) is what every later test sees.
        monkeypatch.setenv("DJANGO_ENV", "dev")
        importlib.reload(settings_module)
