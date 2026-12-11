"""Fine-tune one shared checkpoint for both labelled recordings."""
import argparse
import os

from prepare import DATA, ROOT


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--device", default="cpu")
    args = parser.parse_args()
    os.environ.setdefault("YOLO_OFFLINE", "true")
    os.environ.setdefault("YOLO_CONFIG_DIR", str(ROOT / "backend/data/ultralytics"))

    import torch
    from ultralytics import YOLO

    torch.set_num_threads(4)
    YOLO(str(ROOT / "models/best.pt")).train(
        data=str(DATA / "data.yaml"), project=str(DATA / "runs"), name="person_glasses",
        epochs=16, patience=6, imgsz=640, batch=8, workers=0, device=args.device, freeze=10,
        optimizer="AdamW", lr0=.00065, lrf=.1, warmup_epochs=1, translate=.04, scale=.12,
        mosaic=0, fliplr=.5, amp=False, plots=False, seed=41, verbose=False,
    )
