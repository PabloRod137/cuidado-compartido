"""Resolves the React panel bundle's hashed entrypoint filenames.

`npm run build` (in `frontend/`) writes contenthash-named files under
`frontend/dist/assets/` (e.g. `assets/index-DchrJ0DO.js`) that change on
every build, plus a Vite build manifest (`frontend/dist/.vite/manifest.json`,
enabled via `build.manifest: true` in `frontend/vite.config.js`) mapping
the `index.html` entry to those filenames. This module reads that
manifest so `panel/index.html` can pass the current filenames to
Django's `{% static %}` tag, which in turn resolves them through
whichever `STORAGES["staticfiles"]` backend is configured (whitenoise's
content-hashing storage in this project) -- see
`backend/config/settings/base.py`.

Read directly from `frontend/dist/.vite/manifest.json` (not from
`STATIC_ROOT`): `collectstatic`'s default `ignore_patterns` (`".*"`)
skips dotfiles/dotdirs, so the manifest is never copied into
`staticfiles/`.
"""
import json
from functools import lru_cache

from django.conf import settings

MANIFEST_PATH = settings.BASE_DIR.parent / "frontend" / "dist" / ".vite" / "manifest.json"

# Vite's manifest keys build inputs by their source path; the project's
# single entry is the build input itself (frontend/index.html), not
# frontend/src/main.jsx (which that HTML file merely references).
ENTRY_KEY = "index.html"


@lru_cache
def _read_manifest():
    with open(MANIFEST_PATH, encoding="utf-8") as fh:
        return json.load(fh)


def get_vite_assets():
    """Returns `{"js": "assets/index-XXXX.js", "css": ["assets/index-YYYY.css"]}`
    for the panel bundle's entrypoint, ready to pass through `{% static %}`.

    Raises `FileNotFoundError` if `frontend/dist` hasn't been built yet --
    the view calling this is expected to run only after `npm run build`.
    """
    manifest = _read_manifest()
    entry = manifest[ENTRY_KEY]
    return {"js": entry["file"], "css": entry.get("css", [])}
