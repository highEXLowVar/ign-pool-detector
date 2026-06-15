"""Build an IGN-native YOLO training set from OSM pool polygons.

For each training commune: fetch OSM swimming-pool polygons, project them
onto z19 IGN tiles, download those tiles, and emit YOLO labels (pool bbox
in tile pixel coordinates). Adds pool-free background tiles sampled far
from any mapped pool. Sainte-Hélène is deliberately excluded — it stays a
clean held-out test commune.

Usage: python build_osm_dataset.py
"""

import logging
import random
import shutil
import time
from collections import defaultdict
from pathlib import Path

import mercantile
import requests
from shapely.geometry import shape
from shapely.prepared import prep

import config
from pool_detector import download, geocode

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("dataset")

COMMUNES = ["Saint-Medard-en-Jalles 33160", "Cestas 33610"]
OUT = Path("datasets/ign_pools")
TILE_CACHE = OUT / "tiles"
MIN_BOX_PX = 5          # skip slivers from pools barely clipping a tile
BG_PER_POSITIVE = 0.3   # background tiles as a fraction of positive tiles
VAL_FRACTION = 0.1
MIRRORS = ["https://overpass-api.de/api/interpreter",
           "https://overpass.kumi.systems/api/interpreter"]


def fetch_osm_pools(bbox: dict) -> list[list[tuple[float, float]]]:
    """All OSM swimming-pool way geometries in a bbox."""
    query = (f'[out:json][timeout:120];way["leisure"="swimming_pool"]'
             f'({bbox["south"]},{bbox["west"]},{bbox["north"]},{bbox["east"]});'
             f"out geom;")
    for url in MIRRORS:
        try:
            resp = requests.post(url, data={"data": query}, timeout=180,
                                 headers={"User-Agent": config.USER_AGENT})
            resp.raise_for_status()
            elements = resp.json()["elements"]
            return [[(p["lon"], p["lat"]) for p in e["geometry"]]
                    for e in elements if e.get("geometry")]
        except requests.RequestException as exc:
            log.warning("Overpass %s failed: %s — trying next mirror", url, exc)
            time.sleep(10)
    raise SystemExit("all Overpass mirrors failed")


def pool_labels_by_tile(pools) -> dict[mercantile.Tile, list[tuple]]:
    """Project pool polygons onto z19 tiles -> YOLO boxes per tile."""
    labels = defaultdict(list)
    for coords in pools:
        lons = [c[0] for c in coords]
        lats = [c[1] for c in coords]
        w, s, e, n = min(lons), min(lats), max(lons), max(lats)
        # Pool bbox in WebMercator meters
        left, bottom = mercantile.xy(w, s)
        right, top = mercantile.xy(e, n)
        for tile in mercantile.tiles(w, s, e, n, zooms=config.ZOOM):
            tb = mercantile.xy_bounds(tile)
            scale = config.TILE_SIZE / (tb.right - tb.left)
            # Intersection of pool bbox and tile, in tile pixels
            x_min = max((left - tb.left) * scale, 0)
            x_max = min((right - tb.left) * scale, config.TILE_SIZE)
            y_min = max((tb.top - top) * scale, 0)
            y_max = min((tb.top - bottom) * scale, config.TILE_SIZE)
            if x_max - x_min < MIN_BOX_PX or y_max - y_min < MIN_BOX_PX:
                continue
            cx = (x_min + x_max) / 2 / config.TILE_SIZE
            cy = (y_min + y_max) / 2 / config.TILE_SIZE
            bw = (x_max - x_min) / config.TILE_SIZE
            bh = (y_max - y_min) / config.TILE_SIZE
            labels[tile].append((cx, cy, bw, bh))
    return labels


def sample_background_tiles(city: dict, pool_tiles: set,
                            count: int) -> list[mercantile.Tile]:
    """Random commune tiles at least 3 tiles away from any mapped pool.
    Mostly forest/field/plain residential — assumed pool-free."""
    commune = prep(shape(city["geojson"]))
    near_pool = {(x + dx, y + dy) for x, y in pool_tiles
                 for dx in range(-3, 4) for dy in range(-3, 4)}
    candidates = [
        t for t in mercantile.tiles(city["west"], city["south"],
                                    city["east"], city["north"],
                                    zooms=config.ZOOM)
        if (t.x, t.y) not in near_pool
        and commune.intersects(shape(mercantile.feature(t)["geometry"]))
    ]
    random.shuffle(candidates)
    return candidates[:count]


def main():
    random.seed(42)
    all_labels: dict[mercantile.Tile, list[tuple]] = {}
    backgrounds: list[mercantile.Tile] = []

    for name in COMMUNES:
        city = geocode.get_city_bbox(name)
        pools = fetch_osm_pools(city)
        labels = pool_labels_by_tile(pools)
        log.info("%s: %d OSM pools -> %d positive tiles",
                 city["short_name"], len(pools), len(labels))
        all_labels.update(labels)
        backgrounds += sample_background_tiles(
            city, {(t.x, t.y) for t in labels},
            int(len(labels) * BG_PER_POSITIVE))
        time.sleep(5)  # politeness between Overpass queries

    log.info("Total: %d positive tiles (%d boxes), %d background tiles",
             len(all_labels), sum(len(v) for v in all_labels.values()),
             len(backgrounds))

    wanted = list(all_labels) + backgrounds
    paths = download.download_tiles(wanted, TILE_CACHE)

    # Assemble YOLO layout with a train/val split
    for split in ("train", "val"):
        (OUT / split / "images").mkdir(parents=True, exist_ok=True)
        (OUT / split / "labels").mkdir(parents=True, exist_ok=True)

    n_val = n_train = 0
    for tile in wanted:
        path = paths.get(tile)
        if not path:
            continue
        split = "val" if random.random() < VAL_FRACTION else "train"
        if split == "val":
            n_val += 1
        else:
            n_train += 1
        shutil.copy2(path, OUT / split / "images" / path.name)
        lines = [f"0 {cx:.6f} {cy:.6f} {bw:.6f} {bh:.6f}"
                 for cx, cy, bw, bh in all_labels.get(tile, [])]
        (OUT / split / "labels" / f"{path.stem}.txt").write_text(
            "\n".join(lines), encoding="ascii")

    log.info("Dataset written: %d train, %d val images", n_train, n_val)

    # Combined data.yaml: IGN-native tiles + the original Roboflow set
    root = Path.cwd().as_posix()
    (Path("datasets") / "combined.yaml").write_text(f"""\
train:
  - {root}/datasets/ign_pools/train/images
  - {root}/datasets/pools/train/images
val:
  - {root}/datasets/ign_pools/val/images
  - {root}/datasets/pools/valid/images
nc: 1
names: ['pool']
""", encoding="ascii")
    log.info("Wrote datasets/combined.yaml")


if __name__ == "__main__":
    main()
