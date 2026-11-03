from django.conf import settings


def test_argon2_is_primary_hasher():
    assert settings.PASSWORD_HASHERS[0] == "django.contrib.auth.hashers.Argon2PasswordHasher"


def test_debug_is_false_by_default_in_prod_settings():
    # imported directly, not via DJANGO_SETTINGS_MODULE, to check the raw default
    from config.settings import prod
    assert prod.DEBUG is False
