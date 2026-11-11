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
    "calendar": (
        '<rect x="3" y="4" width="18" height="18" rx="2"/>'
        '<line x1="16" y1="2" x2="16" y2="6"/>'
        '<line x1="8" y1="2" x2="8" y2="6"/>'
        '<line x1="3" y1="10" x2="21" y2="10"/>'
    ),
    "users": (
        '<circle cx="9" cy="8" r="3"/>'
        '<path d="M3 20c0-3.3 2.7-5 6-5s6 1.7 6 5"/>'
        '<circle cx="17" cy="9" r="2.5"/>'
        '<path d="M22 20c0-2.6-2.1-4.2-4.6-4.7"/>'
    ),
    "history": (
        '<path d="M3 11a9 9 0 1 0 2.6-6.3"/>'
        '<polyline points="3 4 3 11 10 11"/>'
        '<polyline points="12 7 12 12 16 14"/>'
    ),
    "document": (
        '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8Z"/>'
        '<polyline points="14 2 14 8 20 8"/>'
        '<line x1="8" y1="13" x2="16" y2="13"/>'
        '<line x1="8" y1="17" x2="16" y2="17"/>'
    ),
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
