"""Phase 4b — CSV and HTML reporting.

The HTML report embeds each flagged tile with the detection box drawn in
red, next to the resolved address. Annotated copies are also written to
config.ANNOTATED_DIR so the originals stay pristine.
"""

import csv
import html
import json
import logging
from pathlib import Path

from PIL import Image, ImageDraw

import config

log = logging.getLogger(__name__)

CSV_COLUMNS = ["City", "Postcode", "Detected_Address", "Latitude",
               "Longitude", "Confidence_Score", "Image_Filename",
               "Address_Method"]


def annotate_image(image_path: str | Path, detections: list,
                   dest_dir: str | Path) -> Path:
    """Save a copy of the tile with red boxes around all detected pools."""
    dest = Path(dest_dir)
    dest.mkdir(parents=True, exist_ok=True)
    image_path = Path(image_path)
    out_path = dest / image_path.name

    with Image.open(image_path) as img:
        img = img.convert("RGB")
        draw = ImageDraw.Draw(img)
        for det in detections:
            draw.rectangle([det.x_min, det.y_min, det.x_max, det.y_max],
                           outline=(255, 0, 0), width=3)
        img.save(out_path, "JPEG", quality=90)
    return out_path


def write_csv(rows: list[dict], csv_path: str | Path = config.CSV_PATH) -> Path:
    """rows: dicts with the CSV_COLUMNS keys."""
    path = Path(csv_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    log.info("Wrote %d rows to %s", len(rows), path)
    return path


def write_html(rows: list[dict], annotated_dir: str | Path,
               html_path: str | Path = config.HTML_PATH,
               title: str = "Pool detection report") -> Path:
    path = Path(html_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    annotated_dir = Path(annotated_dir)

    cards = []
    for row in rows:
        img_rel = (annotated_dir / row["Image_Filename"]).resolve()
        cards.append(f"""
    <div class="card">
      <img src="{img_rel.as_uri()}" alt="{html.escape(row['Image_Filename'])}">
      <div class="meta">
        <p class="addr">{html.escape(row['Detected_Address'] or '(no address nearby)')}</p>
        <p>{html.escape(row['City'])} {html.escape(row['Postcode'])}</p>
        <p>lat {row['Latitude']}, lon {row['Longitude']}</p>
        <p>confidence: {row['Confidence_Score']}</p>
      </div>
    </div>""")

    doc = f"""<!doctype html>
<html lang="fr">
<head>
<meta charset="utf-8">
<title>{html.escape(title)}</title>
<style>
  body {{ font-family: system-ui, sans-serif; margin: 2rem; background: #fafafa; }}
  h1 {{ font-weight: 600; }}
  .card {{ display: flex; gap: 1.5rem; align-items: center; background: #fff;
          border-radius: 12px; padding: 1rem; margin-bottom: 1rem;
          box-shadow: 0 1px 4px rgba(0,0,0,.08); }}
  .card img {{ width: 256px; height: 256px; border-radius: 8px; }}
  .addr {{ font-size: 1.1rem; font-weight: 600; }}
  .meta p {{ margin: .25rem 0; color: #444; }}
</style>
</head>
<body>
<h1>{html.escape(title)}</h1>
<p>{len(rows)} detection(s)</p>
{''.join(cards)}
</body>
</html>"""
    path.write_text(doc, encoding="utf-8")
    log.info("Wrote HTML report to %s", path)
    return path


def write_map(rows: list[dict], commune_geojson: dict | None,
              map_path: str | Path = config.MAP_PATH,
              title: str = "Detected pools") -> Path:
    """Interactive Leaflet map: one pin per detection over IGN orthophotos.

    The base layer is the same IGN imagery the detector saw, so missed
    pools can be spotted by eye; an OSM street layer is toggleable.
    """
    path = Path(map_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    markers = json.dumps([{
        "lat": float(r["Latitude"]),
        "lon": float(r["Longitude"]),
        "label": r["Detected_Address"] or "(no address)",
        "conf": r["Confidence_Score"],
        "method": r.get("Address_Method", ""),
        "img": r["Image_Filename"],
    } for r in rows])
    boundary = json.dumps(commune_geojson) if commune_geojson else "null"

    ign_url = (config.IGN_WMTS_URL
               + "?SERVICE=WMTS&REQUEST=GetTile&VERSION=1.0.0"
               + f"&LAYER={config.IGN_LAYER}&STYLE={config.IGN_STYLE}"
               + f"&TILEMATRIXSET={config.IGN_TILEMATRIXSET}"
               + "&FORMAT=image/jpeg"
               + "&TILEMATRIX={z}&TILEROW={y}&TILECOL={x}")

    doc = f"""<!doctype html>
<html lang="fr">
<head>
<meta charset="utf-8">
<title>{html.escape(title)}</title>
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css">
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
<style>
  html, body, #map {{ height: 100%; margin: 0; }}
  .count {{ position: absolute; top: 10px; right: 10px; z-index: 1000;
           background: #fff; padding: 6px 12px; border-radius: 8px;
           font-family: system-ui, sans-serif; box-shadow: 0 1px 4px rgba(0,0,0,.3); }}
</style>
</head>
<body>
<div id="map"></div>
<div class="count">{len(rows)} pool(s) — {html.escape(title)}</div>
<script>
const markers = {markers};
const boundary = {boundary};

const ign = L.tileLayer("{ign_url}", {{
  maxZoom: 19, attribution: "IGN ORTHOPHOTOS / Geoplateforme"
}});
const osm = L.tileLayer("https://tile.openstreetmap.org/{{z}}/{{x}}/{{y}}.png", {{
  maxZoom: 19, attribution: "OpenStreetMap"
}});

const map = L.map("map", {{ layers: [ign] }});
L.control.layers({{ "IGN orthophoto": ign, "OpenStreetMap": osm }}).addTo(map);

if (boundary) {{
  const b = L.geoJSON(boundary, {{
    style: {{ color: "#d92", weight: 2, fill: false }}
  }}).addTo(map);
  map.fitBounds(b.getBounds());
}}

// Confidence bands: high = solid detection, mid/low = would have been
// discarded by a stricter threshold. Useful for threshold tuning.
function bandColor(c) {{ return c >= 0.7 ? "#1a9641" : c >= 0.45 ? "#ff8c00" : "#d7191c"; }}

const group = L.featureGroup(markers.map(m =>
  L.circleMarker([m.lat, m.lon], {{
    radius: 7, weight: 2, color: "#fff",
    fillColor: bandColor(m.conf), fillOpacity: 0.9
  }}).bindPopup(
    `<b>${{m.label}}</b><br>confidence ${{m.conf}}` +
    `<br>address via: ${{m.method}}<br><small>${{m.img}}</small>`)
)).addTo(map);
if (!boundary) map.fitBounds(group.getBounds().pad(0.1));

const legend = L.control({{ position: "bottomleft" }});
legend.onAdd = () => {{
  const div = L.DomUtil.create("div");
  div.style.cssText = "background:#fff;padding:6px 10px;border-radius:8px;" +
    "font-family:system-ui,sans-serif;font-size:13px;box-shadow:0 1px 4px rgba(0,0,0,.3)";
  div.innerHTML = '<span style="color:#1a9641">●</span> conf ≥ 0.70 ' +
    '<span style="color:#ff8c00">●</span> 0.45–0.70 ' +
    '<span style="color:#d7191c">●</span> &lt; 0.45';
  return div;
}};
legend.addTo(map);
</script>
</body>
</html>"""
    path.write_text(doc, encoding="utf-8")
    log.info("Wrote map to %s", path)
    return path
