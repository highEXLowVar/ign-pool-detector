"""Phase 1c — building-footprint tile pre-filter (BD TOPO via IGN WFS).

Rural French communes are overwhelmingly forest and fields; pools sit next
to buildings. Fetching official BD TOPO building footprints (served by the
same Géoplateforme as the imagery) lets us skip every tile with no building
nearby — typically 90%+ of a rural commune — before downloading anything.

Recall ceiling: a pool farther than ~1 tile (~50 m) from any BD TOPO
building is skipped. BD TOPO is the national reference and includes sheds
and annexes, so misses are rare; widen the dilation if needed.
"""

import logging
import time

import mercantile
import requests

import config

log = logging.getLogger(__name__)

WFS_URL = "https://data.geopf.fr/wfs/ows"
BUILDING_LAYER = "BDTOPO_V3:batiment"
PAGE_SIZE = 1000


def fetch_buildings(west: float, south: float, east: float,
                    north: float) -> list[dict]:
    """All BD TOPO building features intersecting the bbox, as GeoJSON.

    Pages through WFS results (1000 features/request, short sleep between
    pages). A rural commune is 1-2 pages; a big city can be 100+, which is
    still far cheaper than downloading its imagery.
    """
    session = requests.Session()
    session.headers["User-Agent"] = config.USER_AGENT

    features: list[dict] = []
    start = 0
    while True:
        params = {
            "SERVICE": "WFS",
            "VERSION": "2.0.0",
            "REQUEST": "GetFeature",
            "TYPENAMES": BUILDING_LAYER,
            "OUTPUTFORMAT": "application/json",
            "COUNT": PAGE_SIZE,
            "STARTINDEX": start,
            # WFS 2.0 + urn EPSG:4326 = lat,lon axis order
            "BBOX": f"{south},{west},{north},{east},urn:ogc:def:crs:EPSG::4326",
        }
        resp = session.get(WFS_URL, params=params, timeout=config.HTTP_TIMEOUT)
        resp.raise_for_status()
        page = resp.json().get("features", [])
        features.extend(page)
        if len(page) < PAGE_SIZE:
            return features
        start += PAGE_SIZE
        if start % 10000 == 0:
            log.info("Fetched %d building footprints so far...", start)
        time.sleep(0.2)


def _geom_bounds(geometry: dict) -> tuple[float, float, float, float]:
    """(west, south, east, north) of any GeoJSON geometry."""
    lons: list[float] = []
    lats: list[float] = []

    def walk(coords):
        if isinstance(coords[0], (int, float)):
            lons.append(coords[0])
            lats.append(coords[1])
        else:
            for sub in coords:
                walk(sub)

    walk(geometry["coordinates"])
    return min(lons), min(lats), max(lons), max(lats)


def filter_tiles_near_buildings(grid: list[mercantile.Tile],
                                features: list[dict],
                                zoom: int = config.ZOOM,
                                dilation: int = 1) -> list[mercantile.Tile]:
    """Keep only tiles containing a building or within `dilation` tiles of
    one (1 tile ≈ 50 m at z19 — catches pools whose house is next door)."""
    keep_xy: set[tuple[int, int]] = set()
    for feature in features:
        try:
            w, s, e, n = _geom_bounds(feature["geometry"])
        except (KeyError, TypeError, IndexError):
            continue
        for t in mercantile.tiles(w, s, e, n, zooms=zoom):
            for dx in range(-dilation, dilation + 1):
                for dy in range(-dilation, dilation + 1):
                    keep_xy.add((t.x + dx, t.y + dy))

    kept = [t for t in grid if (t.x, t.y) in keep_xy]
    log.info("Building filter: %d -> %d tiles (%.0f%% kept, "
             "%d building footprints)",
             len(grid), len(kept), 100 * len(kept) / max(len(grid), 1),
             len(features))
    return kept
