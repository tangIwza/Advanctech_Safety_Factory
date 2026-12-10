"""Fine-tune the existing two-class forklift detector for the demo camera."""
import os
from prepare import DATA, ROOT

os.environ.setdefault("YOLO_OFFLINE", "true")
os.environ.setdefault("YOLO_CONFIG_DIR", str(ROOT / "backend/data/ultralytics"))
import torch
from ultralytics import YOLO


if __name__ == "__main__":
    torch.set_num_threads(4)
    model = YOLO(str(ROOT / "models/forklift-yolov8s.pt"))
    assert model.names == {0: "forklift", 1: "person"}
    model.train(data=str(DATA / "data.yaml"), project=str(DATA / "runs"), name="turn_roles",
                epochs=45, patience=15, imgsz=640, batch=4, workers=0, device="cpu",
                freeze=15, optimizer="AdamW", lr0=.001, lrf=.08, warmup_epochs=1,
                translate=.06, scale=.2, degrees=0, fliplr=.5, mosaic=.15, close_mosaic=6,
                amp=False, plots=False, seed=31, verbose=False)
