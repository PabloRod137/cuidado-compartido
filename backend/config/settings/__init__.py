"""Resuelve qué módulo de settings cargar según la variable de entorno
DJANGO_ENV.

En local (o si no está definida) esto resuelve a `config.settings.dev`;
en producción, hay que poner `DJANGO_ENV=prod` para que resuelva a
`config.settings.prod`.

La propia `DJANGO_ENV` puede estar definida en `backend/.env` en vez
de como una variable de entorno real del proceso, así que el fichero
`.env` se tiene que leer ANTES de resolverla aquí -- si no, una línea
`DJANGO_ENV=prod` en `.env` se ignoraría silenciosamente y esto
siempre caería en `dev`, porque `base.py` (que es el que también
llama a `environ.Env.read_env()`) todavía no la ha cargado en este
punto. `read_env()` solo pone un valor en una variable que todavía no
existe en `os.environ`, nunca pisa una ya existente, así que una
variable de entorno real del proceso sigue teniendo prioridad, y
volver a llamarlo después desde `base.py` es un no-op inofensivo.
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
