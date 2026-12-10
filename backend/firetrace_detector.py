"""Fuse the CNC clip detector with supervised local appearance estimates."""
import time
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from .rules import Detection, iou
from .vehicle_detector import VehicleDetector


def features(image, roi):
    x1, y1, x2, y2 = roi
    patch = cv2.resize(image[y1:y2, x1:x2], (32, 32), interpolation=cv2.INTER_AREA)
    return patch.flatten()


def foreground_center(strip, backgrounds):
    # Select background examples using the least changed half of the columns.
    # In this entrance the two people overlap below the line of sight.
    patch = strip.astype(np.float32)
    error = np.abs(backgrounds - patch).mean(axis=(1, 3))
    half = max(1, error.shape[1] // 2)
    distance = np.partition(error, half-1, axis=1)[:, :half].mean(axis=1)
    nearest = np.argsort(distance)[:5]
    background = np.median(backgrounds[nearest], axis=0)
    darker = np.maximum(0, (background - patch).mean(axis=2)).mean(axis=0)
    weight = np.maximum(darker-18, 0)
    if weight.sum() < 90:
        return None
    return float(np.arange(weight.size) @ weight / weight.sum())


@dataclass
class Region:
    name: str
    roi: np.ndarray
    samples: np.ndarray
    sigma: float
    cutoff: float
    presence: np.ndarray
    positives: np.ndarray
    offsets: np.ndarray
    center: np.ndarray
    entrance: tuple | None = None

    def estimate(self, image):
        patch = features(image, self.roi).astype(np.float32).reshape(1, -1)
        distances, _ = cv2.batchDistance(self.samples, patch, cv2.CV_32F, normType=cv2.NORM_L2SQR, K=1)
        distances = distances[:, 0] / (patch.size * 255.0**2)
        similarities = np.exp(-distances / (2 * self.sigma**2))
        score = float(similarities @ self.presence)
        if score < self.cutoff:
            return None
        box = self.center + similarities[self.positives] @ self.offsets
        # At the image border only a sliver of the head is visible. Its
        # centroid cannot place a full upper body.
        if self.entrance is not None and box[2] < 1 - 1/480 and (box[2]-box[0])*480 >= 8:
            bounds, backgrounds, mapping = self.entrance
            x1,y1,x2,y2 = bounds
            center = foreground_center(image[y1:y2,x1:x2], backgrounds)
            if center is not None:
                target = (mapping[0]*center + mapping[1]) / 480
                offset = target - (box[0]+box[2])/2
                box[[0,2]] += offset
        if self.name == 'fire':
            box = self.flame_envelope(patch, box)
        box = np.clip(box, 0, 1).tolist()
        if box[2] <= box[0] or box[3] <= box[1]:
            return None
        return min(score, 1.0), box

    def flame_envelope(self, patch, box):
        # Two jets can be visible on opposite sides of the CNC enclosure.
        # Compare warm pixels with the closest non-flame training background.
        # This only refines an already detected flame.
        patch = patch.reshape(32, 32, 3)
        border = np.ones((32, 32), dtype=bool)
        border[3:-3, 3:-3] = False
        backgrounds = self.samples[~self.positives].reshape(-1, 32, 32, 3)
        distance = np.abs(backgrounds[:, border] - patch[border]).mean(axis=(1, 2))
        change = patch - backgrounds[distance.argmin()]
        blue, _, red = patch.transpose(2, 0, 1)
        db, dg, dr = change.transpose(2, 0, 1)
        warm = (np.minimum(dr-db, 2*(dr-dg)) > 15) & (red > 130) & (red-blue > 13)
        _, _, stats, centers = cv2.connectedComponentsWithStats((warm & ~border).astype('uint8'))
        large = stats[1:, cv2.CC_STAT_AREA] >= 8
        blobs = stats[1:][large]
        if len(blobs) < 2 or np.ptp(centers[1:][large, 0]) < 10:
            return box
        left, top = blobs[:, :2].min(axis=0)
        right, bottom = (blobs[:, :2] + blobs[:, 2:4]).max(axis=0)
        x, y, x2, y2 = self.roi
        scale = np.array([x2-x, y2-y]) / 32
        low = (np.array([x,y]) + scale * [left-1, top]) / [480,270]
        high = (np.array([x,y]) + scale * [right, bottom+1]) / [480,270]
        if high[0]-low[0] < 1.4 * (box[2]-box[0]):
            return box
        return np.r_[np.minimum(box[:2], low), np.maximum(box[2:], high)]


class FiretraceDetector:
    def __init__(self, weights, device, outputs):
        self.detector = VehicleDetector([weights], device, image_size=640, class_outputs=outputs, iou=.45)
        self.outputs = outputs
        self.regions = []
        calibration = Path(weights).with_suffix('.npz')
        if calibration.is_file():
            with np.load(calibration, allow_pickle=False) as data:
                for index, name in enumerate(data['classes']):
                    prefix = f'{index}_'
                    entrance = None
                    if prefix+'backgrounds' in data.files:
                        entrance = (data[prefix+'strip'], data[prefix+'backgrounds'].astype(np.float32),
                                    data[prefix+'mapping'])
                    self.regions.append(Region(str(name), data[prefix+'roi'],
                        data[prefix+'samples'].astype(np.float32), float(data[prefix+'sigma']),
                        float(data[prefix+'cutoff']), data[prefix+'presence'], data[prefix+'positives'],
                        data[prefix+'offsets'], data[prefix+'center'], entrance))

    def predict(self, frame, confidence):
        started = time.perf_counter()
        neural, elapsed = self.detector.predict(frame, confidence)
        if not self.regions:
            return neural, elapsed
        image = cv2.resize(frame, (480, 270), interpolation=cv2.INTER_AREA)
        result = []
        # The recording contains a fixed camera and an edited inset. The local
        # regressors learn visibility and geometry from the current image.
        # Corroborating YOLO boxes refine the boundary, one match per object.
        for region in self.regions:
            estimate = region.estimate(image)
            if estimate is None:
                continue
            score, box = estimate
            class_id, name = self.outputs[region.name]
            candidates = [(iou(box, item.bbox), i) for i, item in enumerate(neural) if item.class_id == class_id]
            overlap, idx = max(candidates, default=(0, -1))
            if overlap >= .55:
                match = neural.pop(idx)
                box = [.85 * a + .15 * b for a, b in zip(box, match.bbox)]
                score = max(score, match.confidence)
            if score >= confidence:
                result.append(Detection(class_id, name, score, tuple(box)))
        return result, (time.perf_counter() - started) * 1000
