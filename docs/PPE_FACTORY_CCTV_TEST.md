# Factory CCTV PPE test — 5 December 2026

## Footage and attribution

The two original, unedited MP4 files in `test_videos/ppe/` were obtained from Önal and Dandıl, *Video Dataset for Safe and Unsafe Behaviours*, Mendeley Data (2024), DOI [10.17632/xjmtb22pff.1](https://doi.org/10.17632/xjmtb22pff.1), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The [associated paper](https://pmc.ncbi.nlm.nih.gov/articles/PMC11367630/) describes IP security-camera footage recorded, with permission, at a metal and plastics factory in Eskişehir, Turkey. Both selections are from the same site and camera viewpoint.

| Local file | Original file and category | Duration | What can be seen |
| --- | --- | ---: | --- |
| `factory_cctv_authorized_5_te10.mp4` | `5_te10.mp4`, authorized intervention | 4.97 s | Several workers near machinery; one wears a fluorescent vest. The wearer is partly cropped by the bottom of the frame. |
| `factory_cctv_walkway_4_te3.mp4` | `4_te3.mp4`, safe walkway | 4.18 s | A worker walks along the aisle and another works near machinery. |

The source dataset's behavior categories are not PPE annotations. A fluorescent intervention vest visible in this footage is treated as the test target; whether any particular PPE is actually mandated by this factory is unknown. People are partly obscured or distant, so their complete equipment cannot always be verified.

For the later per-person training and all-frame replay of the authorized-intervention clip, see the [reflective vest recording check](../training/authorized_vest/README.md). The observations below describe the original general-model baseline.

## Method

The existing `models/best.pt` ten-class PPE model was used with the application's current confidence threshold of 0.25 and 640-pixel inference size. Frames were resized to 1280 × 720 by the application. The clips were uploaded to the local video library. For each clip, a new full-image PPE test zone required class 9 (`safety-vest`), using the person centroid. This is a hypothetical test rule, not a finding that the factory requires vests. Existing sources, zones, settings and model weights were preserved. Running the clips generated test events in Alert History.

The app was exercised from video upload through playback, model inference, zone evaluation and alert history; the alert history was also checked in the browser. The running API was polled, collecting 55 distinct reported frames for the first clip and 46 for the second. These are observed processed frames, not every original video frame or independent examples. Separately, model inference was run on frames sampled every 0.5 seconds (10 samples and 9 samples respectively); the raw observations are saved with the videos in `test_videos/ppe/*-sampled.json` and `web-test.json`.

## Observations

- **Vest clip:** The API observations contained a person detection in 55/55 observed frames, but no `safety-vest` detection in 0/55. The clearly visible vest wearer was frequently missed as a person. At approximately 4.41 s the system detected that wearer as a person (confidence 0.35) but did not detect their vest and marked that track as missing it. This is a false missing-vest result for the test rule. Other workers are present, so not every missing-vest result in this clip can be assigned to the vest wearer.
- **Walkway clip:** The API observations contained a person detection in 46/46 observed frames and a `safety-vest` detection in 0/46; the hypothetical missing-vest rule produced results. At approximately 2.21 s the walking worker was detected at confidence 0.8248 and flagged for missing a vest, consistent with the visible clothing under the hypothetical test rule. This does not establish the site's real PPE policy.
- A helmet detection appeared in one observed frame of the walkway clip; it was not independently confirmed as correct. These clips do not establish helmet-detection performance. Occlusion, viewing angle, small objects and the bottom-edge crop all constrain interpretation.

The small, correlated sample has no frame-by-frame human-annotated PPE ground truth, so it cannot support a precision, recall, mAP or underfitting diagnosis. The results do show a concrete missed vest and false missing-PPE result that warrant evaluation on a larger, separately labelled set of factory-camera footage, including clear vest and helmet positives and negatives. Inference-size experiments on one frame did not recover the vest, so model or threshold settings were not changed to claim an improvement.
