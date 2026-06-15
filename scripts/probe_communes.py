"""Count OSM pools in candidate training communes (one-off probe)."""

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import requests

import config
from pool_detector import geocode

CANDIDATES = ["Lacanau", "Cestas", "Saint-Medard-en-Jalles 33160",
              "Gujan-Mestras", "Andernos-les-Bains", "Le Porge"]

session = requests.Session()
session.headers["User-Agent"] = config.USER_AGENT

for name in CANDIDATES:
    try:
        c = geocode.get_city_bbox(name)
        q = (f'[out:json][timeout:60];way["leisure"="swimming_pool"]'
             f'({c["south"]},{c["west"]},{c["north"]},{c["east"]});out count;')
        r = session.post("https://overpass-api.de/api/interpreter",
                         data={"data": q}, timeout=90)
        r.raise_for_status()
        n = r.json()["elements"][0]["tags"]["total"]
        print(f"{c['short_name']:30s} {n:>6s} OSM pools")
    except Exception as exc:
        print(f"{name:30s} FAILED: {exc}", file=sys.stderr)
    time.sleep(2)
