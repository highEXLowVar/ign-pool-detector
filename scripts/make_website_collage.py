"""Build the parkhouse.fr project-card collage: two annotated IGN tiles
with fictional address/coordinate labels for illustration purposes."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PIL import Image, ImageDraw, ImageFont

from pool_detector.detect import PoolDetector

# The website renders the card image ~250 px wide, so each half of the
# collage shows at ~125 px... we crop tight around the pool and use large
# fonts so labels stay legible after the downscale.
CROP = 180        # source pixels taken around the pool (of 256)
SIZE = 512        # each crop is upscaled to this
TILES = [
    ("output/tiles/tile_19_260852_188683.jpg",
     "12 Allée des Pins", "44.7301° N, 0.8624° W"),
    ("output/tiles/tile_19_260847_188663.jpg",
     "7 Chemin des Vignes", "44.7286° N, 0.8691° W"),
]
OUT = Path(r"C:\Users\hugo\PROJECTS\parkhouse.fr\public\pool-detection.jpg")

font_label = ImageFont.truetype("C:/Windows/Fonts/arialbd.ttf", 34)
font_sub = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 27)

detector = PoolDetector()
canvas = Image.new("RGB", (SIZE * 2 + 12, SIZE), (255, 255, 255))

for i, (tile_path, address, coords) in enumerate(TILES):
    detections = detector.detect(tile_path)
    best = max(detections, key=lambda d: d.confidence)
    cx, cy = best.center

    # Crop window around the pool, biased down so the label fits above
    left = min(max(cx - CROP / 2, 0), 256 - CROP)
    top = min(max(cy - CROP / 3, 0), 256 - CROP)
    scale = SIZE / CROP
    img = Image.open(tile_path).convert("RGB").crop(
        (left, top, left + CROP, top + CROP)).resize(
        (SIZE, SIZE), Image.LANCZOS)
    draw = ImageDraw.Draw(img)

    box = [(best.x_min - left) * scale, (best.y_min - top) * scale,
           (best.x_max - left) * scale, (best.y_max - top) * scale]
    draw.rectangle(box, outline=(230, 30, 30), width=5)

    # Label card above the box (below it if too close to the top edge)
    pad = 14
    w1 = draw.textlength(address, font=font_label)
    w2 = draw.textlength(coords, font=font_sub)
    lw, lh = max(w1, w2) + 2 * pad, 88
    lx = min(max(box[0] - 8, 8), SIZE - lw - 8)
    ly = box[1] - lh - 16 if box[1] - lh - 16 > 8 else box[3] + 16
    draw.rounded_rectangle([lx, ly, lx + lw, ly + lh], radius=12,
                           fill=(255, 255, 255), outline=(230, 30, 30),
                           width=2)
    draw.text((lx + pad, ly + 8), address, fill=(20, 20, 20),
              font=font_label)
    draw.text((lx + pad, ly + 48), coords, fill=(90, 90, 90), font=font_sub)
    # Connector from label to box
    draw.line([lx + 30, ly + lh if ly < box[1] else ly,
               box[0] + 14, box[1] if ly < box[1] else box[3]],
              fill=(230, 30, 30), width=3)

    canvas.paste(img, (i * (SIZE + 12), 0))

canvas.save(OUT, "JPEG", quality=90)
print(f"saved {OUT} ({canvas.size[0]}x{canvas.size[1]})")
