"""Settings de producción: seguros por defecto, configurados por entorno."""
from .base import *  # noqa: F401,F403
from .base import env

DEBUG = False

ALLOWED_HOSTS = env.list("ALLOWED_HOSTS")

# Solo HTTPS en producción (según las Restricciones Globales del plan y
# la sección 7 de la especificación): se redirige el HTTP normal a
# HTTPS, y nunca se envían las cookies de sesión o de CSRF por una
# conexión insegura.
SECURE_SSL_REDIRECT = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True

# Render (y la mayoría de proveedores PaaS) termina el TLS en su propio
# proxy y le reenvía la petición a esta app por HTTP normal, poniendo
# la cabecera `X-Forwarded-Proto` para indicar que la petición
# original sí era HTTPS. Sin esto, Django no tiene forma de distinguir
# ambos casos y trata cada petición como insegura, redirigiéndola otra
# vez a HTTPS -- que el proxy vuelve a reenviar como HTTP normal,
# entrando en un bucle infinito de redirecciones.
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
