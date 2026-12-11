"""Refine clip-trained YOLO proposals using the appearance of the labelled PPE."""
import time

import cv2
import numpy as np

from .rules import area, intersection, iou
from .vehicle_detector import VehicleDetector


_EYE_HOG = cv2.HOGDescriptor((32, 24), (16, 16), (8, 8), (8, 8), 9)


def proposal_features(frame, detection):
    height, width = frame.shape[:2]
    x, y, right, bottom = detection.bbox
    crop = frame[int(y * height):max(int(y * height) + 1, round(bottom * height)),
                 int(x * width):max(int(x * width) + 1, round(right * width))]
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    cells = cv2.resize(gray, (5, 4), interpolation=cv2.INTER_AREA).flatten() / 255.
    features = np.r_[detection.confidence, right - x, bottom - y, cells]
    if detection.class_name == "glasses":
        # Include the lower lens edge when a YOLO proposal covers mostly hair and brows.
        margin = max(2, round((bottom - y) * height * .4))
        context = frame[max(0, int(y * height) - margin):min(height, round(bottom * height) + margin),
                        max(0, int(x * width) - margin):min(width, round(right * width) + margin)]
        patch = cv2.resize(cv2.cvtColor(context, cv2.COLOR_BGR2GRAY), (32, 24), interpolation=cv2.INTER_AREA)
        features = np.r_[features, _EYE_HOG.compute(patch).ravel()]
    return features


class GlassesDetector(VehicleDetector):
    def __init__(self, weights, device, outputs):
        super().__init__([weights], device, image_size=640, class_outputs=outputs, iou=.45)
        model, _ = self.models[0]
        self.heads = {name: np.asarray(params) for name, params in model.ckpt["proposal_heads"].items()}

    def predict(self, frame, confidence):
        start = time.perf_counter()
        proposals, _ = super().predict(frame, .015)
        accepted = []
        for item in proposals:
            params = self.heads[item.class_name]
            logit = proposal_features(frame, item) @ params[:-1] + params[-1]
            item.confidence = float(1 / (1 + np.exp(-np.clip(logit, -40, 40))))
            if item.confidence >= confidence:
                accepted.append(item)
        detections = []
        for item in sorted(accepted, key=lambda det: det.confidence, reverse=True):
            if not any(other.class_id == item.class_id and iou(other.bbox, item.bbox) > .4 for other in detections):
                detections.append(item)
        people = [d for d in detections if d.class_name == "person"]
        worn = {}
        for item in detections:
            if item.class_name != "glasses" or not people:
                continue
            owner = max(range(len(people)), key=lambda i: intersection(people[i].bbox, item.bbox))
            if intersection(people[owner].bbox, item.bbox) >= .5 * area(item.bbox):
                worn.setdefault(owner, item)
        return people + list(worn.values()), (time.perf_counter() - start) * 1000
