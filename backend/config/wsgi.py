"""
Configuración WSGI del proyecto Cuidado Compartido.

Expone el callable WSGI como una variable a nivel de módulo llamada
``application``.
"""
import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

application = get_wsgi_application()
