# Review of people detected around factory machinery — 5 December 2026

In two supplied screenshots, the PPE model draws oversized `person` boxes across stationary machinery. Both views also contain partially occluded workers behind the machinery; the issue is that the boxes extend over the machinery and do not reliably describe the visible people. Such boxes can create false PPE or restricted-zone events.

When `models/yolo11s.pt` is available, AiCS now uses its person class for people and the existing `best.pt` checkpoint for wearable PPE. The person output is mapped to the existing person class ID before tracking, counting and all rule evaluation, rather than filtering only the display. A class-aware YOLO NMS IoU threshold of 0.45 was used in this comparison. If the person model file is absent, the existing PPE person output remains available as a fallback and the UI/model API identifies the fallback. The models can disagree and person detection can still miss or invent people. Person confidence still follows the monitoring confidence setting. Using the additional model consumes more compute.

## Comparison

On all decoded frames from the two factory videos, both models were run independently at confidence 0.25 and 640-pixel inference size. A camera-specific diagnostic region flagged oversized boxes left of 20% image width with height greater than 23% of frame height. This diagnostic is for measurement only: no fixed image location was added to the product.

| Clip | Frames | Old oversized boxes in that region | New oversized boxes | Walking-person region, old/new | Vest-wearer region, old/new |
| --- | ---: | ---: | ---: | ---: | ---: |
| Walkway | 104 | 19 | 0 | 104 / 104 frames | Not applicable |
| Vest | 124 | 3 | 0 | Not applicable | 5 / 96 frames |

The walking and vest figures count frames with a box in approximate image regions, not manually verified precision or recall. Vest-wearer boxes can be incomplete or overlap other people. Camera angles, occlusion and overlapping workers can still cause missed or duplicated people, and the new model may behave worse on other footage. This small comparison cannot establish general accuracy. On these sampled runs the extra person model averaged about 56–58 ms per frame on this Mac, in addition to PPE and any fire/vehicle inference.

The new person detector does not improve `best.pt`'s ability to detect the fluorescent vest: it missed the visible vest in the prior test. The system can still report that a vest is missing for someone who is wearing one, so the alerts need verification and a representative, separately labelled PPE test set. Raw per-frame comparison data is stored locally in `test_videos/audit_2026-12-05/person-comparison.json` (ignored by Git).
