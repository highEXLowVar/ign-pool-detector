"""Validate the building-footprint pre-filter against ground truth:
every pool detected by the full (unfiltered) Sainte-Hélène scan must sit
on a tile the filter would have kept. Any miss = recall loss."""

import csv
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import mercantile

from pool_detector import buildings, geocode, tiles

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

city = geocode.get_city_bbox(sys.argv[1] if len(sys.argv) > 1
                             else "Sainte-Helene 33480")
grid = tiles.tiles_for_bbox(city["west"], city["south"],
                            city["east"], city["north"])
grid = tiles.filter_tiles_to_geometry(grid, city["geojson"])
footprints = buildings.fetch_buildings(city["west"], city["south"],
                                       city["east"], city["north"])
kept = {(t.x, t.y) for t in
        buildings.filter_tiles_near_buildings(grid, footprints)}

with open("output/detections.csv", encoding="utf-8") as f:
    rows = list(csv.DictReader(f))

missed = []
for row in rows:
    # tile_19_x_y.jpg
    _, z, x, y = row["Image_Filename"].removesuffix(".jpg").split("_")
    if (int(x), int(y)) not in kept:
        missed.append(row)

print(f"\n{len(rows)} detections, {len(rows) - len(missed)} on kept tiles, "
      f"{len(missed)} would have been MISSED by the building filter")
for row in missed:
    print("  MISSED:", row["Image_Filename"], row["Detected_Address"],
          "conf", row["Confidence_Score"])
