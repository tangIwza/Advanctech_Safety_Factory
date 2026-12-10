# Loaded forklift and pedestrian crossing

This profile is for the 20-second recording 02_forklift_loaded_20s.mp4. It follows the yellow loaded forklift, the visible driver and the two pedestrians who cross toward the doorway. Tiny figures elsewhere, the red tow tractor, and people almost fully obscured by the doorway or the cargo are outside the presentation labels. The two saved forklift pathway polygons define when a pedestrian enters a traffic lane. A driver requires both an operator classification and a matching forklift cab.

The labels use a 960 × 540 reference image, with visually checked keyframes and interpolation between them. The source label archive contains normalized YOLO boxes for all 600 original frames. The detector was fitted to 80 frames using a road crop shared by training and inference. The selected checkpoint is epoch 12. Thirty-six validation frames and fifty test frames were held out in contiguous intervals separated from training by a three-frame buffer. The scope is one camera and one recording.

With the app confidence set to 0.25, this recording profile accepts person and operator candidates from 0.60 and forklift candidates from 0.80. Higher operator-set thresholds take precedence. A visible forklift must span at least 37 pixels in width, a pedestrian 30 pixels in height, and a seated operator 18 pixels in height on the 960 × 540 reference image. The same proportions apply at other playback sizes. An operator also needs a visible forklift with a matching cab.

The all-frame replay matched 524/600 labelled forklift instances, 474/572 pedestrians and 437/511 operators at a one-to-one box IoU of at least 0.50. These ratios measure recall against the original labels. Both crossing pedestrians triggered lane alerts, and the driver triggered zero pedestrian alerts.

From the project root, use the project Python environment to reproduce the workflow.

```sh
.venv/bin/python training/loaded_crossing/prepare.py
.venv/bin/python training/loaded_crossing/finetune.py
.venv/bin/python training/loaded_crossing/evaluate.py test_videos/loaded_crossing_training/weights/loaded.pt --name verified --preview
.venv/bin/python training/loaded_crossing/install.py
```

The installed profile is selected by size and SHA-256 even if the same file is renamed. The clip, weights, review video, label archive and reports are stored locally. The verified directory contains per-frame matches, metrics for each split and a separate playback API check that ran to the end with the two saved zones.
