"""Calibrate the standalone glove detector and export an inference-only checkpoint."""

import argparse
import json
import math
from pathlib import Path
from zipfile import ZipFile

import torch
from torchvision.ops import box_iou

from dataset import monitor_frame, ROOT, public_boxes, public_frame, public_records, read_frame, split
from ultralytics import YOLO


def candidates(model, records, iou=0.45, image_size=640):
    cached = []
    (glove_id,) = [idx for idx, name in model.names.items() if name == "gloves"]
    for image, gloves, bare in records:
        image, (gloves, bare) = monitor_frame(image, gloves, bare)
        boxes = model.predict(
            image, conf=0.06, imgsz=image_size, iou=iou, device="cpu", max_det=100, verbose=False
        )[0].boxes
        boxes = boxes[boxes.cls == glove_id]
        cached.append(
            (boxes.conf.cpu(), box_iou(boxes.xyxy.cpu(), gloves), box_iou(boxes.xyxy.cpu(), bare))
        )
    return cached


def count(cached, threshold):
    hits = excess = total = mistaken_bare = 0
    for scores, glove_overlap, bare_overlap in cached:
        selected = scores >= threshold
        matrix = glove_overlap[selected]
        matched = 0
        for row in matrix:
            if row.numel() and row.max() >= 0.50:
                matrix[:, row.argmax()] = -1
                matched += 1
        if selected.any():
            mistaken_bare += int((bare_overlap[selected].amax(0) >= 0.5).sum())
        hits += matched
        total += glove_overlap.shape[1]
        excess += len(matrix) - matched
    precision = hits / max(1, hits + excess)
    recall = hits / max(1, total)
    f_score = 2 * precision * recall / max(1e-12, precision + recall)
    return {
        "detected": hits,
        "labelled": total,
        "extra": excess,
        "bare_as_glove": mistaken_bare,
        "precision": precision,
        "recall": recall,
        "f_score": f_score,
    }


def logit(p):
    return math.log(p / (1 - p))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("local_zip", "public_zip", "trained", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--base", type=Path, default=ROOT / "models/best.pt")
    args = parser.parse_args()
    torch.set_num_threads(4)
    model = YOLO(str(args.trained))
    base = YOLO(str(args.base))
    if model.names != {0: "gloves"}:
        raise ValueError("Expected a single-class glove detector")
    with ZipFile(args.local_zip) as z:
        frames = sorted(
            n
            for n in z.namelist()
            if n.startswith("images/") and split(int(Path(n).stem.split("_f")[-1])) == "validation"
        )

        def local_records():
            for name in frames:
                yield *read_frame(z, name), torch.empty(0, 4)

        sizes = [640, 832, 960]
        local = {size: candidates(model, local_records(), image_size=size) for size in sizes}
        local_base = count(candidates(base, local_records(), iou=0.7), 0.25)
    with ZipFile(args.public_zip) as z:

        def external_records():
            for name in public_records(z, "train")[:160]:
                image, truth = public_frame(z, name)
                yield image, truth, public_boxes(z, name, image.shape, 8)

        external = {size: candidates(model, external_records(), image_size=size) for size in sizes}
        external_base = count(candidates(base, external_records(), iou=0.7), 0.25)

    selection = []
    for size in sizes:
        for threshold in [i / 100 for i in range(15, 86)]:
            a, b = count(local[size], threshold), count(external[size], threshold)
            if (
                a["precision"] < local_base["precision"]
                or a["recall"] < local_base["recall"]
                or b["precision"] < external_base["precision"]
                or b["bare_as_glove"] > external_base["bare_as_glove"]
            ):
                continue
            score = 0.35 * a["f_score"] + 0.65 * b["f_score"]
            selection.append((score, size, threshold, a, b))
    if not selection:
        raise ValueError("No operating point passed comparison with the baseline")
    best_score = max(row[0] for row in selection)
    # Prefer less inference work if the validation difference is below half a percentage point.
    tied = [row for row in selection if row[0] >= best_score - 0.005]
    _, size, t, a, b = min(tied, key=lambda row: (row[1], -row[0]))
    # predict() fuses layers in-place. Export from the untouched training checkpoint.
    export = YOLO(str(args.trained))
    with torch.no_grad():
        for branch in export.model.model[-1].cv3:
            branch[-1].bias.add_(logit(0.25) - logit(t))
    export.ckpt = {"train_args": {"task": "detect", "imgsz": size}, "glove_image_size": size}
    args.output.parent.mkdir(exist_ok=True, parents=True)
    export.save(str(args.output))
    result = {
        "image_size": size,
        "raw_threshold_at_live_025": t,
        "local_validation": a,
        "external_calibration": b,
        "base_local": local_base,
        "base_external": external_base,
    }
    args.output.with_suffix(".calibration.json").write_text(json.dumps(result, indent=2))
    print(json.dumps(result), flush=True)
