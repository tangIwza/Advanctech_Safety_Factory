"""Train a glove-only detection head on a PPE backbone using two independent image sources."""

import argparse
from pathlib import Path
from zipfile import ZipFile

import cv2
import numpy as np
import torch
import yaml

from dataset import GLOVE, ROOT, public_records, split
from ultralytics import YOLO


def save_example(directory, name, jpeg, labels):
    (directory / "images" / name).write_bytes(jpeg)
    label_path = directory / "labels" / Path(name).with_suffix(".txt")
    label_path.write_text("".join("0 " + " ".join(row.split()[1:]) + "\n" for row in labels))


def prepare(local_zip, public_zip, destination):
    if destination.exists() and any(destination.iterdir()):
        raise ValueError("Choose an empty dataset directory to avoid mixing splits")
    for group in ("train", "val"):
        for subdir in ("images", "labels"):
            (destination / group / subdir).mkdir(exist_ok=True, parents=True)

    with ZipFile(local_zip) as local:
        for image in sorted(n for n in local.namelist() if n.startswith("images/")):
            frame = int(Path(image).stem.split("_f")[-1])
            group = split(frame)
            if group not in ("train", "validation"):
                continue
            label_path = "labels/" + Path(image).stem + ".txt"
            labels = local.read(label_path).decode().splitlines()
            if any(int(line.split()[0]) != GLOVE for line in labels):
                raise ValueError(f"Unexpected local class in {label_path}")
            output = destination / ("val" if group == "validation" else "train")
            save_example(output, Path(image).name, local.read(image), labels)

    with ZipFile(public_zip) as public:
        config = yaml.safe_load(public.read("construction-ppe/data.yaml"))
        if config["names"].get(1) != "gloves" or config["names"].get(8) != "no_gloves":
            raise ValueError("Unexpected Construction-PPE label schema")
        for index, image in enumerate(public_records(public, "train")):
            label_path = image.replace("/images/", "/labels/").rsplit(".", 1)[0] + ".txt"
            rows = [r for r in public.read(label_path).decode().splitlines() if r.split()[0] == "1"]
            im = cv2.imdecode(np.frombuffer(public.read(image), np.uint8), cv2.IMREAD_COLOR)
            scale = min(1.0, 768 / max(im.shape[:2]))
            im = cv2.resize(im, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
            ok, data = cv2.imencode(".jpg", im, [cv2.IMWRITE_JPEG_QUALITY, 93])
            if not ok:
                raise ValueError(f"Could not encode {image}")
            output = destination / ("val" if index < 160 else "train")
            save_example(output, Path(image).name, data.tobytes(), rows)
    config = {
        "path": str(destination.resolve()),
        "train": "train/images",
        "val": "val/images",
        "names": {0: "gloves"},
    }
    yaml_path = destination / "data.yaml"
    yaml_path.write_text(yaml.safe_dump(config))
    return yaml_path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("local_zip", type=Path)
    parser.add_argument("public_zip", type=Path)
    parser.add_argument("workspace", type=Path)
    parser.add_argument("--base", type=Path, default=ROOT / "models/best.pt")
    args = parser.parse_args()
    config = prepare(args.local_zip, args.public_zip, args.workspace / "dataset")
    torch.set_num_threads(4)
    detector = YOLO(str(args.base))
    if detector.names.get(GLOVE) != "gloves":
        raise ValueError("Expected the factory PPE checkpoint")
    original = detector.model.model[-1]

    def seed_gloves(trainer):
        with torch.no_grad():
            for base, target in zip(original.cv3, trainer.model.model[-1].cv3):
                target[-1].weight[0].copy_(base[-1].weight[GLOVE])
                target[-1].bias[0].copy_(base[-1].bias[GLOVE])

    detector.add_callback("on_pretrain_routine_end", seed_gloves)
    detector.train(
        data=str(config),
        project=str(args.workspace / "runs"),
        name="gloves",
        epochs=14,
        patience=5,
        freeze=22,
        imgsz=608,
        batch=8,
        workers=0,
        device="cpu",
        optimizer="AdamW",
        lr0=0.0008,
        lrf=0.15,
        warmup_epochs=1,
        mosaic=0.25,
        close_mosaic=3,
        fliplr=0.5,
        scale=0.20,
        hsv_h=0.012,
        hsv_s=0.45,
        hsv_v=0.28,
        amp=False,
        plots=False,
        seed=26,
        verbose=False,
    )
