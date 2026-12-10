# Fire and smoke on macOS

The fire/smoke detector runs separately from the ten-class PPE checkpoint.
Use a **Fire & smoke** rectangle or polygon on the selected source. A detected
box is assigned to the zone when its center lies inside it. The minimum model
confidence is 0.35, or the monitoring setting if higher. Smoke must appear in
three consecutive processed frames. Fire must appear in three consecutive
processed frames, or in two consecutive processed frames each with confidence
at least 0.50. Fire and smoke use class-aware tracks and separate events. Alerts use
the existing local SQLite history and snapshot mechanism. The live display may
show an unconfirmed box before an alert appears.

An enabled Fire & smoke zone also emits separate **Person near fire** and
**Person near smoke** events. A hazard must first pass its existing temporal
confirmation. A detected person's confidence must be at least 0.55 and their
box must remain near a confirmed hazard for two consecutive processed frames.
The gap between the boxes is computed in pixels, accounting for image aspect
ratio, and must be no more than 0.75 times the detected person's box height.
The hazard center must be inside the fire/smoke zone; a person can be outside
the zone and still produce a proximity event. Existing fire and smoke events
remain separate. The thresholds can delay or miss an event, particularly when
the person or hazard is obscured, intermittent, small, or below threshold.
Boxes can also be incorrect or represent duplicate views in edited video.
This is a **2D image-space estimate, not a calibrated real-world distance**.
It must be validated for the target camera and supplemented by appropriate
site safety systems. Person labels display model confidence to aid review.

Settings also provides a separate smoke confidence threshold (default 0.35).
It can be increased independently of the fire threshold; the general
confidence setting remains a floor for both. A higher smoke threshold can
reduce false boxes but can also miss faint or early real smoke. Validate the
setting on labeled footage from the target cameras before relying on it.

Set `FIRE_MODEL_PATH` to override `models/fire-smoke-yolov8n.pt`. On a fresh
checkout, download the model and verify its checksum:

```sh
curl -fL -o models/fire-smoke-yolov8n.pt https://raw.githubusercontent.com/shreyaa4567/industrial-smoke-and-fire-detection/fad6d1dfcea0e21f754e01107310f8452ab93183/best_shreya_v2.pt
shasum -a 256 models/fire-smoke-yolov8n.pt
```

