"""Fit the two proposal classifiers on the training split and export the shared model."""
import argparse
from pathlib import Path
import sys

import cv2
import numpy as np
from scipy.optimize import minimize
from scipy.special import expit
import torch
from ultralytics import YOLO

from prepare import DATA, ROOT
sys.path.insert(0, str(ROOT))
from backend.glasses_detector import proposal_features
from backend.rules import iou
from backend.vehicle_detector import VehicleDetector


def fit_head(samples):
    features, target = zip(*samples)
    features, target = np.asarray(features), np.asarray(target)
    center = features.mean(axis=0)
    scale = features.std(axis=0).clip(.02)
    matrix = np.c_[(features - center) / scale, np.ones(len(target))]
    def loss(params):
        logits = matrix @ params
        penalty = params.copy()
        penalty[-1] = 0
        value = (np.logaddexp(0, logits) - target * logits).sum() + .5 * (penalty @ penalty)
        return value, matrix.T @ (expit(logits) - target) + penalty
    result = minimize(loss, np.zeros(matrix.shape[1]), jac=True, method="L-BFGS-B")
    if not result.success:
        raise RuntimeError(result.message)
    weights = result.x[:-1] / scale
    return np.r_[weights, result.x[-1] - weights @ center].tolist()


def export(checkpoint, output):
    base = YOLO(str(ROOT / "models/best.pt"))
    tuned = YOLO(str(checkpoint)).model.float().state_dict()
    state = base.model.float().state_dict()
    # Interpolation retains eye-region proposal recall on the validation clips.
    for key, value in state.items():
        if value.is_floating_point():
            value.lerp_(tuned[key], .25)
    base.model.load_state_dict(state)
    base.save(str(output))
    classes = {"person": (0, "person"), "glasses": (4, "glasses")}
    detector = VehicleDetector([output], "cpu", image_size=640, class_outputs=classes, iou=.45)
    samples = {name: [] for name in classes}
    targets = [path for split in ("train", "proposal") for path in (DATA / "labels" / split).glob("*.txt")]
    for path in sorted(targets, key=lambda file: file.stem):
        frame = cv2.imread(str(DATA / "proposals" / (path.stem + ".png")))
        boxes = {}
        for label in path.read_text().splitlines():
            cls, x, y, w, h = map(float, label.split())
            boxes[int(cls)] = (x-w/2, y-h/2, x+w/2, y+h/2)
        proposals, _ = detector.predict(frame, .015)
        for item in proposals:
            overlap = iou(item.bbox, boxes.get(item.class_id, (0, 0, 0, 0)))
            if overlap <= .15 or overlap >= .45:
                samples[item.class_name].append((proposal_features(frame, item), int(overlap >= .45)))
    base.ckpt["proposal_heads"] = {name: fit_head(group) for name, group in samples.items()}
    base.ckpt.pop("optimizer", None)
    base.ckpt.pop("ema", None)
    base.save(str(output))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkpoint", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    torch.set_num_threads(4)
    export(args.checkpoint, args.output)
