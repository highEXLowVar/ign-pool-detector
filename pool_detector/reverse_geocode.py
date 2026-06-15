"""Phase 4a — reverse geocoding via the Base Adresse Nationale (BAN).

Endpoint: https://api-adresse.data.gouv.fr/reverse/?lon=..&lat=..
Open data, no key. We keep a polite delay between calls.

Note: BAN returns the nearest *address point*, not a cadastral parcel —
in sparse areas the nearest address can be a neighbouring property. The
distance field is kept in the output so low-quality matches can be filtered.
"""

import logging
import time

import requests

import config

log = logging.getLogger(__name__)


def _candidates(session: requests.Session, lon: float, lat: float,
                limit: int = 5) -> list[dict]:
    """Nearest BAN address candidates, each with its own point geometry."""
    try:
        resp = session.get(
            config.BAN_REVERSE_URL,
            params={"lon": f"{lon:.7f}", "lat": f"{lat:.7f}", "limit": limit},
            timeout=config.HTTP_TIMEOUT,
        )
        resp.raise_for_status()
        return resp.json().get("features", [])
    except requests.RequestException as exc:
        log.warning("BAN reverse failed for (%.5f, %.5f): %s", lon, lat, exc)
        return []
    finally:
        time.sleep(config.BAN_REQUEST_DELAY)


def _to_result(feature: dict, method: str) -> dict:
    props = feature["properties"]
    return {
        "label": props.get("label", ""),
        "city": props.get("city", ""),
        "postcode": props.get("postcode", ""),
        "distance_m": props.get("distance"),
        "method": method,
    }


EMPTY = {"label": "", "city": "", "postcode": "", "distance_m": None,
         "method": "none"}


def reverse_geocode(session: requests.Session, lon: float, lat: float) -> dict:
    """Return the nearest BAN address (legacy behavior, single candidate)."""
    features = _candidates(session, lon, lat, limit=1)
    return _to_result(features[0], "nearest") if features else dict(EMPTY)


def reverse_geocode_precise(session: requests.Session,
                            lon: float, lat: float) -> dict:
    """Parcel-aware reverse geocoding.

    Looks up the cadastral parcel containing the point (IGN apicarto) and
    returns the BAN address candidate located *inside that parcel* — i.e.
    the address of the property the pool belongs to. Falls back to the
    nearest address point when no parcel or no in-parcel candidate exists;
    the `method` field says which path was taken ("parcel" or "nearest").
    """
    from shapely.geometry import Point, shape

    from pool_detector import parcels

    features = _candidates(session, lon, lat, limit=5)
    if not features:
        return dict(EMPTY)

    parcel_geom = parcels.get_parcel(session, lon, lat)
    if parcel_geom:
        parcel = shape(parcel_geom)
        for feature in features:
            if parcel.intersects(Point(feature["geometry"]["coordinates"])):
                return _to_result(feature, "parcel")

    return _to_result(features[0], "nearest")
