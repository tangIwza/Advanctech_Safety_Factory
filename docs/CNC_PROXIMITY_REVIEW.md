# CNC clip: person and hazard review — 5 December 2026

## Footage review

Reviewed the local `firetrace-cnc-cctv-08-27.mp4` excerpt at the application's sampled rate of about five processed frames per second (95 observed frames). The publisher's edited footage superimposes an enlarged inset on top of the original camera view. The same worker and plume can consequently appear twice in one frame. This is not representative of an unedited single-camera frame and can create duplicate detections or misleading apparent distances.

At about 6.6–7.0 seconds, person boxes occur on the white plume or machinery, while a worker is partly obscured nearby. In these observations some suspect person scores were about 0.38–0.51. At other moments the same real worker is detected in the inset and the original view, and their track ID can change when the view changes or the person is obscured. The model can miss a person or generate false boxes; displaying a confidence score does not make an individual box correct. These examples do not establish accuracy on other cameras. The white plume in this publisher's video may include the suppression agent, so a `smoke` model label cannot establish the substance.

## New proximity alerts

The existing fire/smoke zone now emits `person_near_fire` and `person_near_smoke` events in addition to the separate hazard events. A confirmed hazard and a person at confidence >= 0.55 must remain within the image-space gap for two processed frames. The allowed gap is 0.75 times the person's detected height in pixels. The hazard center must be in an enabled fire/smoke zone; the nearby person need not be inside that zone. The event includes both boxes, confidence values, the approximate gap ratio and a snapshot. This is an uncalibrated 2D heuristic, not an actual distance, and can miss true people, especially under smoke or occlusion. The confidence and temporal requirements aim to reduce some transient false-person proximity alerts; they do not remove hallucinated person detections or guarantee safe operation. See `FIRE_SMOKE.md` for details.

## Local test

In an isolated local server using the real checkpoints and the video, a fire/smoke zone covering the image produced three `person_near_smoke` events. The first appeared around 6.41 seconds as a worker approached the plume; later events appeared around 7.81 and 10.41 seconds. Snapshot review shows the first event's highlighted person and detected plume in the enlarged inset. Multiple events can refer to the same worker because hazard detection or person tracking is interrupted. Filtering the new event type and opening a snapshot were checked in the browser. Fire/smoke alerts still appeared separately.

The model produced one short-lived fire box around 6.41 seconds but no confirmed fire event in this run; consequently a real `person_near_fire` event could not be demonstrated from this footage. The fire variant, confirmation behavior, distant-person case and low-confidence case were checked with controlled test detections. Detection can still miss the small visible flame or confuse smoke, glare and suppression discharge. No model weights were retrained. The JSON observations and an example snapshot from this local run are stored in `test_videos/audit_2026-12-05/`, which is ignored by Git.
