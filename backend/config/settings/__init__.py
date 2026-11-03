"""Resolve which settings module to load based on the DJANGO_ENV env var.

Locally (or when unset) this resolves to `config.settings.dev`; in
production, set `DJANGO_ENV=prod` to resolve to `config.settings.prod`.

`DJANGO_ENV` itself may be set in `backend/.env` rather than as a real
process environment variable, so the `.env` file must be read BEFORE
resolving it here -- otherwise a `DJANGO_ENV=prod` line in `.env` is
silently ignored and this always falls back to `dev`, since `base.py`
(which also calls `environ.Env.read_env()`) hasn't loaded it yet at
this point. `read_env()` only ever sets a variable that isn't already
in `os.environ`, so a real process env var still takes precedence, and
calling it again from `base.py` afterwards is a harmless no-op.
"""
import os
from pathlib import Path

import environ

BASE_DIR = Path(__file__).resolve().parent.parent.parent
environ.Env.read_env(str(BASE_DIR / ".env"))

DJANGO_ENV = os.environ.get("DJANGO_ENV", "dev")

if DJANGO_ENV == "prod":
    from .prod import *  # noqa: F401,F403
else:
    from .dev import *  # noqa: F401,F403
