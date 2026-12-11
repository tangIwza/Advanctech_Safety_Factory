import hashlib
import json
import logging
import os
from pathlib import Path
import time

import numpy as np
import torch

from .rules import Detection, classify_name
from .devices import resolve_device
from .person_detector import PersonDetector
from .glove_appearance import GloveAppearance

logger = logging.getLogger(__name__)


class Detector:
    def __init__(self, settings):
        config = settings.data_dir / "ultralytics"
        config.mkdir(parents=True, exist_ok=True)
        os.environ.setdefault("YOLO_CONFIG_DIR", str(config))
        os.environ.setdefault("YOLO_OFFLINE", "true")
        from ultralytics import YOLO

        if not settings.model_path.is_file():
            raise FileNotFoundError(f"Model not found: {settings.model_path}")
        self.model = YOLO(str(settings.model_path))
        if self.model.task != "detect":
            raise ValueError("best.pt must be a YOLO detection model")
        names = self.model.names
        self.names = {int(key): str(value) for key, value in names.items()}
        if len(self.names) != 10:
            raise ValueError(f"Expected the custom ten-class checkpoint, found {len(self.names)} classes")
        self.person_ids = {key for key, name in self.names.items() if classify_name(name) == "person"}
        self.ppe_ids = {key for key, name in self.names.items() if classify_name(name) == "ppe"}
        if not self.person_ids:
            raise ValueError("No person/human/worker class found in model.names")
        self.settings = settings
        self.device = resolve_device(settings.device)
        self.device_name = torch.cuda.get_device_name(self.device) if self.device.type == "cuda" else "CPU"
        self.person_detector = None
        if settings.person_model_path.is_file():
            person_id = min(self.person_ids)
            self.person_detector = PersonDetector(settings.person_model_path, self.device, settings.image_size,
                                                  person_id, self.names[person_id])
        else:
            logger.warning("Person model %s is missing; using the PPE checkpoint for people", settings.person_model_path)
        self.glove_path = settings.model_path.with_suffix(".gloves.pt")
        self.glove_model = None
        self.glove_appearance = None
        self.base_outputs = {key: key for key in self.names}
        if self.glove_path.is_file():
            self.glove_model = YOLO(str(self.glove_path))
            if self.glove_model.task != "detect" or self.glove_model.names != {0: "gloves"}:
                raise ValueError(f"{self.glove_path.name} must detect only gloves")
            self.glove_image_size = int(self.glove_model.ckpt.get("glove_image_size", settings.image_size))
            if "glove_appearance" in self.glove_model.ckpt:
                self.glove_appearance = GloveAppearance(self.glove_model.ckpt["glove_appearance"])
            self.glove_id, = [key for key, name in self.names.items() if name == "gloves"]
            del self.base_outputs[self.glove_id]
        self.sha256 = hashlib.sha256(settings.model_path.read_bytes()).hexdigest()
        self.training = None
        sidecar = settings.model_path.with_suffix(".metadata.json")
        if sidecar.exists():
            value = json.loads(sidecar.read_text(encoding="utf-8"))
            if value.get("sha256") == self.sha256:
                self.training = value
        # Validate the configured device and initialize inference before readiness.
        self.predict(np.zeros((settings.image_size, settings.image_size, 3), dtype=np.uint8), 0.25)

    def info(self):
        palette = ["#3b82f6", "#8b5cf6", "#06b6d4", "#64748b", "#d946ef", "#14b8a6", "#22c55e", "#f97316", "#6366f1", "#eab308"]
        return {
            "model_name": self.settings.model_path.name, "sha256": self.sha256,
            "device": str(self.device), "device_name": self.device_name, "class_count": len(self.names),
            "classes": [{"id": key, "name": name, "kind": classify_name(name), "color": palette[key % len(palette)]}
                        for key, name in self.names.items()],
            "person_class_ids": sorted(self.person_ids), "ppe_class_ids": sorted(self.ppe_ids),
            "person_model": {"model_name": self.settings.person_model_path.name,
                             "loaded": self.person_detector is not None},
            "glove_model": {"model_name": self.glove_path.name, "loaded": self.glove_model is not None},
            "training": self.training,
        }

    def _predict_boxes(self, model, frame, confidence, outputs, iou, image_size, appearance=None):
        height, width = frame.shape[:2]
        result = model.predict(frame, conf=confidence, iou=iou, imgsz=image_size,
                               classes=list(outputs), device=self.device, max_det=100, verbose=False)[0]
        detections = []
        if result.boxes is not None:
            for row in result.boxes.data.cpu().tolist():
                x1, y1, x2, y2, score, detected_id = row[:6]
                class_id = outputs.get(int(detected_id))
                box = (max(0, x1 / width), max(0, y1 / height), min(1, x2 / width), min(1, y2 / height))
                if class_id is None or box[2] <= box[0] or box[3] <= box[1]:
                    continue
                if appearance is not None and appearance.score(frame, (x1,y1,x2,y2)) < appearance.cutoff:
                    continue
                detections.append(Detection(class_id, self.names[class_id], float(score), box))
        return detections

    def predict(self, frame, confidence, *, include_people=True, excluded_ppe=frozenset()):
        start = time.perf_counter()
        outputs = {k: v for k, v in self.base_outputs.items() if v not in excluded_ppe}
        detections = self._predict_boxes(self.model, frame, confidence, outputs, .70, self.settings.image_size)
        if self.person_detector or not include_people:
            detections = [item for item in detections if item.class_id not in self.person_ids]
        if self.glove_model is not None and self.glove_id not in excluded_ppe:
            gloves = self._predict_boxes(self.glove_model, frame, confidence, {0: self.glove_id}, .45, self.glove_image_size, self.glove_appearance)
            detections.extend(gloves)
        if self.person_detector and include_people:
            people, _ = self.person_detector.predict(frame, confidence)
            detections.extend(people)
        return detections, (time.perf_counter() - start) * 1000
