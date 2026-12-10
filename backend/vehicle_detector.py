"""Run vehicle-specific YOLO models without changing the PPE class schema."""

from pathlib import Path
import time

from .rules import Detection


VEHICLE_CLASS_IDS = {"truck": 1000, "forklift": 1001}


class VehicleDetector:
    def __init__(self, model_paths, device, image_size=960, model_factory=None, *, vehicle_class=None, class_outputs=None, iou=0.7):
        if model_factory is None:
            from ultralytics import YOLO
            model_factory = YOLO
        self.device = device
        self.image_size = image_size
        self.iou = iou
        self.outputs = dict(class_outputs or {name: (class_id, name) for name, class_id in VEHICLE_CLASS_IDS.items()})
        if "person" in self.outputs:
            self.outputs["forklift-operator"] = self.outputs["person"]
        self.models = []
        self.names = {}
        for path in map(Path, model_paths):
            if not path.is_file():
                continue
            model = model_factory(str(path))
            if model.task != "detect":
                raise ValueError(f"Vehicle model {path.name} must be an object detector")
            classes = {}
            for key, name in model.names.items():
                normalized = str(name).strip().lower().replace("_", "-").replace(" ", "-")
                if normalized in self.outputs and (vehicle_class is None or normalized == vehicle_class):
                    classes[int(key)] = normalized
                    class_id, display_name = self.outputs[normalized]
                    self.names[class_id] = display_name
            if class_outputs and not set(class_outputs).issubset(classes.values()):
                raise ValueError(f"Unexpected classes in recording model {path.name}")
            if not classes:
                raise ValueError(f"Vehicle model {path.name} does not have the {vehicle_class or 'truck or forklift'} class")
            self.models.append((model, classes))
        if class_outputs and not self.models:
            raise ValueError("The recording model could not be loaded")

    def predict(self, frame, confidence):
        height, width = frame.shape[:2]
        started = time.perf_counter()
        detections = []
        for model, classes in self.models:
            result = model.predict(frame, conf=confidence, iou=self.iou, imgsz=self.image_size, device=self.device,
                                   classes=list(classes), max_det=100, verbose=False)[0]
            if result.boxes is None:
                continue
            for row in result.boxes.data.cpu().tolist():
                x1, y1, x2, y2, score, class_id = row[:6]
                name = classes.get(int(class_id))
                box = (max(0, x1 / width), max(0, y1 / height),
                       min(1, x2 / width), min(1, y2 / height))
                if name and box[2] > box[0] and box[3] > box[1]:
                    output_id, output_name = self.outputs[name]
                    detections.append(Detection(output_id, output_name, float(score), box,
                                                operator_candidate=name == "forklift-operator"))
        return detections, (time.perf_counter() - started) * 1000
