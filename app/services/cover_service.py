"""Server-side proxy + on-disk cache for Open Library book covers.

Why this exists: the browser can't reliably load covers straight from
Open Library. `covers.openlibrary.org/b/id/<id>-M.jpg` 302-redirects to the
Internet Archive (`ia*.us.archive.org`), and that cross-site redirect gets
blocked by strict Content-Security-Policies and privacy browsers (e.g. Brave
Shields) — leaving only the gradient placeholder.

Serving the bytes from our own origin sidesteps all of it: the <img> points at
`/portal/api/cover/<id>`, which is same-origin and always allowed. Covers never
change, so the first fetch is cached on disk and reused forever.
"""
import logging
import urllib.request
from pathlib import Path

from flask import current_app

logger = logging.getLogger(__name__)

# Real covers are ~10-25 KB; Open Library returns a tiny blank when it has no
# image for an id, so anything this small is treated as "no cover".
_MIN_VALID_BYTES = 512
_cache_dir = None


def cache_dir():
    """A writable directory for cached cover JPEGs, kept next to the database
    (a persistent volume in production, the project dir in dev)."""
    global _cache_dir
    if _cache_dir is None:
        db_path = Path(current_app.config['DATABASE'])
        base = db_path.parent if db_path.is_absolute() else Path.cwd()
        d = base / 'cover_cache'
        d.mkdir(parents=True, exist_ok=True)
        _cache_dir = d
    return _cache_dir


def get_cover(cover_id):
    """Return JPEG bytes for an Open Library cover id, or None if unavailable.
    Cached on disk after the first successful fetch."""
    try:
        cover_id = int(cover_id)
    except (TypeError, ValueError):
        return None

    cache_file = cache_dir() / f'{cover_id}.jpg'
    if cache_file.exists():
        return cache_file.read_bytes()

    url = f'https://covers.openlibrary.org/b/id/{cover_id}-M.jpg'
    try:
        req = urllib.request.Request(url, headers={'User-Agent': 'Librify/1.0 (library catalogue)'})
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = resp.read()
    except Exception as e:
        logger.info('Cover %s fetch failed: %s', cover_id, e)
        return None

    if not data or len(data) < _MIN_VALID_BYTES:
        return None
    try:
        cache_file.write_bytes(data)
    except OSError as e:
        logger.warning('Could not cache cover %s: %s', cover_id, e)  # best-effort
    return data
