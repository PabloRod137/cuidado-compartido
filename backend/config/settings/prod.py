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
