"""Resuelve los nombres de fichero con hash de los entrypoints del
bundle de React del panel.

`npm run build` (en `frontend/`) escribe ficheros con nombre basado en
un hash de su contenido dentro de `frontend/dist/assets/` (por ejemplo
`assets/index-DchrJ0DO.js`) que cambian en cada build, además de un
manifest de build de Vite (`frontend/dist/.vite/manifest.json`,
activado con `build.manifest: true` en `frontend/vite.config.js`) que
mapea la entrada `index.html` a esos nombres de fichero. Este módulo
lee ese manifest para que `panel/index.html` pueda pasarle los nombres
de fichero actuales a la etiqueta `{% static %}` de Django, que a su
vez los resuelve a través del backend que esté configurado en
`STORAGES["staticfiles"]` (en este proyecto, el almacenamiento con
hash de contenido de whitenoise) -- ver
`backend/config/settings/base.py`.

Se lee directamente de `frontend/dist/.vite/manifest.json` (no de
`STATIC_ROOT`): los `ignore_patterns` por defecto de `collectstatic`
(`".*"`) se saltan los ficheros/directorios que empiezan por punto,
así que el manifest nunca se llega a copiar dentro de `staticfiles/`.
"""
import json
from functools import lru_cache

from django.conf import settings

MANIFEST_PATH = settings.BASE_DIR.parent / "frontend" / "dist" / ".vite" / "manifest.json"

# El manifest de Vite indexa las entradas de build por su ruta de
# origen; la única entrada de este proyecto es el propio fichero de
# entrada del build (frontend/index.html), no frontend/src/main.jsx
# (al que ese HTML simplemente hace referencia).
ENTRY_KEY = "index.html"


@lru_cache
def _read_manifest():
    with open(MANIFEST_PATH, encoding="utf-8") as fh:
        return json.load(fh)


def get_vite_assets():
    """Devuelve `{"js": "assets/index-XXXX.js", "css": ["assets/index-YYYY.css"]}`
    para el entrypoint del bundle del panel, listo para pasarlo por
    `{% static %}`.

    Lanza `FileNotFoundError` si `frontend/dist` todavía no se ha
    construido -- se espera que la vista que llama a esto solo se
    ejecute después de haber corrido `npm run build`.
    """
    manifest = _read_manifest()
    entry = manifest[ENTRY_KEY]
    return {"js": entry["file"], "css": entry.get("css", [])}
