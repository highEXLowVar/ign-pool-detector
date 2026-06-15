"""Compare pool sizes between the training dataset and IGN inference tiles.

YOLO tolerates ~0.5-1.5x scale variation via augmentation; a larger gap
between training and inference object sizes collapses recall.
"""

import glob
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# Training set: normalized widths/heights from YOLO label files.
train_w, train_h = [], []
for path in glob.glob("datasets/pools/train/labels/*.txt"):
    with open(path) as f:
        for line in f:
            parts = line.split()
            if len(parts) == 5:
                train_w.append(float(parts[3]))
                train_h.append(float(parts[4]))

print(f"training pools: {len(train_w)}")
print(f"  normalized width:  median {statistics.median(train_w):.3f}, "
      f"mean {statistics.mean(train_w):.3f}")
print(f"  normalized height: median {statistics.median(train_h):.3f}, "
      f"mean {statistics.mean(train_h):.3f}")

# Detected pools on IGN tiles: box sizes from this run, via the model.
from pool_detector.detect import PoolDetector

det = PoolDetector(conf_threshold=0.25)
ign_w = []
for path in sorted(glob.glob("output/annotated/*.jpg"))[:60]:
    src = path.replace("annotated", "tiles")
    for d in det.detect(src):
        ign_w.append((d.x_max - d.x_min) / 256)

print(f"\nIGN-detected pools (sample {len(ign_w)}):")
print(f"  normalized width: median {statistics.median(ign_w):.3f}, "
      f"mean {statistics.mean(ign_w):.3f}")
print(f"\nscale ratio (train/IGN, median widths): "
      f"{statistics.median(train_w) / statistics.median(ign_w):.1f}x")
