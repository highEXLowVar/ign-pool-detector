# Training / retraining the pool model

The included `models/best.pt` was produced by the fully automated loop
below. Re-run it to improve recall in your region or to retrain from
scratch, with no manual labeling required.

## Why auto-labeling from OSM works

OSM's `leisure=swimming_pool` polygons in France are largely traced from
IGN's own BD ORTHO imagery, so they align pixel-well with the tiles this
project downloads. Projecting them onto z19 tiles yields YOLO labels on
**exactly the imagery distribution the model sees at inference**, which is
what matters. (Our first model, trained on 218 crops from other imagery,
scored 41% recall on IGN tiles; the OSM-trained one scores ~87%.)

## 1. Pick training communes

You want communes that are pool-dense and well-mapped in OSM, ideally in
the same landscape as your target area. Check candidates with:

```bash
python scripts/probe_communes.py     # edit CANDIDATES inside
```

Suburbs of large southern cities are gold (e.g. Saint-Médard-en-Jalles
near Bordeaux: 3,300+ mapped pools). Aim for 2,000+ pools total.
**Keep your target commune out of the training list** so you can measure
recall honestly.

## 2. Build the dataset

Edit `COMMUNES` at the top of `build_osm_dataset.py`, then:

```bash
python build_osm_dataset.py
```

This fetches OSM pool polygons (Overpass), downloads the matching IGN
tiles, writes YOLO labels + background tiles, and emits
`datasets/combined.yaml`. Takes ~10 min for two communes.

## 3. Train

```bash
yolo detect train model=yolov8s.pt data=datasets/combined.yaml \
     imgsz=640 epochs=100 batch=16 device=0 patience=25
```

~1 h on a modest laptop GPU (8 GB VRAM). On CPU it is slow, so use a cloud GPU.
Then deploy the best checkpoint:

```bash
copy runs\detect\train\weights\best.pt models\best.pt   # Windows
```

## 4. Measure

Run the pipeline on a held-out commune, then compare against OSM:

```bash
python main.py "Your-Test-Commune"
python scripts/check_osm_recall.py "Your-Test-Commune"
```

Recall vs OSM understates true recall slightly (some OSM pools are indoor,
demolished, or mapped offset), so ~85%+ is a strong result.

## 5. Iterate on failures

- **False positives** (ponds, tarps, blue roofs): copy those tiles into
  `datasets/ign_pools/train/images/` with an **empty** label file (hard
  negatives) and retrain.
- **Missed pools**: usually covered/green/above-ground pools. Add a
  commune where such pools are common, or hand-label a few dozen examples.
- **Threshold**: precision/recall trade-off lives in `--conf`
  (default 0.45, set in `config.py`). Look at the orange band on the map
  before deciding the model needs retraining at all.
