"""Phase 3 — swimming-pool detection with YOLOv8 (ultralytics).

IMPORTANT — model weights:
The stock COCO-pretrained YOLOv8 weights (yolov8n.pt etc.) contain NO
swimming-pool class, so they are useless here. You must supply a custom
fine-tuned model at config.MODEL_PATH ("models/best.pt"). See TRAINING.md
for how to fine-tune one on an aerial-pool dataset.

If no custom model is found the pipeline still runs (download + reporting
machinery can be tested) but emits zero detections and a loud warning.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

import config

log = logging.getLogger(__name__)


@dataclass
class Detection:
    """One detected pool inside one tile image."""
    image_path: Path
    confidence: float
    # Bounding box in pixel coordinates (origin = top-left of the tile)
    x_min: float
    y_min: float
    x_max: float
    y_max: float

    @property
    def center(self) -> tuple[float, float]:
        return ((self.x_min + self.x_max) / 2, (self.y_min + self.y_max) / 2)


class PoolDetector:
    def __init__(self, model_path: str | Path = config.MODEL_PATH,
                 conf_threshold: float = config.CONFIDENCE_THRESHOLD):
        self.conf_threshold = conf_threshold
        self.model = None
        self._pool_class_ids: set[int] = set()

        model_path = Path(model_path)
        if not model_path.exists():
            log.warning(
                "No model at %s — running WITHOUT detection. "
                "Fine-tune YOLOv8 on an aerial pool dataset (see TRAINING.md) "
                "and place the weights there.", model_path)
            return

        from ultralytics import YOLO  # heavy import, only when needed
        self.model = YOLO(str(model_path))

        # Identify which class index/indices mean "pool" in this model.
        names = self.model.names  # {id: name}
        self._pool_class_ids = {
            i for i, n in names.items()
            if n.lower().replace(" ", "_") in config.POOL_CLASS_NAMES
        }
        if not self._pool_class_ids:
            # Single-class custom models: treat the only class as "pool".
            if len(names) == 1:
                self._pool_class_ids = set(names)
            else:
                log.warning("Model classes %s contain no pool class; "
                            "no detections will match.", names)

    def detect(self, image_path: str | Path) -> list[Detection]:
        """Run inference on one tile image, return pool detections."""
        if self.model is None:
            return []

        results = self.model.predict(
            source=str(image_path),
            conf=self.conf_threshold,
            verbose=False,
        )

        detections = []
        for result in results:
            for box in result.boxes:
                if int(box.cls) not in self._pool_class_ids:
                    continue
                x_min, y_min, x_max, y_max = box.xyxy[0].tolist()
                detections.append(Detection(
                    image_path=Path(image_path),
                    confidence=float(box.conf),
                    x_min=x_min, y_min=y_min, x_max=x_max, y_max=y_max,
                ))
        return detections
