"""Fit a glove-versus-bare verifier on annotated hand crops and calibrate its veto on held-out proposals."""

import argparse
import json
import sys
from pathlib import Path
from zipfile import ZipFile

import cv2
import numpy as np
import torch
from torchvision.ops import box_iou

from dataset import ROOT, public_boxes, public_frame, public_records, read_frame, monitor_frame, split

sys.path.insert(0, str(ROOT))
from backend.glove_appearance import GloveAppearance, glove_crop, patch_features
from ultralytics import YOLO


def examples(image, boxes, label, rng):
    for b in boxes.numpy():
        crop = glove_crop(image, b)
        if min(crop.shape[:2]) < 3:
            continue
        yield patch_features(crop), float(label)
        x, y, r, bot = b
        jitter = (rng.uniform(-0.1, 0.1, 4) * np.array([r - x, bot - y, r - x, bot - y])).astype(np.float32)
        crop = glove_crop(image, b + jitter)
        if crop.size:
            patch = cv2.resize(crop, (40, 40), interpolation=cv2.INTER_AREA)
            patch = np.clip(
                patch.astype(np.float32) * rng.uniform(0.70, 1.30, (1, 1, 3)) + rng.uniform(-10, 10), 0, 255
            ).astype(np.uint8)
            yield patch_features(cv2.flip(patch, 1)), float(label)


def fit(local, public):
    rng = np.random.default_rng(129)
    samples = []
    for name in public_records(public, "train")[160:]:
        image, gloves = public_frame(public, name)
        bare = public_boxes(public, name, image.shape, 8)
        image, (gloves, bare) = monitor_frame(image, gloves, bare)
        samples.extend(examples(image, gloves, True, rng))
        samples.extend(examples(image, bare, False, rng))
    for name in local.namelist():
        if name.startswith("images/") and split(int(Path(name).stem.split("_f")[-1])) == "train":
            image, gloves = read_frame(local, name)
            image, (gloves,) = monitor_frame(image, gloves)
            samples.extend(examples(image, gloves, True, rng))

    features, labels = zip(*samples)
    x = torch.tensor(np.stack(features))
    y = torch.tensor(labels)
    torch.manual_seed(129)
    model = torch.nn.Sequential(
        torch.nn.Linear(x.shape[1], 48), torch.nn.ReLU(), torch.nn.Dropout(0.15), torch.nn.Linear(48, 1)
    )
    opt = torch.optim.AdamW(model.parameters(), lr=0.0015, weight_decay=0.015)
    weights = torch.where(y > 0, 0.5 / y.mean(), 0.5 / (1 - y.mean()))
    for epoch in range(38):
        for batch in torch.randperm(len(y)).split(96):
            loss = torch.nn.functional.binary_cross_entropy_with_logits(
                model(x[batch])[:, 0], y[batch], weight=weights[batch]
            )
            opt.zero_grad()
            loss.backward()
            opt.step()
    return {
        "w1": model[0].weight.detach(),
        "b1": model[0].bias.detach(),
        "w2": model[-1].weight[0].detach(),
        "bias": float(model[-1].bias.detach()[0]),
        "cutoff": -100.0,
    }


def inspect(model, verifier, image, gloves, bare):
    image, (gloves, bare) = monitor_frame(image, gloves, bare)
    boxes = model.predict(
        image,
        conf=0.25,
        iou=0.45,
        imgsz=int(model.ckpt["glove_image_size"]),
        device="cpu",
        verbose=False,
        max_det=100,
    )[0].boxes.xyxy.cpu()
    g = box_iou(boxes, gloves)
    b = box_iou(boxes, bare)
    good = []
    bad = []
    other = []
    for i, box in enumerate(boxes):
        value = verifier.score(image, box.tolist())
        if g.shape[1] and g[i].max() >= 0.5:
            good.append(value)
            g[:, g[i].argmax()] = -1
        elif b.shape[1] and b[i].max() >= 0.5:
            bad.append(value)
        else:
            other.append(value)
    return good, bad, other


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("local", "public", "weights", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    torch.set_num_threads(4)
    model = YOLO(str(args.weights))
    with ZipFile(args.local) as local, ZipFile(args.public) as public:
        state = fit(local, public)
        verifier = GloveAppearance(state)
        good, bad, other, local_good = [], [], [], []
        for name in public_records(public, "train")[:160]:
            image, gloves = public_frame(public, name)
            bare = public_boxes(public, name, image.shape, 8)
            a, b, c = inspect(model, verifier, image, gloves, bare)
            good.extend(a)
            bad.extend(b)
            other.extend(c)
        for name in local.namelist():
            if name.startswith("images/") and split(int(Path(name).stem.split("_f")[-1])) == "validation":
                image, gloves = read_frame(local, name)
                a, _, _ = inspect(model, verifier, image, gloves, torch.empty(0, 4))
                local_good.extend(a)
    # Keep all local validation hits and at least 98% of public validation hits.
    cutoff = min(float(np.quantile(good, 0.018)), min(local_good))
    result = {
        "cutoff": cutoff,
        "public_correct": [sum(v >= cutoff for v in good), len(good)],
        "bare_false_positives": [sum(v >= cutoff for v in bad), len(bad)],
        "other_false_positives": [sum(v >= cutoff for v in other), len(other)],
    }
    state["cutoff"] = cutoff
    export = YOLO(str(args.weights))
    export.ckpt = {
        "train_args": {"task": "detect", "imgsz": model.ckpt["glove_image_size"]},
        "glove_image_size": model.ckpt["glove_image_size"],
        "glove_appearance": state,
    }
    export.save(str(args.output))
    args.output.with_suffix(".appearance.json").write_text(json.dumps(result, indent=2))
    print(result, flush=True)
