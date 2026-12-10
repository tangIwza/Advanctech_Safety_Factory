"""Read glove annotations and keep validation scenes apart from training scenes."""

import os
from pathlib import Path, PurePosixPath
import random

import cv2
import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[2]
os.environ.setdefault("YOLO_CONFIG_DIR", str(ROOT / "backend/data/ultralytics"))
os.environ.setdefault("YOLO_OFFLINE", "true")

GLOVE = 5
VAL = [(96, 138), (474, 516)]
TEST = [(342, 414), (678, 720)]


def split(frame):
    for name, spans in (("validation", VAL), ("test", TEST)):
        if any(start <= frame <= end for start, end in spans):
            return name
    if any(start - 18 <= frame <= end + 18 for start, end in VAL + TEST):
        return "buffer"
    return "train"


def read_frame(archive, name):
    image = cv2.imdecode(np.frombuffer(archive.read(name), np.uint8), cv2.IMREAD_COLOR)
    text = archive.read(f"labels/{Path(name).stem}.txt").decode()
    boxes = []
    for line in text.splitlines():
        cls, x, y, w, h = map(float, line.split())
        if cls != GLOVE:
            raise ValueError(f"Unexpected class in {name}")
        boxes.append(
            [
                (x - w / 2) * image.shape[1],
                (y - h / 2) * image.shape[0],
                (x + w / 2) * image.shape[1],
                (y + h / 2) * image.shape[0],
            ]
        )
    return image, torch.tensor(boxes, dtype=torch.float32)


def public_records(archive, partition, limit=None):
    paths = sorted(
        n
        for n in archive.namelist()
        if f"/images/{partition}/" in "/" + n
        and Path(n).suffix.lower() in (".jpg", ".jpeg", ".png", ".webp")
    )
    if not paths:
        raise ValueError(f"No {partition} images in archive")
    random.Random(390).shuffle(paths)
    return paths[:limit]


def public_boxes(archive, name, shape, class_id):
    path = str(PurePosixPath(name).with_suffix(".txt")).replace("images/", "labels/")
    lines = archive.read(path).decode().splitlines()
    h, w = shape[:2]
    boxes = []
    for line in lines:
        cls, x, y, bw, bh = map(float, line.split())
        if cls == class_id:
            boxes.append([(x - bw / 2) * w, (y - bh / 2) * h, (x + bw / 2) * w, (y + bh / 2) * h])
    return torch.tensor(boxes, dtype=torch.float32).reshape(-1, 4)


def public_frame(archive, name):
    image = cv2.imdecode(np.frombuffer(archive.read(name), np.uint8), cv2.IMREAD_COLOR)
    return image, public_boxes(archive, name, image.shape, 1)


def monitor_frame(image, *labels):
    """Match Monitor's 1280 x 960 capture limit before YOLO preprocessing."""
    height, width = image.shape[:2]
    scale = min(1.0, 1280 / width, 960 / height)
    if scale == 1:
        return image, labels
    new_width, new_height = round(width * scale), round(height * scale)
    frame = cv2.resize(image, (new_width, new_height), interpolation=cv2.INTER_AREA)
    factor = torch.tensor([new_width / width, new_height / height] * 2)
    return frame, tuple(boxes * factor for boxes in labels)
