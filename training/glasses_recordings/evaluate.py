"""Check frame counts across the recordings and localization on held-out boxes."""
import argparse
import csv
from collections import Counter
import json
from pathlib import Path
import sys

import cv2
import torch

from prepare import DIGESTS, ROOT, checked_recording
sys.path.insert(0, str(ROOT))
from backend.glasses_detector import GlassesDetector
from backend.rules import iou


def evaluate(directory, checkpoint, confidence):
    model = GlassesDetector(checkpoint, "cpu", {"person": (0, "person"), "glasses": (4, "glasses")})
    with Path(__file__).with_name("labels.csv").open(newline="") as stream:
        heldout = [row for row in csv.DictReader(stream) if row["split"] == "test"]
    report = {}
    for name in DIGESTS:
        cap = cv2.VideoCapture(str(checked_recording(directory, name)))
        counts = Counter()
        matched = Counter()
        references = Counter()
        index = 0
        try:
            while True:
                ok, frame = cap.read()
                if not ok:
                    break
                frame = cv2.resize(frame, (1280, 720), interpolation=cv2.INTER_AREA)
                found, _ = model.predict(frame, confidence)
                counts[", ".join(item.class_name for item in found) or "(empty)"] += 1
                for row in heldout:
                    if row["clip"] != name or int(row["frame"]) != index:
                        continue
                    label = row["class"]
                    references[label] += 1
                    box = [int(row[key]) / scale for key, scale in
                           zip(("x1", "y1", "x2", "y2"), (1280, 720, 1280, 720))]
                    if any(item.class_name == label and iou(item.bbox, box) >= .5 for item in found):
                        matched[label] += 1
                index += 1
        finally:
            cap.release()
        if index <= max(int(row["frame"]) for row in heldout if row["clip"] == name):
            raise ValueError(f"Incomplete decoding of {name}")
        report[name] = dict(frames=index, outputs=counts, heldout_boxes=references, matched_iou50=matched)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("checkpoint", type=Path)
    parser.add_argument("--confidence", type=float, default=.25)
    args = parser.parse_args()
    torch.set_num_threads(4)
    print(json.dumps(evaluate(args.directory, args.checkpoint, args.confidence), indent=2))
