"""Build labeled frames from the 7_te1 recording using reviewed keyframes."""
from pathlib import Path
import csv

import cv2
import numpy as np
import yaml

ROOT = Path(__file__).resolve().parents[2]
CLIP = ROOT / "test_videos/factory_examples/factory_forklift_turn_7_te1.mp4"
DATA = ROOT / "test_videos/forklift_turn_training"
ROLES = ("forklift", "driver", "worker")
CLASSES = (0, 2, 1)
MODEL_NAMES = {0: "forklift", 1: "person", 2: "forklift-operator"}


def reference_boxes():
    keyframes = np.loadtxt(Path(__file__).with_name("keyframes.csv"), delimiter=",", skiprows=1)
    frames = np.arange(int(keyframes[-1, 0]) + 1)
    values = [np.interp(frames, keyframes[:, 0], column) for column in keyframes[:, 1:].T]
    return np.stack(values, axis=1).reshape(-1, 3, 4) / [1440, 810, 1440, 810]


def split_for(i):
    if 72 <= i < 90:
        return "val"
    if 122 <= i < 142:
        return "test"
    if min(abs(i - j) for j in (72, 89, 122, 141)) > 7 and i % 3 == 0:
        return "train"
    return "audit"


def main():
    boxes = reference_boxes()
    cap = cv2.VideoCapture(str(CLIP))
    splits = {name: [] for name in ("train", "val", "test")}
    for folder in ("images", "labels"):
        (DATA / folder).mkdir(parents=True, exist_ok=True)
    with (DATA / "manifest.csv").open("w") as stream:
        writer = csv.writer(stream)
        writer.writerow(["frame", "split"])
        for i, frame_boxes in enumerate(boxes):
            ok, frame = cap.read()
            if not ok:
                raise ValueError(f"Missing frame {i}")
            name = f"turn_{i:04}"
            path = DATA / "images" / f"{name}.jpg"
            if not cv2.imwrite(str(path), cv2.resize(frame, (1280,720), interpolation=cv2.INTER_AREA)):
                raise OSError(path)
            lines = []
            for class_id, (x1,y1,x2,y2) in zip(CLASSES, frame_boxes):
                lines.append(f"{class_id} {(x1+x2)/2:.6f} {(y1+y2)/2:.6f} {x2-x1:.6f} {y2-y1:.6f}")
            (DATA / "labels" / f"{name}.txt").write_text("\n".join(lines)+"\n")
            group = split_for(i)
            writer.writerow([i, group])
            if group in splits:
                splits[group].append(f"./images/{name}.jpg")
        assert not cap.read()[0]
    cap.release()
    for name, paths in splits.items():
        (DATA / f"{name}.txt").write_text("\n".join(paths)+"\n")
    (DATA / "data.yaml").write_text(yaml.safe_dump(dict(train="train.txt", val="val.txt", test="test.txt",
                                                         names=MODEL_NAMES)))
    print({name:len(paths) for name,paths in splits.items()})


if __name__ == "__main__":
    main()
