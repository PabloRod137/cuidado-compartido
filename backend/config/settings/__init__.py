"""Resolve which settings module to load based on the DJANGO_ENV env var.

Locally (or when unset) this resolves to `config.settings.dev`; in
production, set `DJANGO_ENV=prod` to resolve to `config.settings.prod`.
"""
import os

DJANGO_ENV = os.environ.get("DJANGO_ENV", "dev")

if DJANGO_ENV == "prod":
    from .prod import *  # noqa: F401,F403
else:
    from .dev import *  # noqa: F401,F403
