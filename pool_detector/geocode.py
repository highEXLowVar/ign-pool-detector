"""Phase 1a — resolve a French city name or postcode to a bounding box.

Uses the OpenStreetMap Nominatim API (1 request, polite User-Agent).
"""

import time

import requests

import config


class CityNotFoundError(Exception):
    pass


def get_city_bbox(query: str) -> dict:
    """Return the bounding box of a French city or postcode.

    Returns a dict: {name, south, north, west, east} (degrees, WGS84).
    """
    params = {
        "q": query,
        "format": "jsonv2",
        "limit": 1,
        "countrycodes": "fr",
        "addressdetails": 0,
        "polygon_geojson": 1,  # commune boundary, for tile clipping
    }
    headers = {"User-Agent": config.USER_AGENT}

    resp = requests.get(
        config.NOMINATIM_URL, params=params, headers=headers,
        timeout=config.HTTP_TIMEOUT,
    )
    resp.raise_for_status()
    results = resp.json()
    time.sleep(config.NOMINATIM_DELAY)

    if not results:
        raise CityNotFoundError(f"No result for {query!r} (France)")

    top = results[0]
    # Nominatim boundingbox order: [lat_min, lat_max, lon_min, lon_max]
    south, north, west, east = (float(v) for v in top["boundingbox"])
    return {
        "name": top.get("display_name", query),
        "short_name": top.get("name", query),
        "south": south,
        "north": north,
        "west": west,
        "east": east,
        # Polygon/MultiPolygon GeoJSON of the commune when Nominatim matched
        # an administrative boundary; None for point matches.
        "geojson": top.get("geojson"),
    }
