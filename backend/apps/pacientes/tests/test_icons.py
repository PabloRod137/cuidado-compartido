"""Tests para el simple_tag {% icon %} (apps.pacientes.templatetags.icons)."""
from apps.pacientes.templatetags.icons import icon


def test_los_cuatro_iconos_nuevos_pintan_un_svg():
    for nombre in ("calendar", "users", "history", "document"):
        assert "<svg" in icon(nombre)
