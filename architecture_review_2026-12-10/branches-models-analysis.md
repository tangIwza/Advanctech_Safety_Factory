# Branch, model and training evidence

Verified 10 December 2026 against `tangIwza/Advanctech_Safety_Factory`.

## Branch baseline

| Branch | SHA | Relation to main |
| --- | --- | --- |
| main | 06d9c46599de696cd88876fea0befb0248d2de2c | Architecture baseline |
| codex/mac-monitoring-demo | 06d9c46599de696cd88876fea0befb0248d2de2c | Identical to main, no code difference |
| codex/cctv-fire-ppe-forklift | a1747b4eebcfc39f060cc444719894915e82ecc8 | Main is 5 commits ahead, 0 behind; branch merged by PR #1 |

The local checkout is the CCTV branch SHA even though its local branch is named main. Its origin points to the older `tangIwza/Advanctech_PPE_Detection` repository, whose remote main is `277660f09b1cb7c6cb0aa1d62c0e6bb9b09e052d`. The newer Safety Factory main is 9 commits ahead of that shared ancestor. No Git state was changed.

[Pinned compare, CCTV to main](https://github.com/tangIwza/Advanctech_Safety_Factory/compare/a1747b4eebcfc39f060cc444719894915e82ecc8...06d9c46599de696cd88876fea0befb0248d2de2c)

Main's latest history adds ADAM-6050 manual/clip-driven alarms, macOS monitoring updates, playlists, zone copy/colors and a full-frame zone shortcut. Training, metadata, detector modules, rules and legacy source are unchanged between the CCTV branch and main. Five ahead commits include two merge commits, so five is not a count of five independent features.

## AI responsibilities

This is a set of task-specific object detectors plus deterministic post-processing. It is not a single end-to-end safety classifier and does not use learned fusion of model outputs.

| Model | Responsibility | Output contract |
| --- | --- | --- |
| `models/best.pt` | Custom 10-class PPE/body-part/person detection | Box, confidence, checkpoint class name/ID; runtime requires detect task, 10 names and a person class |
| `models/yolo11s.pt` through `PersonDetector` | Dedicated general person detector if file exists | Retains only person-like classes; maps results to the existing PPE person ID/name; suppresses best.pt person boxes |
| `models/yolo11s.pt` through `VehicleDetector` | Truck detector for enabled truck pathway | Maps truck to 1000 |
| `models/forklift-yolov8s.pt` | Forklift detector for enabled forklift pathway | Maps forklift to 1001 |
| `models/fire-smoke-yolov8n.pt` | Separate fire and smoke detector for enabled hazard zones | Maps fire to 2000, smoke to 2001 |

All detector adapters normalize bounding boxes to image coordinates in [0,1]. The person detector uses class-aware NMS with IoU 0.45 and max_det 100; model score thresholds are configurable. Fire's minimum threshold is max(0.35, general confidence), while smoke additionally uses the independent smoke threshold. The system may use the same YOLO11-S checkpoint through separate person and truck model wrappers; do not draw it as a shared neural feature extractor.

Relevant pinned sources:

- [Detector startup, schema, metadata hash and output replacement](https://github.com/tangIwza/Advanctech_Safety_Factory/blob/06d9c46599de696cd88876fea0befb0248d2de2c/backend/detector.py#L18-L88)
- [Person adapter](https://github.com/tangIwza/Advanctech_Safety_Factory/blob/06d9c46599de696cd88876fea0befb0248d2de2c/backend/person_detector.py#L8-L38)
- [Vehicle adapter](https://github.com/tangIwza/Advanctech_Safety_Factory/blob/06d9c46599de696cd88876fea0befb0248d2de2c/backend/vehicle_detector.py#L9-L53)
- [Fire/smoke adapter](https://github.com/tangIwza/Advanctech_Safety_Factory/blob/06d9c46599de696cd88876fea0befb0248d2de2c/backend/fire_detector.py#L7-L40)

## Ten-class schema

| Runtime ID | Label | Original SH17 ID | Role |
| --- | --- | --- | --- |
| 0 | person | 0 | Person |
| 1 | ear-mufs | 2 | Wearable PPE |
| 2 | face-mask | 5 | Wearable PPE |
| 3 | foot | 6 | Body part; not required PPE |
| 4 | glasses | 8 | Wearable PPE |
| 5 | gloves | 9 | Wearable PPE |
| 6 | helmet | 10 | Wearable PPE |
| 7 | shoes | 14 | Wearable PPE |
| 8 | safety-suit | 15 | Wearable PPE |
| 9 | safety-vest | 16 | Wearable PPE |

Use “10 detection classes, including 8 wearable PPE classes,” rather than “10 PPE items.” The application reads checkpoint names instead of hard-coding class IDs in the frontend.

## Offline training pipeline

SH17 original images and labels → preserve official train/validation lists → validate annotations and remove non-selected classes → contiguous remap to 10 IDs → generated data.yaml and preparation summaries → pretrained YOLO training → best.pt selected using validation → per-class validation evaluation and optional ONNX export → artifact ZIP → manual model installation → runtime inference.

`prepare_dataset` validates normalized finite boxes and positive width/height, missing files, duplicate image stems, train/validation overlap, and non-empty training examples for every retained class. It retains background images. Source and output directories must be separate and output new/empty. See [training/ppe10.py](https://github.com/tangIwza/Advanctech_Safety_Factory/blob/06d9c46599de696cd88876fea0befb0248d2de2c/training/ppe10.py#L14-L199).

The current self-contained ten-class notebook is generated from the tested dataset preparation module. Defaults in [training/build_notebook.py](https://github.com/tangIwza/Advanctech_Safety_Factory/blob/06d9c46599de696cd88876fea0befb0248d2de2c/training/build_notebook.py#L100-L109): YOLOv8n pretrained weights, target 100 epochs, patience 25, image size 640, batch 8, workers 2, seed 42, GPU device 0, deterministic=True, cache=False, AMP=True, checkpoint save period 10. Validation evaluation explicitly reuses the validation split that selected the checkpoint. These are notebook defaults, not proof that every value was used to create the installed best.pt.

## Recorded checkpoint metrics

[best.metadata.json](https://github.com/tangIwza/Advanctech_Safety_Factory/blob/06d9c46599de696cd88876fea0befb0248d2de2c/models/best.metadata.json#L1-L49) records:

- Best checkpoint epoch: 41; recorded epochs: 41; target: 100.
- Precision: 0.50995; recall: 0.44671; mAP@50: 0.44923; mAP@50–95: 0.27373.
- Weight SHA-256: b1a4c6457086c77f90c8dab5ebf65086f507b380357844bb72486e076f57c984.
- Source kernel: chonathuncheepsathis/advancetech-ppe.

Present as “recorded checkpoint validation mAP@50 44.9%, mAP@50–95 27.4%.” Do not call it overall accuracy, deployment accuracy, all-class PPE compliance accuracy, fire/vehicle accuracy, or a new benchmark run. No independent test result or field precision/recall is established. Runtime attaches the metadata only if its hash matches the installed weights.

The metadata does not prove exact backbone layers, channels, parameter counts or the final deployed model variant. A safe AI diagram shows the task-specific detector blocks. A generic YOLO backbone–neck–detection-head diagram must be labeled conceptual unless the actual checkpoint architecture is inspected.

## Validation limits that affect slides

The existing documentation reports a visible vest missed throughout one 124-frame factory clip, machinery mistaken for shoes and oversized person boxes, plus limited smoke/fire/proximity examples. A display filter reduces shown false shoes but raw boxes still feed PPE rules. The dedicated person model improves some diagnostic counts on two clips, while it does not fix the custom model's missed vest. These correlated, selectively reviewed frames have no exhaustive independent ground truth and cannot establish general precision/recall.

Sources: [PPE factory review](https://github.com/tangIwza/Advanctech_Safety_Factory/blob/06d9c46599de696cd88876fea0befb0248d2de2c/docs/PPE_FACTORY_CCTV_TEST.md), [person review](https://github.com/tangIwza/Advanctech_Safety_Factory/blob/06d9c46599de696cd88876fea0befb0248d2de2c/docs/PERSON_DETECTION_REVIEW.md), [video review](https://github.com/tangIwza/Advanctech_Safety_Factory/blob/06d9c46599de696cd88876fea0befb0248d2de2c/docs/VIDEO_DETECTION_REVIEW.md).

No learned action recognition, identity recognition, model retraining during monitoring, or neural multimodal fusion appears in the examined architecture. Tracking, PPE ownership, zone membership, speed projection, temporal hazard confirmation and output alarms are application logic built around detections.

## Legacy path

`run_app.bat` starts `server.py` on port 8070, serving `static/index.html` with MJPEG streaming and `YOLOPPEEngine`. That older engine uses a global helmet-count comparison (`helmets >= persons`) rather than per-person, per-zone PPE association. It supports image labeling, model upload and labeled-video export; it is a separate testing workbench. The active application launcher is `run_backend.bat` → `backend.main:app` on localhost:8000 → React and WebSocket.

Pinned evidence: [legacy engine](https://github.com/tangIwza/Advanctech_Safety_Factory/blob/06d9c46599de696cd88876fea0befb0248d2de2c/ppe_engine.py#L120-L140), [legacy server routes and static mounting](https://github.com/tangIwza/Advanctech_Safety_Factory/blob/06d9c46599de696cd88876fea0befb0248d2de2c/server.py#L498-L562), [active launcher](https://github.com/tangIwza/Advanctech_Safety_Factory/blob/06d9c46599de696cd88876fea0befb0248d2de2c/run_backend.bat).

The older `ppe-detection.ipynb` is also distinct from the current ten-class notebook: its code initializes YOLOv8n with batch 4, 40 epochs, 640 pixels and cache=True. Do not combine that older notebook's defaults with the recorded current checkpoint metrics.
