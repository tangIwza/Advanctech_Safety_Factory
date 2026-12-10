# Reflective vest example

The checkpoint applies to the original 124-frame factory_cctv_authorized_5_te10.mp4. AiCS selects it by file size and SHA-256, including after renaming or reuploading an identical copy. Activate a PPE zone that requires safety-vest. The local library has a full-frame zone for this video.

The source-view boxes in keyframes.csv were marked against the 1280 × 720 monitor view. Linear interpolation supplies the intervening frames. The foreground worker wears a reflective vest. The seated worker and the worker behind the machine have visible torsos without a vest. Only the legs of the pedestrian at the top edge are visible, so their vest status is unknown. There is a separate box around the fluorescent vest. The original camera footage and attribution are described in [Factory CCTV PPE test](../../docs/PPE_FACTORY_CCTV_TEST.md).

The detector uses the wide view and two magnified regions to classify each person. If the detector misses the partial pedestrian, an appearance model searches the top-edge strip for visible legs using training patches and a median background. Inference uses current frame pixels. The PPE rule reports each tracked person visibly missing their vest. The unknown state suppresses only the vest requirement for that person.

## Reproduce

Run from the repository root with the project Python environment and original video available.

```sh
.venv/bin/python training/authorized_vest/prepare.py
.venv/bin/python training/authorized_vest/finetune.py
.venv/bin/python training/authorized_vest/fit_edge.py
.venv/bin/python training/authorized_vest/audit.py --weights test_videos/authorized_vest_training/weights/vest.pt --name verified --render
.venv/bin/python training/authorized_vest/install.py
```

The first training run writes runs/vest. Ultralytics gives subsequent runs new directory names. Choose the validation-selected best.pt from the intended run when refitting the appearance model. The four original-view YOLO classes follow the order in backend/vest_detector.py. The files in original_labels/ use normalized source-image coordinates. The separate labels/ and images/ directories use the composite model view.

## Recording check

40 frames were used for fitting. Validation used 14 frames. Two additional spans totalling 16 frames were withheld from fitting, with a two-frame buffer around the validation and test spans. The remaining 54 frames were used for replay checks only. These frames all belong to one recording. The initial replay revealed missed top-edge boxes, which prompted the appearance fallback.

At confidence 0.25 and one-to-one box IoU of at least 0.5, all four people and the vest box matched the references on 124/124 frames. Both non-wearers were flagged on every frame. Replay generated two missing-vest history events with distinct track IDs. The wearer and the worker whose torso was out of view generated zero vest alerts. Outputs include verified/report.json, verified/frames.csv and verified/web-playback.json in test_videos/authorized_vest_training. The latter uses the ordinary video playback API, whose decoder can skip frames to maintain playback speed. The separate full-frame audit evaluates every decoded frame. The check establishes behavior on this specific example.
