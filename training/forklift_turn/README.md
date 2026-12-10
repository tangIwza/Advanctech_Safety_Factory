# Forklift turn demonstration

The checkpoint is tuned to the original 7_te1 factory recording. Its reference tracks cover the loaded forklift (including forks and cargo), the visible driver in the cab, and the worker at the machine on the right. The recording model learns separate classes for the forklift, the driver and the worker on foot. The live monitor counts both people. It displays “Forklift operator” when it can match the driver prediction to a single forklift cab. Pedestrian walkway and forklift-lane entry rules apply to people on foot. PPE and restricted-access rules also apply to the driver.

## Data and evaluation

The reference boxes use 23 visually reviewed keyframes at 8-frame intervals in a 1440 × 810 coordinate system. Linear interpolation supplies the boxes between keyframes. The training script samples 37 frames. Frames 72–89 are reserved for choosing the checkpoint and frames 122–141 are reserved for testing. Training excludes the seven frames next to each reserved interval. The complete 177-frame audit includes the training frames. All splits show the same camera and event.

From the project root, run the following commands with the project Python environment.

```sh
python training/forklift_turn/prepare.py
python training/forklift_turn/finetune.py
python training/forklift_turn/evaluate.py --name baseline
python training/forklift_turn/evaluate.py --name presentation --weights test_videos/forklift_turn_training/runs/turn_roles/weights/best.pt --render
```

The evaluator reads the original video, matches predictions one-to-one within each class at IoU ≥ 0.50, and records unmatched predictions and missed objects for every frame. It uses confidence 0.25 and the same frame resize as the web monitor. The annotated video draws only model predictions. Reference coordinates are used for scoring and training.

For the local presentation, the audited epoch-22 checkpoint is saved under `runs/turn_roles/weights/presentation.pt` in the training output directory (SHA-256 `c4ed469e7e1e76e5e2938de0c3ccae5f80285bbd78fbbd500680b0b483b94cee`). With the saved forklift-lane polygon and confidence 0.25, the monitor matched all three reference boxes in 177/177 frames. The worker at the machine triggered one continuous intrusion event. The driver triggered zero lane intrusions. These results apply to this recording and zone.

To install a verified checkpoint locally, copy it to `backend/data/clip_models/<video size in bytes>/<video SHA-256>.pt`. When this recording starts, the monitor uses that checkpoint for people and forklifts and shows the clip-trained model indicator. PPE, truck, and fire detection continue to use their own models. Recording profiles are operator-installed model files.

Footage by Oğuzhan Önal and Emre Dandıl, *Video Dataset for Safe and Unsafe Behaviours* (2024), under CC BY 4.0. Frames were extracted, resized and annotated for this demonstration. [Dataset](https://data.mendeley.com/datasets/xjmtb22pff/1) · [License](https://creativecommons.org/licenses/by/4.0/)
