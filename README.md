# Mapping swimming pools in French aerial photographs

A local business that sells pool-cleaning robots wanted to know which neighbourhoods were worth advertising in. I built a detector that takes a French commune name or postcode and marks likely pools on a map. The report includes the aerial photograph behind each detection so the business can check what the model found.

## Training and testing

I trained a YOLOv8s detector on about 4,600 pool examples. For most of the labels, I took swimming pool outlines from OpenStreetMap and projected them onto aerial photographs from IGN, the French national mapping agency. The training images then came from the same source as the photographs the detector would search.

I tested the detector in my local village, which I had left out of training. At the default confidence threshold of 0.45, it found about 87% of the pools mapped in OpenStreetMap there. The [evaluation script](scripts/check_osm_recall.py) counts a mapped pool as found if a detection lies within 20 metres of its centre. That measures recall against a mapped list in one commune. It does not tell me how many of the other detections are pools: some are absent from OpenStreetMap and some may be false positives.

The trained weights are in `models/best.pt`. [TRAINING.md](TRAINING.md) describes how to build labels and retrain the model.

## Run a scan

```bash
git clone https://github.com/highEXLowVar/ign-pool-detector.git
cd ign-pool-detector
python -m pip install -r requirements.txt
python main.py "Biarritz" --dry-run
python main.py "Biarritz"
```

The dry run looks up the commune boundary and nearby buildings, then reports the number of image tiles without downloading the photographs. By default the scan skips tiles away from buildings. Use `--no-building-filter` to include them, or `--max-tiles 100` for a small test. `python main.py --help` lists the other options. Downloaded images stay in `output/tiles/` for later runs. Keep the request delays in place when using the public services.

## Reading the results

Open `output/map.html` for the distribution across the commune, or `output/report.html` to inspect individual photographs with the detected pools outlined. The CSV at `output/detections.csv` contains the coordinates, confidence score, source image and address match for each detection. The detector keeps the higher-scoring result when two detections fall within 15 metres of one another. This removes duplicates at tile edges, but can also merge two pools close together.

A pool is often nearer a neighbour's address point than its own. The address lookup checks whether one of the nearby points in the Base Adresse Nationale falls inside the same cadastral parcel as the detection. `Address_Method` records what happened:

| Value | Meaning |
|---|---|
| `parcel` | An address point falls on the same parcel. |
| `nearest` | No same-parcel match was available. The nearest point may belong to a neighbour. |
| `none` | The lookup returned no address. |

The map describes what was visible when the area was photographed. A pool built since then will be missing; an indoor pool or one hidden by trees may never be visible from above. I would use the map to compare neighbourhoods rather than treat a pin as proof that a particular household owns a pool.

## Sources and licence

IGN supplies the aerial imagery, building footprints and cadastral parcels. Address points come from the Base Adresse Nationale. The commune lookup uses Nominatim, and the training outlines come from © OpenStreetMap contributors (ODbL). The [MIT licence](LICENSE) covers the code.
