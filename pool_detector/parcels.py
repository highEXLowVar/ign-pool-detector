"""Cadastral parcel lookup via the official IGN apicarto service.

A pool's nearest address point is often the neighbour's house (BAN points
sit at building entrances, pools sit at parcel rears). Resolving the
cadastral parcel that *contains* the pool, then picking the BAN address
inside that same parcel, gives the address of the property itself.
"""

import json
import logging
import time

import requests

import config

log = logging.getLogger(__name__)

APICARTO_PARCEL_URL = "https://apicarto.ign.fr/api/cadastre/parcelle"
APICARTO_DELAY = 0.2


def get_parcel(session: requests.Session, lon: float, lat: float) -> dict | None:
    """Return the GeoJSON geometry of the parcel containing the point."""
    geom = json.dumps({"type": "Point", "coordinates": [lon, lat]})
    try:
        resp = session.get(APICARTO_PARCEL_URL, params={"geom": geom},
                           timeout=config.HTTP_TIMEOUT)
        resp.raise_for_status()
        features = resp.json().get("features", [])
    except requests.RequestException as exc:
        log.warning("Parcel lookup failed for (%.5f, %.5f): %s", lon, lat, exc)
        return None
    finally:
        time.sleep(APICARTO_DELAY)

    return features[0]["geometry"] if features else None
