"""Phase 1b — slippy-map grid generation and pixel→GPS conversion.

Built on mercantile. Tiles use the WebMercator (PM) scheme, which matches
the IGN WMTS TileMatrixSet "PM": TILEMATRIX=z, TILEROW=y, TILECOL=x.
"""

import logging
import math

import mercantile

import config

log = logging.getLogger(__name__)


def tiles_for_bbox(west: float, south: float, east: float, north: float,
                   zoom: int = config.ZOOM) -> list[mercantile.Tile]:
    """List every z/x/y tile covering the bounding box at the given zoom."""
    return list(mercantile.tiles(west, south, east, north, zooms=zoom))


def pixel_to_lonlat(tile: mercantile.Tile, pixel_x: float, pixel_y: float,
                    tile_size: int = config.TILE_SIZE) -> tuple[float, float]:
    """Convert a pixel position inside a tile image to (lon, lat).

    Interpolates in WebMercator meters (linear within a tile), then projects
    back to WGS84 — exact, unlike interpolating directly in latitude.
    Pixel origin is the top-left corner of the image.
    """
    bounds = mercantile.xy_bounds(tile)
    mx = bounds.left + (pixel_x / tile_size) * (bounds.right - bounds.left)
    my = bounds.top - (pixel_y / tile_size) * (bounds.top - bounds.bottom)
    lnglat = mercantile.lnglat(mx, my)
    return lnglat.lng, lnglat.lat


def filter_tiles_to_geometry(tile_list: list[mercantile.Tile],
                             geojson: dict | None) -> list[mercantile.Tile]:
    """Keep only tiles intersecting the commune polygon.

    A Nominatim bbox is a rectangle that includes large slivers of
    neighbouring communes (and, for coastal towns, open water). Clipping to
    the actual administrative boundary typically removes 20-60% of tiles.
    Falls back to the full list when no polygon is available.
    """
    if not geojson or geojson.get("type") not in ("Polygon", "MultiPolygon"):
        log.warning("No commune polygon available — using full bounding box")
        return tile_list

    from shapely.geometry import box, shape
    from shapely.prepared import prep

    prepared = prep(shape(geojson))
    kept = [t for t in tile_list
            if prepared.intersects(box(*mercantile.bounds(t)))]
    log.info("Polygon clip: %d -> %d tiles (%.0f%% kept)",
             len(tile_list), len(kept),
             100 * len(kept) / max(len(tile_list), 1))
    return kept


def haversine_m(lon1: float, lat1: float, lon2: float, lat2: float) -> float:
    """Great-circle distance in meters between two WGS84 points."""
    r = 6371000.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlmb = math.radians(lon2 - lon1)
    a = (math.sin(dphi / 2) ** 2
         + math.cos(phi1) * math.cos(phi2) * math.sin(dlmb / 2) ** 2)
    return 2 * r * math.asin(math.sqrt(a))
