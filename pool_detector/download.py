"""Phase 2 — download IGN orthophoto tiles via WMTS GetTile.

Endpoint: https://data.geopf.fr/wmts (open access, no API key required).
Tiles are cached on disk; already-downloaded tiles are skipped so a run
can be resumed after an interruption.
"""

import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import mercantile
import requests

import config

log = logging.getLogger(__name__)

_thread_local = threading.local()


def _session() -> requests.Session:
    """One requests.Session per worker thread (Session is not thread-safe)."""
    if not hasattr(_thread_local, "session"):
        s = requests.Session()
        s.headers["User-Agent"] = config.USER_AGENT
        _thread_local.session = s
    return _thread_local.session


def tile_filename(tile: mercantile.Tile) -> str:
    return f"tile_{tile.z}_{tile.x}_{tile.y}.jpg"


def download_tile(session: requests.Session, tile: mercantile.Tile,
                  dest_dir: Path) -> Path | None:
    """Download one tile. Returns the file path, or None on failure."""
    path = dest_dir / tile_filename(tile)
    if path.exists() and path.stat().st_size > 0:
        return path  # cached

    params = {
        "SERVICE": "WMTS",
        "REQUEST": "GetTile",
        "VERSION": "1.0.0",
        "LAYER": config.IGN_LAYER,
        "STYLE": config.IGN_STYLE,
        "TILEMATRIXSET": config.IGN_TILEMATRIXSET,
        "TILEMATRIX": tile.z,
        "TILEROW": tile.y,
        "TILECOL": tile.x,
        "FORMAT": config.IGN_FORMAT,
    }

    for attempt in range(1, config.MAX_RETRIES + 1):
        try:
            resp = session.get(config.IGN_WMTS_URL, params=params,
                               timeout=config.HTTP_TIMEOUT)
            if resp.status_code == 200 and resp.headers.get(
                    "Content-Type", "").startswith("image"):
                path.write_bytes(resp.content)
                return path
            log.warning("Tile %s: HTTP %s (attempt %d)",
                        tile, resp.status_code, attempt)
        except requests.RequestException as exc:
            log.warning("Tile %s: %s (attempt %d)", tile, exc, attempt)
        time.sleep(2 ** attempt)  # backoff before retry

    log.error("Tile %s: giving up after %d attempts", tile, config.MAX_RETRIES)
    return None


def download_tiles(tiles: list[mercantile.Tile], dest_dir: str | Path,
                   delay: float = config.TILE_DOWNLOAD_DELAY,
                   workers: int = config.DOWNLOAD_WORKERS) -> dict:
    """Download all tiles concurrently but politely. Returns {tile: path}.

    Each of the `workers` threads keeps `delay` seconds between its own
    requests, so the aggregate rate is bounded by workers/delay (e.g.
    6 workers at 0.2 s ≈ 20 req/s worst case, less in practice because
    network latency adds to each cycle). Cached tiles are skipped for free.
    """
    dest = Path(dest_dir)
    dest.mkdir(parents=True, exist_ok=True)

    def fetch(tile: mercantile.Tile) -> tuple[mercantile.Tile, Path | None]:
        cached = (dest / tile_filename(tile)).exists()
        path = download_tile(_session(), tile, dest)
        if not cached:
            time.sleep(delay)
        return tile, path

    results: dict[mercantile.Tile, Path] = {}
    done = 0
    start = time.monotonic()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(fetch, t) for t in tiles]
        for future in as_completed(futures):
            tile, path = future.result()
            if path:
                results[tile] = path
            done += 1
            if done % 500 == 0 or done == len(tiles):
                rate = done / max(time.monotonic() - start, 1e-9)
                remaining = (len(tiles) - done) / max(rate, 1e-9)
                log.info("Downloaded %d/%d tiles (%.0f/min, ~%.0f min left)",
                         done, len(tiles), rate * 60, remaining / 60)

    return results
