"""IGN pool-detection pipeline — orchestrator.

Usage:
    python main.py "Avignon, France"
    python main.py 84000 --max-tiles 200
    python main.py "Lourmarin" --dry-run          # grid size estimate only
    python main.py "Lourmarin" --model models/best.pt --conf 0.7

Pipeline: city -> bbox (Nominatim) -> z19 tile grid (mercantile)
       -> IGN WMTS orthophotos -> YOLOv8 inference -> pixel->GPS
       -> BAN reverse geocoding -> CSV + HTML report.

Data sources are exclusively official French open data (IGN Géoplateforme,
Base Adresse Nationale). No personal data is collected or stored.
"""

import argparse
import logging
import sys

import requests

import config
from pool_detector import (buildings, geocode, tiles, download, detect,
                           reverse_geocode, report)

log = logging.getLogger("pipeline")


def parse_args(argv=None):
    p = argparse.ArgumentParser(description="Detect swimming pools on IGN "
                                            "orthophotos for a French city.")
    p.add_argument("city", help="City name or postcode (e.g. 'Avignon' or 84000)")
    p.add_argument("--zoom", type=int, default=config.ZOOM)
    p.add_argument("--max-tiles", type=int, default=None,
                   help="Cap the number of tiles (useful for testing)")
    p.add_argument("--model", default=config.MODEL_PATH,
                   help="Path to fine-tuned YOLOv8 weights (best.pt)")
    p.add_argument("--conf", type=float, default=config.CONFIDENCE_THRESHOLD)
    p.add_argument("--delay", type=float, default=config.TILE_DOWNLOAD_DELAY,
                   help="Seconds between tile downloads")
    p.add_argument("--dry-run", action="store_true",
                   help="Only report grid size, download nothing")
    p.add_argument("--strict-city", action="store_true",
                   help="Drop detections whose BAN city differs from the "
                        "requested commune (border tiles overlap neighbours)")
    p.add_argument("--no-clip", action="store_true",
                   help="Skip commune-polygon clipping, scan the full bbox")
    p.add_argument("--no-building-filter", action="store_true",
                   help="Scan all tiles instead of only those near BD TOPO "
                        "building footprints")
    return p.parse_args(argv)


def dedupe_detections(geo: list[dict], radius_m: float) -> list[dict]:
    """Merge duplicate detections of the same pool (e.g. a pool straddling
    a tile boundary detected in both tiles). Keeps the highest-confidence
    detection within each radius_m cluster."""
    kept: list[dict] = []
    for g in sorted(geo, key=lambda g: g["det"].confidence, reverse=True):
        if all(tiles.haversine_m(g["lon"], g["lat"], k["lon"], k["lat"])
               > radius_m for k in kept):
            kept.append(g)
    return kept


def main(argv=None) -> int:
    args = parse_args(argv)
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s")

    # --- Phase 1: bounding box + grid ---
    city = geocode.get_city_bbox(args.city)
    log.info("Resolved %r -> %s", args.city, city["name"])
    log.info("BBox: S=%.5f N=%.5f W=%.5f E=%.5f",
             city["south"], city["north"], city["west"], city["east"])

    grid = tiles.tiles_for_bbox(city["west"], city["south"],
                                city["east"], city["north"], zoom=args.zoom)
    if not args.no_clip:
        grid = tiles.filter_tiles_to_geometry(grid, city.get("geojson"))
    if not args.no_building_filter:
        try:
            footprints = buildings.fetch_buildings(
                city["west"], city["south"], city["east"], city["north"])
        except Exception as exc:
            footprints = []
            log.warning("BD TOPO WFS failed (%s)", exc)
        if footprints:
            grid = buildings.filter_tiles_near_buildings(
                grid, footprints, zoom=args.zoom)
        else:
            log.warning("No building footprints — scanning all tiles")
    log.info("Grid: %d tiles at zoom %d (~%.1f MB, ~%.0f min at %.1fs/tile)",
             len(grid), args.zoom, len(grid) * 0.025,
             len(grid) * args.delay / 60, args.delay)

    if args.max_tiles and len(grid) > args.max_tiles:
        log.warning("Capping grid to first %d tiles (--max-tiles)", args.max_tiles)
        grid = grid[:args.max_tiles]

    if args.dry_run:
        print(f"{len(grid)} tiles would be downloaded for {city['name']}")
        return 0

    # --- Phase 2: download imagery ---
    paths = download.download_tiles(grid, config.TILES_DIR, delay=args.delay)
    log.info("%d/%d tiles on disk", len(paths), len(grid))

    # --- Phase 3: detection ---
    detector = detect.PoolDetector(model_path=args.model, conf_threshold=args.conf)
    flagged: list[tuple] = []  # (tile, Detection)
    for i, (tile, path) in enumerate(paths.items(), 1):
        for det in detector.detect(path):
            flagged.append((tile, det))
        if i % 100 == 0:
            log.info("Inference: %d/%d tiles, %d detections so far",
                     i, len(paths), len(flagged))
    log.info("Detection done: %d pool(s) found", len(flagged))

    # --- Phase 4: geolocate, dedupe, reverse-geocode, report ---
    geo = []
    for tile, det in flagged:
        px, py = det.center
        lon, lat = tiles.pixel_to_lonlat(tile, px, py)
        geo.append({"tile": tile, "det": det, "lon": lon, "lat": lat})

    deduped = dedupe_detections(geo, radius_m=config.DEDUP_RADIUS_M)
    if len(deduped) < len(geo):
        log.info("Deduplicated %d -> %d detections (same pool seen in "
                 "adjacent tiles)", len(geo), len(deduped))

    session = requests.Session()
    session.headers["User-Agent"] = config.USER_AGENT

    rows = []
    for i, g in enumerate(deduped, 1):
        addr = reverse_geocode.reverse_geocode_precise(session, g["lon"], g["lat"])
        rows.append({
            "City": addr["city"],
            "Postcode": addr["postcode"],
            "Detected_Address": addr["label"],
            "Latitude": round(g["lat"], 7),
            "Longitude": round(g["lon"], 7),
            "Confidence_Score": round(g["det"].confidence, 3),
            "Image_Filename": g["det"].image_path.name,
            "Address_Method": addr["method"],
        })
        if i % 25 == 0:
            log.info("Reverse geocoding: %d/%d", i, len(deduped))

    if args.strict_city:
        target = city["short_name"].casefold()
        before = len(rows)
        keep_idx = [i for i, r in enumerate(rows)
                    if r["City"].casefold() == target]
        rows = [rows[i] for i in keep_idx]
        deduped = [deduped[i] for i in keep_idx]
        log.info("Strict city filter (%s): %d -> %d detections",
                 city["short_name"], before, len(rows))

    # Annotate each flagged tile once, with all its (kept) boxes.
    by_image: dict = {}
    for g in deduped:
        by_image.setdefault(g["det"].image_path, []).append(g["det"])
    for image_path, dets in by_image.items():
        report.annotate_image(image_path, dets, config.ANNOTATED_DIR)

    report.write_csv(rows)
    report.write_html(rows, config.ANNOTATED_DIR,
                      title=f"Pool detection — {city['name']}")
    report.write_map(rows, city.get("geojson"),
                     title=city["short_name"])
    print(f"\nDone: {len(rows)} detection(s).")
    print(f"  CSV : {config.CSV_PATH}")
    print(f"  HTML: {config.HTML_PATH}")
    print(f"  Map : {config.MAP_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
