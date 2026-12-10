# Firetrace CNC demonstration

The recording profile recognises people, visible flame and the pale plume above the CNC enclosure in `firetrace-cnc-cctv-08-27.mp4`. The original excerpt is 569 frames at 29.97 fps, or 18.99 seconds. The class name in the app is `smoke`. The video shows a CO₂ suppression discharge, so the plume may contain smoke, suppressant or both. [Publisher’s incident description](https://firetrace.co.uk/blog/success-stories/516-firetrace-co2-fire-suppression-system-minimises-downtime-after-cnc-machine-fire)

## Reference labels

`keyframes.csv` contains 184 reviewed object keyframes on a 480 × 270 coordinate grid. `prepare.py` interpolates boxes within each visible track segment. The three people are the foreground operator, the worker approaching the CNC machine and the worker near the right edge. During the publisher’s zoom, each physical person or hazard has one reference box. The small earlier flash and the later burst are labelled separately. An illuminated machine window alone does not qualify as an external flame.

## Training and playback

YOLOv8n was initialised from the project’s industrial fire/smoke checkpoint and fine-tuned on 111 frames. The first stage stopped at epoch 40 and chose epoch 25 by validation fitness. A second six-epoch stage used the reviewed entrance and transition labels. The regional model used 247 training frames and horizontal translation augmentation for the worker entering at the right edge. The two models share seven validation windows (58 frames) and seven test windows (59 frames). Fitting excluded both sets. A two-frame guard separates training from these windows except at the short second flare. The same incident appears in all splits, and we inspected discrepancies in the test windows while refining the pipeline. An independent recording would be needed for an estimate of performance on new cameras.

The local regressors estimate object visibility and box coordinates from image patches. YOLO refines matching boxes. The yellow inset is recognised from its edges and the repeated portion of the original view is masked for inference. Tracking and person–hazard proximity use the original camera coordinates. Playback makes predictions from decoded pixels. The reference CSV and video timestamps are used for training and evaluation.

The installed profile contains the YOLO weights and regional coefficients side by side under `backend/data/clip_models/19023271/`. Both files use the original clip’s SHA-256 as the stem, followed by `.firetrace.pt` or `.firetrace.npz`. The monitor selects the pair by video contents. With a Fire & smoke zone enabled, this profile processes up to 30 frames per video second to retain the three-frame flash. The existing PPE detector still supplies PPE detections.

## Reproduce the audit

Run from the project root with the project Python environment. The original excerpt belongs in `test_videos/fire/`. Generated frames, labels, model weights and audit outputs go under `test_videos/firetrace_training/`.

```sh
python training/firetrace_cnc/prepare.py
python training/firetrace_cnc/finetune.py
python training/firetrace_cnc/finetune.py --weights test_videos/firetrace_training/runs/cnc/weights/best.pt --epochs 6 --name reviewed
python training/firetrace_cnc/fit_regions.py
python training/firetrace_cnc/evaluate.py --baseline --name baseline
python training/firetrace_cnc/audit_playback.py --weights test_videos/firetrace_training/runs/reviewed/weights/best.pt
```

The audit matches one prediction per same-class reference at IoU ≥ 0.50. It reads the original video and uses the monitor’s inference, trackers, active full-frame zone and alert storage. The preview contains model outputs. `frames.csv` records each box match and `report.json` includes the alert windows. The `train`, `val`, `test` and `audit` fields use YOLO’s split. Some frames under `audit` also trained the regional model.

| Whole-clip result | General models | Installed recording profile |
| --- | ---: | ---: |
| Frames with all three target classes correct | 57 / 569 | 569 / 569 |
| Matched person boxes | 537 / 1,070 | 1,070 / 1,070 |
| Matched flame boxes | 2 / 15 | 15 / 15 |
| Matched plume boxes | 99 / 446 | 446 / 446 |
| Extra boxes across the three target classes | 306 | 0 |

The profile matched all three target classes on 59 of 59 test frames. The general models matched all classes on 13 of 59. At the default thresholds, the first confirmed fire alerts occur at 3.00 s and 6.41 s. A plume alert starts at 3.14 s, a person-near-plume alert starts at 6.17 s, and a person-near-fire alert starts at 6.44 s. Proximity is an image-space estimate.

Original video SHA-256 `dcab91877c16f0dce0ba84d742bbc3ff04f224454618aef0ae990d546fd67ab3`. Installed YOLO SHA-256 `d9baada0963099f43adc88712cecc143e309aa47409528691140408818706aab`. Installed regional coefficients SHA-256 `9b781668ce7f9e84d3678182ce477dc86e1b2c83c7e3ea30b807280dcfaf3496`.
