"""Download Riftbound card art from the Piltover Archive CDN and cache it as PNG.

The CDN serves WebP at ``https://cdn.piltoverarchive.com/cards/<CODE>.webp``. We fetch
it, convert to RGB PNG (Pillow ships WebP support), and cache under a local directory
keyed by a filesystem-safe form of the code. Caching is idempotent: an already-present
file is reused. Bleed and rotation are intentionally NOT done here; the shared
``add-bleed.py`` pipeline handles those for both games.
"""

from __future__ import annotations

from pathlib import Path
from urllib.parse import quote
from urllib.request import Request, urlopen

CDN = "https://cdn.piltoverarchive.com/cards/{code}.webp?width=3840"
USER_AGENT = "Mozilla/5.0 (riftbound-proxies)"


def safe_code(code: str) -> str:
    """Filesystem-safe form of a card code (``*`` -> ``_star``)."""
    return code.replace("*", "_star")


def cache_path(code: str, cache_dir: Path) -> Path:
    return Path(cache_dir) / f"{safe_code(code)}.png"


def fetch(code: str, cache_dir: Path) -> Path | None:
    """Download + cache art for ``code``. Returns the PNG path, or None on failure."""
    from PIL import Image

    cache_dir = Path(cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)
    png_path = cache_path(code, cache_dir)
    if png_path.exists():
        return png_path

    url = CDN.format(code=quote(code, safe="-*"))
    req = Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urlopen(req, timeout=60) as resp:
            data = resp.read()
    except Exception:
        return None

    tmp_path = cache_dir / f"{safe_code(code)}.webp"
    try:
        tmp_path.write_bytes(data)
        img = Image.open(tmp_path).convert("RGB")
        img.save(png_path, "PNG")
    except Exception:
        return None
    finally:
        if tmp_path.exists():
            tmp_path.unlink()

    return png_path
