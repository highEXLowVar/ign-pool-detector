"""Re-run Phase 4 addressing on an existing detections.csv with the
parcel-aware method, then regenerate the CSV, HTML report, and map —
without re-downloading or re-detecting anything.

Usage: python regeocode.py "Sainte-Helene 33480"
"""

import csv
import logging
import sys

import requests

import config
from pool_detector import geocode, report, reverse_geocode

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
log = logging.getLogger("regeocode")

city = geocode.get_city_bbox(sys.argv[1])

with open(config.CSV_PATH, encoding="utf-8") as f:
    rows = list(csv.DictReader(f))

session = requests.Session()
session.headers["User-Agent"] = config.USER_AGENT

changed = 0
for i, row in enumerate(rows, 1):
    old = row["Detected_Address"]
    addr = reverse_geocode.reverse_geocode_precise(
        session, float(row["Longitude"]), float(row["Latitude"]))
    row["City"] = addr["city"]
    row["Postcode"] = addr["postcode"]
    row["Detected_Address"] = addr["label"]
    row["Address_Method"] = addr["method"]
    if addr["label"] != old:
        changed += 1
        log.info("CHANGED (%s): %r -> %r", addr["method"], old, addr["label"])
    if i % 25 == 0:
        log.info("Progress: %d/%d", i, len(rows))

methods = {}
for row in rows:
    methods[row["Address_Method"]] = methods.get(row["Address_Method"], 0) + 1

report.write_csv(rows)
report.write_html(rows, config.ANNOTATED_DIR,
                  title=f"Pool detection — {city['name']}")
report.write_map(rows, city.get("geojson"), title=city["short_name"])
print(f"\n{changed}/{len(rows)} addresses changed; methods: {methods}")
