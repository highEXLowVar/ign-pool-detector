# 🏊 IGN Pool Detector

Map the swimming pools of any French city from official aerial imagery.

Originally built for a local pool-maintenance business that wanted to know
which neighbourhoods to focus on: give the pipeline a commune name or
postcode and it downloads IGN orthophotos, runs a fine-tuned YOLOv8 model,
and produces a market map of every pool in town: an interactive map, an
HTML report, and a CSV (locations resolved against the open cadastre and
national address base).

Everything runs on official French open data, and the output contains
nothing that isn't already public. No personal data is touched.

**No setup beyond `pip install`.** The trained model is included in the
repo and the imagery/geocoding services are free French open-data APIs that
require no account or key.

## Quickstart

```bash
git clone <this-repo>
cd ign-pool-detector
pip install -r requirements.txt

# Always dry-run first to see how big the job is:
python main.py "Biarritz" --dry-run

python main.py "Biarritz"
```

Outputs land in `output/`:

| File | Contents |
|---|---|
| `detections.csv` | City, Postcode, Detected_Address, Latitude, Longitude, Confidence_Score, Image_Filename, Address_Method |
| `map.html` | Interactive map, one pin per pool over IGN imagery, coloured by confidence |
| `report.html` | Each detection's image crop (pool boxed in red) next to its address |
| `tiles/` | Raw imagery cache (re-runs are free; delete to reclaim disk) |

A GPU makes inference ~10x faster but is optional. CPU works fine for
small communes. Typical runtime for a mid-size commune: 5 to 15 minutes,
dominated by polite-rate imagery download.

## How it works

```
city name ──► Nominatim ──► commune polygon
                                │ clip + BD TOPO building filter
                                ▼            (skips ~90% of rural tiles)
                       z19 tile grid ──► IGN WMTS orthophotos (~30 cm/px)
                                │
                                ▼
                       YOLOv8 inference ──► dedupe across tile boundaries
                                │
                                ▼
                 cadastral parcel lookup (IGN apicarto)
                                │
                                ▼
            BAN address *inside the pool's parcel* ──► CSV / map / report
```

Everything runs against official French open services: IGN Géoplateforme
(imagery, building footprints, cadastre) and the Base Adresse Nationale.
Requests are rate-limited with delays and retry/backoff baked in, so please
keep them that way.

## The model

`models/best.pt` is YOLOv8s fine-tuned on ~4,600 pool instances, most of
them **auto-labeled**: OpenStreetMap `leisure=swimming_pool` polygons
projected onto the same IGN tiles the detector sees at inference
(`build_osm_dataset.py`). Measured on a held-out commune never used in
training (Sainte-Hélène, Gironde): **~87% recall against OSM ground truth**
at the default confidence threshold of 0.45, with high precision down to
the threshold.

Want better recall in your region, or a fresh model? The training loop is
fully automated. See [TRAINING.md](TRAINING.md). Pick a couple of
well-OSM-mapped communes near yours, run `build_osm_dataset.py`, train,
done (~2 h on a modest GPU).

## CLI options

```
python main.py <city-or-postcode>
  --dry-run        only report grid size, download nothing
  --conf 0.45      detection confidence threshold
  --strict-city    drop detections in neighbouring communes (border tiles)
  --no-clip        scan the full bounding box, not just the commune polygon
  --max-tiles N    cap tile count (for testing)
  --delay 0.2      per-worker seconds between tile downloads
  --zoom 19        tile zoom level
```

`regeocode.py "<city>"` re-runs addressing + reports on an existing
`detections.csv` without re-downloading or re-detecting. `scripts/` holds
diagnostic tools (recall measurement vs OSM, scale analysis, etc.).

## Accuracy caveats

- **Addresses**: `Address_Method` = `parcel` means the address point sits in
  the same cadastral parcel as the pool (reliable); `nearest` is a fallback
  that can name a neighbour; `none` means no address nearby.
- IGN orthophotos are 1 to 3 years old depending on the département, so
  pools built since won't appear, and demolished ones will.
- Indoor pools, fully covered pools, and pools under dense trees are missed.
- Nominatim bbox→polygon matching occasionally includes border slivers of
  neighbouring communes; use `--strict-city` if that matters to you.

## Data licenses & responsible use

- Imagery, buildings, cadastre: IGN Géoplateforme, Licence Ouverte 2.0.
- Addresses: Base Adresse Nationale, Licence Ouverte 2.0.
- Training labels derived from © OpenStreetMap contributors (ODbL).
- Code: MIT.

Designed for GDPR compatibility: the output contains only what is visible
on public aerial imagery plus already-public address points. No names, no
contact details, no personal data of any kind is collected or inferred.
Intended for legitimate uses like market analysis by pool-service
businesses. You remain responsible for using the results lawfully (GDPR or
otherwise) in your jurisdiction. Be kind to the public APIs: the built-in
rate limits exist on purpose.
