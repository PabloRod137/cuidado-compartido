"""Production settings: secure-by-default, configuration via environment."""
from .base import *  # noqa: F401,F403
from .base import env

DEBUG = False

ALLOWED_HOSTS = env.list("ALLOWED_HOSTS")

# HTTPS-only in production (per the plan's Global Constraints and spec
# section 7): redirect plain HTTP to HTTPS, and never send session or
# CSRF cookies over an insecure connection.
SECURE_SSL_REDIRECT = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True

# Render (and most PaaS providers) terminate TLS at their own proxy and
# forward the request to this app over plain HTTP, setting
# `X-Forwarded-Proto` to say the original request was HTTPS. Without
# this, Django has no way to tell the two apart and treats every
# request as insecure, redirecting it to HTTPS again -- which the proxy
# again forwards as plain HTTP, looping forever.
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
