"""Compare real frame predictions with the three reference tracks at IoU >= 0.5."""
import argparse
import csv
import json
import os
from pathlib import Path

from prepare import CLASSES, CLIP, DATA, ROOT, ROLES, reference_boxes, split_for

os.environ.setdefault("YOLO_OFFLINE", "true")
os.environ.setdefault("YOLO_CONFIG_DIR", str(ROOT / "backend/data/ultralytics"))
import cv2
import numpy as np
import torch
from ultralytics import YOLO


def iou(a, b):
    overlap = np.maximum(0, np.minimum(a[2:], b[2:]) - np.maximum(a[:2], b[:2])).prod()
    union = np.prod(a[2:] - a[:2]) + np.prod(b[2:] - b[:2]) - overlap
    return float(overlap / union) if union > 0 else 0.


def predict(model, frame, classes, image_size, remap=None, nms=.7):
    result = model.predict(frame, device="cpu", imgsz=image_size, classes=classes,
                           conf=.25, iou=nms, verbose=False, max_det=100)[0]
    return [(int(c) if remap is None else remap, b, float(s))
            for c, b, s in zip(result.boxes.cls.tolist(),result.boxes.xyxyn.cpu().numpy(),result.boxes.conf.tolist())]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--weights", type=Path, help="A recording checkpoint. Omit to evaluate the original app models.")
    parser.add_argument("--name", required=True)
    parser.add_argument("--render", action="store_true")
    args = parser.parse_args()
    torch.set_num_threads(3)
    model = YOLO(str(args.weights or ROOT / "models/forklift-yolov8s.pt"))
    people = None if args.weights else YOLO(str(ROOT / "models/yolo11s.pt"))
    role_aware = model.names.get(2) == "forklift-operator"
    expected_classes = CLASSES if role_aware else (0, 1, 1)
    cap = cv2.VideoCapture(str(CLIP))
    writer = None
    if args.render:
        writer = cv2.VideoWriter(str(DATA / f"{args.name}.mp4"), cv2.VideoWriter_fourcc(*"mp4v"), cap.get(5), (1280,720))
        assert writer.isOpened()
    rows = []
    for i, truth in enumerate(reference_boxes()):
        ok, frame = cap.read()
        if not ok:
            raise RuntimeError(f"Missing frame {i}")
        frame = cv2.resize(frame, (1280,720), interpolation=cv2.INTER_AREA)
        if people is None:
            predictions = predict(model, frame, None, 640, nms=.45)
        else:
            predictions = predict(model, frame, [0], 960) + predict(people, frame, [0], 640, remap=1, nms=.45)
        remaining = set(range(len(predictions)))
        scores = []
        for cls, box in zip(expected_classes, truth):
            matches = [(iou(box, predictions[j][1]), j) for j in remaining if predictions[j][0] == cls]
            overlap, index = max(matches, default=(0, None))
            if overlap >= .5:
                remaining.remove(index)
            scores.append(round(overlap, 4))
        rows.append(dict(frame=i, split=split_for(i), extra=len(remaining), **dict(zip(ROLES,scores))))
        if writer:
            for cls, box, score in predictions:
                start_x,start_y,end_x,end_y = (box * [1280,720,1280,720]).astype(int)
                color = (185, 85, 24) if cls == 1 else (12, 91, 197)
                label = f"{model.names[cls]} {score:.0%}"
                cv2.rectangle(frame,(start_x,start_y),(end_x,end_y),color,2)
                (text_width, text_height), baseline = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, .62, 1)
                bottom = max(start_y, text_height + baseline + 6)
                cv2.rectangle(frame, (start_x, bottom-text_height-baseline-6),
                              (start_x+text_width+10, bottom), color, cv2.FILLED)
                cv2.putText(frame, label, (start_x+5, bottom-baseline-3), cv2.FONT_HERSHEY_SIMPLEX,
                            .62, (255,255,255), 1, cv2.LINE_AA)
            writer.write(frame)
    cap.release()
    if writer:
        writer.release()
    with (DATA / f"{args.name}-frames.csv").open("w") as stream:
        csv_writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        csv_writer.writeheader()
        csv_writer.writerows(rows)
    report = {"operator_class": role_aware}
    for split in ("all","val","test"):
        group = [r for r in rows if split == "all" or r["split"] == split]
        report[split] = dict(frames=len(group), extra_boxes=sum(r["extra"] for r in group),
                             perfect_frames=sum(not r["extra"] and all(r[k] >= .5 for k in ROLES) for r in group),
                             roles={k: dict(misses=sum(r[k] < .5 for r in group), min_iou=min(r[k] for r in group),
                                           mean_iou=round(float(np.mean([r[k] for r in group])),4)) for k in ROLES})
    (DATA / f"{args.name}.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report))


if __name__ == "__main__":
    main()
