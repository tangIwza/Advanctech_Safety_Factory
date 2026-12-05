"""Independent industrial fire/smoke model; PPE class IDs remain unchanged."""
from pathlib import Path
import time

from .rules import Detection

FIRE_CLASS_IDS = {"fire": 2000, "smoke": 2001}


class FireSmokeDetector:
    def __init__(self, path, device, image_size=640, model_factory=None):
        path = Path(path)
        if not path.is_file():
            raise ValueError("Missing fire and smoke model weights. See docs/FIRE_SMOKE.md.")
        if model_factory is None:
            from ultralytics import YOLO
            model_factory = YOLO
        self.model = model_factory(str(path))
        if self.model.task != "detect":
            raise ValueError("Fire/smoke model must be an object detector")
        self.classes = {int(key): str(name).strip().lower() for key, name in self.model.names.items()}
        if set(self.classes.values()) != set(FIRE_CLASS_IDS):
            raise ValueError("Fire/smoke checkpoint must contain fire and smoke classes")
        self.device, self.image_size = device, image_size

    def predict(self, frame, confidence, smoke_confidence=0.35):
        height, width = frame.shape[:2]
        started = time.perf_counter()
        fire_threshold = max(0.35, confidence)
        smoke_threshold = max(0.35, confidence, smoke_confidence)
        result = self.model.predict(frame, conf=fire_threshold, imgsz=self.image_size,
                                    device=self.device, max_det=100, verbose=False)[0]
        detections = []
        if result.boxes is not None:
            for x1, y1, x2, y2, score, cls, *_ in result.boxes.data.cpu().tolist():
                name = self.classes.get(int(cls))
                box = (max(0, x1 / width), max(0, y1 / height), min(1, x2 / width), min(1, y2 / height))
                if name and score >= (smoke_threshold if name == 'smoke' else fire_threshold) and box[2] > box[0] and box[3] > box[1]:
                    detections.append(Detection(FIRE_CLASS_IDS[name], name, float(score), box))
        return detections, (time.perf_counter() - started) * 1000
