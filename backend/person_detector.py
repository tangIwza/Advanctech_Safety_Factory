"""Use a general object detector for people without changing PPE class IDs."""
from pathlib import Path
import time

from .rules import Detection, classify_name


class PersonDetector:
    def __init__(self, path, device, image_size, output_class_id, output_class_name, model_factory=None):
        path = Path(path)
        if model_factory is None:
            from ultralytics import YOLO
            model_factory = YOLO
        self.model = model_factory(str(path))
        if self.model.task != "detect":
            raise ValueError(f"Person model {path.name} must be an object detector")
        self.class_ids = [int(key) for key, name in self.model.names.items() if classify_name(str(name)) == "person"]
        if not self.class_ids:
            raise ValueError(f"Person model {path.name} has no person class")
        self.device, self.image_size = device, image_size
        self.output_class_id, self.output_class_name = output_class_id, output_class_name

    def predict(self, frame, confidence):
        height, width = frame.shape[:2]
        started = time.perf_counter()
        result = self.model.predict(frame, conf=confidence, imgsz=self.image_size, device=self.device,
                                    classes=self.class_ids, iou=0.45, max_det=100, verbose=False)[0]
        detections = []
        if result.boxes is not None:
            for row in result.boxes.data.cpu().tolist():
                x1, y1, x2, y2, score, class_id = row[:6]
                if int(class_id) not in self.class_ids:
                    continue
                box = (max(0, x1 / width), max(0, y1 / height),
                       min(1, x2 / width), min(1, y2 / height))
                if box[2] > box[0] and box[3] > box[1]:
                    detections.append(Detection(self.output_class_id, self.output_class_name, float(score), box))
        return detections, (time.perf_counter() - started) * 1000