Expected SHA-256: `e9bbc813759db4f55543aa218c4b4e1dfd12ca64aaf2b7818802ad5e279eab05`.
The model is [Industrial Smoke and Fire Detection YOLOv8n on Kaggle](https://www.kaggle.com/models/shreya129/industrial-smoke-and-fire-detection-yolov8),
downloaded from its [developer's repository at commit fad6d1d](https://github.com/shreyaa4567/industrial-smoke-and-fire-detection/tree/fad6d1dfcea0e21f754e01107310f8452ab93183).
The checkpoint reports `0=smoke`, `1=fire`; the application maps these to IDs
2001 and 2000 respectively without changing PPE class IDs. The upstream MIT
license is in [FIRE_MODEL_LICENSE.txt](FIRE_MODEL_LICENSE.txt). Ultralytics and
any video sources have their own terms; check those before redistribution or
commercial deployment.

## Local observations, 5 December 2026

The Mac used CPU inference. For recorded video with an enabled Fire & smoke
zone, the worker normally checks up to five frames per video second. The trained
Firetrace recording profile checks up to 30. When inference is
slower, playback slows down rather than skipping extra frames to catch up. The
confirmation rules refer to processed frames, not consecutive original video
frames. Other video rules retain their previous playback behavior. Live camera
performance still depends on processing and capture speed. Detection and
tracking can miss or split an event. Confidence is a model score, not a measured
probability.

* [Firetrace customer CCTV](https://www.youtube.com/watch?v=fYN0h0N8Wcw): the
  [publisher describes](https://firetrace.co.uk/blog/success-stories/516-firetrace-co2-fire-suppression-system-minimises-downtime-after-cnc-machine-fire)
  a real CNC fire and CO₂ discharge. The published video is edited with an
  enlarged inset. The local excerpt covers original seconds 8–27. The white
  plume may include suppression agent, so a `smoke` label is not proof of
  smoke. The [trained CNC profile and full-clip audit](../training/firetrace_cnc/README.md)
  cover all 569 frames. In the earlier general-model benchmark, sampling one frame
  per second found smoke scores 0.370 at 14s, 0.649
  at 15s, 0.522 at 17s, 0.614–0.642 at 18s, 0.576–0.581 at 19s, 0.493–0.727
  at 20s and 0.376 at 23s. No fire was detected in that sampled set; no
  detections occurred at 8–13, 16, 21–22, or 24–27 seconds. These are sampled
  observations, not an exhaustive frame-by-frame assessment. In one web run
  the worker processed 14 frames and produced no alert.
* [UCF-Crime Arson005](https://huggingface.co/datasets/mteb/ucf-crime/blob/main/videos/Arson/Arson005_x264.mp4)
  is from a real-world surveillance dataset [also listed on Kaggle](https://www.kaggle.com/datasets/minhajuddinmeraj/anomalydetectiondatasetucf).
  The footage shows an arson scene with a vehicle, not a factory. A local
  excerpt starting at source 19s was tested in the web. It produced one smoke
  alert at approximately 7s into the excerpt (confidence 0.6075), with a
  snapshot and history entry; it did not establish a fire alert in that run.
  A separate one-frame-per-second sample of the original did label fire at
  34s (0.473) and 37s (0.522), but not in the other sampled seconds 19–38;
  those isolated boxes do not constitute a confirmed web alert.
  The underlying dataset's provenance and reuse rights for the individual
  clip should be checked before public presentation.

## Follow-up observations, 5 December 2026

After the original tests, the recorded-video sampling change and the two-frame
high-confidence fire rule were tested on the same Arson005 excerpt. The web
processed 101 frames and produced a `fire_detected` event at 12.63s into the
excerpt (source approximately 31.63s), with a score of 0.5163 and a snapshot;
the immediately preceding matched fire box scored 0.7543. The same sampling
rate with the prior three-frame-only rule produced no fire event in that run.
This is a comparison on one clip, not a measured general improvement or model
retraining.

In a separate 5-fps sampled check, the first 19 seconds of Arson005 (chosen as
before visibly flaming footage) produced no confirmed fire detections but did
produce smoke detections that persisted through the smoke rule. In 170 sampled
frames from Arson001 at 20–54s and 240 sampled frames from Arson007 at 48–96s,
there were no confirmed fire detections; two individual fire boxes appeared in
the latter. These segments are a small, manually selected check, not a labeled
test set. The apparent smoke false positives need investigation and validation
before use; changing the fire confirmation rule does not fix them.

An exploratory threshold comparison on 5-fps samples from Arson005 found that
raising smoke confidence from 0.35 to 0.45 reduced starts of confirmed smoke
tracks from 8 to 1 during 95 frames before visible flames, but also reduced
such starts from 3 to 1 during 75 frames with visible flames. Smoke itself was
not exhaustively labeled in those frames. This trade-off is insufficient to
set a new default or estimate false-alarm/recall rates; the separate setting
is provided for controlled evaluation.

Two other public checkpoints (D-Fire YOLOv8n and a YOLO11s checkpoint) were
compared on a small set of still frames from these videos. Neither showed a
clear improvement on this example, so the original model remains in use.
Different datasets, training configuration, lighting, image quality, or
thresholds could cause errors; these observations alone cannot diagnose
underfitting. Compare training versus validation curves and evaluate labeled,
video-separated footage before deciding whether to retrain. Any fine-tuning
should include representative CCTV, negative/confuser scenes and separate
fire and smoke annotations.

Neither example is a site validation or an overall accuracy estimate. Evaluate
against labeled local CCTV, including welding, steam, dust, glare, nighttime and
camera movement. This is supplementary monitoring and does not replace a
certified fire detection or alarm system.
