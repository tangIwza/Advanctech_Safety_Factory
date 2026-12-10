"""Compare glove box matches at the confidence threshold used by Live Monitoring."""

import argparse
import json
import sys
from pathlib import Path
from zipfile import ZipFile

import cv2
import torch
from torchvision.ops import box_iou
from dataset import ROOT, monitor_frame, read_frame, public_records, public_frame, public_boxes, split

sys.path.insert(0, str(ROOT))
from backend.glove_appearance import GloveAppearance
from ultralytics import YOLO


def measure(model, records, output=None, nms_iou=0.7):
    counts = dict(images=0, labelled=0, matched=0, extra=0, missed=0, frames_with_extra=0)
    counts["size_at_640"] = {
        name: {"labelled": 0, "matched": 0} for name in ("under_16px", "at_least_16px")
    }
    (glove_id,) = [i for i, name in model.names.items() if name == "gloves"]
    image_size = int(model.ckpt.get("glove_image_size", 640))
    appearance = (
        GloveAppearance(model.ckpt["glove_appearance"]) if "glove_appearance" in model.ckpt else None
    )
    for key, image, truth, *context in records:
        image, (truth, *context) = monitor_frame(image, truth, *context)
        boxes = model.predict(
            image, imgsz=image_size, conf=0.25, iou=nms_iou, max_det=100, verbose=False, device="cpu"
        )[0].boxes
        predicted = boxes.xyxy[boxes.cls == glove_id].cpu()
        if appearance is not None and len(predicted):
            keep = [appearance.score(image, box) >= appearance.cutoff for box in predicted.tolist()]
            predicted = predicted[torch.tensor(keep)]
        if context:
            counts["bare_hands"] = counts.get("bare_hands", 0) + len(context[0])
            overlap_bare = box_iou(context[0], predicted)
            mistakes = int((overlap_bare.amax(dim=1) >= 0.5).sum()) if len(predicted) else 0
            counts["bare_as_glove"] = counts.get("bare_as_glove", 0) + mistakes
        scale = 640 / max(image.shape[:2])
        short_side = (truth[:, 2:] - truth[:, :2]).amin(dim=1) * scale
        groups = ["under_16px" if length < 16 else "at_least_16px" for length in short_side]
        for group in groups:
            counts["size_at_640"][group]["labelled"] += 1
        overlaps = box_iou(predicted, truth)
        hits = 0
        # YOLO NMS results are sorted by decreasing confidence.
        for row in overlaps:
            if row.numel() and row.max() >= 0.50:
                index = row.argmax()
                counts["size_at_640"][groups[int(index)]]["matched"] += 1
                overlaps[:, index] = -1
                hits += 1
        if len(context) == 2 and len(context[1]) >= 2 and len(context[0]) and len(truth):
            group = counts.setdefault(
                "multi_worker_mixed_ppe",
                dict(images=0, labelled=0, matched=0, bare_hands=0, bare_as_glove=0),
            )
            group["images"] += 1
            group["labelled"] += len(truth)
            group["matched"] += hits
            group["bare_hands"] += len(context[0])
            group["bare_as_glove"] += mistakes
        counts["images"] += 1
        counts["labelled"] += len(truth)
        counts["matched"] += hits
        counts["extra"] += len(predicted) - hits
        counts["missed"] += len(truth) - hits
        counts["frames_with_extra"] += int(len(predicted) > hits)
        if output is not None:
            output[key] = [hits, len(truth), len(predicted)]
    return counts


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("weights", type=Path)
    parser.add_argument("report", type=Path)
    parser.add_argument("--split", choices=["validation", "test"], required=True)
    parser.add_argument("--public", type=Path)
    parser.add_argument("--public-partition", default="val")
    parser.add_argument("--public-limit", type=int)
    parser.add_argument("--bare-dir", type=Path, help="Optional directory of verified bare-hand JPEGs")
    parser.add_argument("--nms-iou", type=float, default=0.7)
    args = parser.parse_args()
    torch.set_num_threads(4)
    model = YOLO(str(args.weights))
    details = {}
    with ZipFile(args.archive) as z:
        names = sorted(
            n
            for n in z.namelist()
            if n.startswith("images/") and split(int(Path(n).stem.split("_f")[-1])) == args.split
        )
        report = {
            "local": measure(model, ((n, *read_frame(z, n)) for n in names), details, nms_iou=args.nms_iou)
        }
    if args.public:
        with ZipFile(args.public) as z:
            names = public_records(z, args.public_partition, args.public_limit)

            def external_records():
                for n in names:
                    image, truth = public_frame(z, n)
                    yield n, image, truth, public_boxes(z, n, image.shape, 8), public_boxes(
                        z, n, image.shape, 5
                    )

            report["external"] = measure(model, external_records(), details, nms_iou=args.nms_iou)
    if args.bare_dir:
        report["bare"] = measure(
            model,
            ((p.name, cv2.imread(str(p)), torch.empty(0, 4)) for p in sorted(args.bare_dir.glob("*.jpg"))),
            details,
            nms_iou=args.nms_iou,
        )
    print(json.dumps(report), flush=True)
    args.report.write_text(
        json.dumps(
            {
                "weights": args.weights.name,
                "confidence": 0.25,
                "iou": 0.50,
                "nms_iou": args.nms_iou,
                "split": args.split,
                **report,
                "per_image": details,
            },
            indent=2,
        )
    )
