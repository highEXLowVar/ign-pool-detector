"""Measure detection recall against OSM swimming pools in Sainte-Hélène.

OSM pools in France are largely traced from IGN BD ORTHO imagery, making
them a usable (if incomplete) ground truth for what is visible on our tiles.
"""

import csv
import json
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import requests
from shapely.geometry import shape
from shapely.prepared import prep

import config
from pool_detector import geocode, tiles

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

city = geocode.get_city_bbox(sys.argv[1] if len(sys.argv) > 1
                             else "Sainte-Helene 33480")
commune = prep(shape(city["geojson"]))

query = f"""[out:json][timeout:90];
way["leisure"="swimming_pool"]({city['south']},{city['west']},{city['north']},{city['east']});
out center;"""
MIRRORS = ["https://overpass-api.de/api/interpreter",
           "https://overpass.kumi.systems/api/interpreter"]
resp = None
for url in MIRRORS:
    try:
        resp = requests.post(url, data={"data": query}, timeout=120,
                             headers={"User-Agent": config.USER_AGENT})
        resp.raise_for_status()
        break
    except requests.RequestException as exc:
        logging.warning("Overpass %s failed: %s", url, exc)
        resp = None
if resp is None:
    raise SystemExit("all Overpass mirrors failed, retry later")
elements = resp.json()["elements"]

centers = [(e["center"]["lon"], e["center"]["lat"])
           for e in elements if "center" in e]
from shapely.geometry import Point
inside = [(lon, lat) for lon, lat in centers
          if commune.intersects(Point(lon, lat))]
print(f"OSM pools: {len(centers)} in bbox, {len(inside)} inside commune")

with open(config.CSV_PATH, encoding="utf-8") as f:
    ours = [(float(r["Longitude"]), float(r["Latitude"]))
            for r in csv.DictReader(f)]

matched = sum(
    1 for lon, lat in inside
    if any(tiles.haversine_m(lon, lat, lo, la) < 20 for lo, la in ours)
)
print(f"our detections: {len(ours)}")
print(f"OSM pools we found: {matched}/{len(inside)} "
      f"({100 * matched / max(len(inside), 1):.0f}% recall vs OSM)")
print(f"our detections not in OSM: {len(ours) - matched} "
      f"(pools OSM hasn't mapped, or position mismatch)")

with open("output/osm_pools.json", "w", encoding="utf-8") as f:
    json.dump([{"lon": lon, "lat": lat} for lon, lat in inside], f)
print("saved OSM pool centers to output/osm_pools.json")
