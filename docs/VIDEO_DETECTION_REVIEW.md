# Review of four local videos — 5 December 2026

## Shoe false positive

The PPE checkpoint classified part of the machine at the lower left of the two factory clips as `shoes`. In some frames it also classified that same machine area as a low-confidence person. The model weights were not retrained or replaced.

The live display, its counts and new alert snapshots now omit `shoes` / `safety-shoes` boxes unless they overlap a detected person at the configured PPE association threshold and that person has confidence at least 0.40. This is a presentation filter, not an improvement to the checkpoint: raw detections remain the input to PPE rules. A real shoe may be hidden if the person is not detected, is below 0.40, or the boxes do not sufficiently overlap; a false shoe overlapping a person may still be shown. A filtered display and the result used for a rule may therefore differ. The live screen explains that a missing box is not proof of missing shoes. Existing snapshots are not modified.

All original frames in the two factory clips were decoded and independently passed through the model at confidence 0.25, with the application's resize and 640-pixel inference settings:

| Clip | Decoded frames | Raw shoe boxes at the visibly erroneous machine area | Those machine-area boxes displayed after filtering | All shoe boxes displayed |
| --- | ---: | ---: | ---: | ---: |
| Walkway | 104 | 79 | 0 | 75 |
| Fluorescent vest | 124 | 132 | 0 | 0 |

The machine region was identified for this particular camera view (normalized x1 < 0.13, y1 > 0.6, x2 < 0.16, y2 < 0.8); this is an evaluation region only and is not used by the filter. The displayed shoe boxes in the walkway clip include a visually plausible example at the walking person's foot. Their count is not a measure of accuracy; not every box has been independently annotated. Frames in a video are correlated. The confidence cutoff was explored on these clips and needs evaluation on separately labelled footage before generalizing. The fluorescent vest remains undetected by the PPE model on every decoded frame of its clip. The application can therefore issue a false missing-vest result.

## Other video checks

Four videos were tested through the API of a separate local web instance with the same checkpoints and confidence settings, avoiding disruption to the main application's zones and alert history. Both factory clips produced PPE-zone results; no shoe box from the identified machine region appeared in the observed web frames. An isolated helmet box was also seen at the image edge of the CNC clip without an associated person, and the walkway clip produced a low-confidence helmet box on the walking person's head; neither is independently verified as a real helmet. There is no verified positive helmet example in these clips on which to validate a new helmet filter. The Arson clip produced separate confirmed fire and smoke events; the CNC clip produced a confirmed smoke event. The CNC fire model displayed one transient fire box near 6.41 seconds, but this did not satisfy the existing temporal confirmation rule. The footage contains a small orange flame-like region there, so the absence of a confirmed fire event is a material limitation, not proof that the model works correctly.

One-frame-per-second raw-inference checks were also performed on all four clips. Three existing fire/smoke checkpoints were compared at 640 pixels: the current model, D-Fire YOLOv8n and the YOLO11s comparison model. The alternatives gave different isolated detections but did not demonstrate a clear improvement across both fire and smoke. The current model was also tested at 640, 960 and 1280 pixels on 20 sampled frames each from short Arson, CNC and factory segments; neither higher resolution produced a confirmed fire event in those segments, and CPU inference was slower. These checks do not establish general accuracy. The existing fire model and thresholds remain unchanged.

Raw machine-readable observations are stored locally under `test_videos/audit_2026-12-05/` (ignored by Git). The clips have no exhaustive frame-by-frame object labels, and only the two factory videos were processed at every original frame for this PPE review. None of these checks proves that all detections or alerts in any video are error-free. Reliable improvement requires an independent, representative, labelled CCTV test set, followed by model evaluation or retraining as needed.
