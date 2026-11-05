"""Iconos sencillos como inline SVG, sin depender de ninguna libreria ni
fuente externa (nada que cargar por red, nada que pueda fallar al
desplegar). Son formas geometricas basicas (un lapiz, una papelera, un
mas, una flecha, un check) dibujadas a mano, no sacadas de ningun set de
iconos con derechos de autor.

Uso en una plantilla: {% load icons %} y luego {% icon "pencil" %}
"""
from django import template
from django.utils.safestring import mark_safe

register = template.Library()

_PATHS = {
    "pencil": (
        '<path d="M12 20h9"/>'
        '<path d="M16.5 3.5a2.121 2.121 0 1 1 3 3L7 19l-4 1 1-4Z"/>'
    ),
    "trash": (
        '<polyline points="3 6 5 6 21 6"/>'
        '<path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/>'
        '<line x1="10" y1="11" x2="10" y2="17"/>'
        '<line x1="14" y1="11" x2="14" y2="17"/>'
    ),
    "plus": '<line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/>',
    "arrow-left": '<line x1="19" y1="12" x2="5" y2="12"/><polyline points="12 19 5 12 12 5"/>',
    "check": '<polyline points="20 6 9 17 4 12"/>',
}


@register.simple_tag
def icon(name):
    inner = _PATHS.get(name)
    if inner is None:
        return ""
    svg = (
        '<svg class="icon" viewBox="0 0 24 24" width="15" height="15" '
        'fill="none" stroke="currentColor" stroke-width="2.25" '
        'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
        f"{inner}</svg>"
    )
    return mark_safe(svg)
