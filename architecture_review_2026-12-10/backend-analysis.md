# Main backend architecture evidence

Verified live GitHub main: `06d9c46599de696cd88876fea0befb0248d2de2c` on 10 December 2026 (Asia/Bangkok). Local HEAD `a1747b4` is the CCTV branch ancestor, five commits behind main. This report combines fetched main files with unchanged local files confirmed by GitHub compare. Static code analysis only; no physical device or inference benchmark was run.

## System architecture wording for slides

**AiCS is an edge-hosted, single-source safety monitoring application.** A React browser operates a FastAPI service on a Windows or macOS host. The service captures one camera or one video playlist at a time, runs local YOLO models, evaluates configurable zones, persists alert evidence in SQLite and local JPEG files, streams the latest frame and state to viewers, and optionally controls an ADAM device through Modbus TCP.

The implementation is a modular monolith: API, inference orchestration, business rules, storage and hardware control are Python modules inside one backend process, rather than independent network services. Models execute sequentially in one decoder/inference thread; FastAPI's async loop handles WebSockets and the ADAM follower. Synchronous API handlers use FastAPI's worker pool. Shared state is protected with reentrant locks.

## Exact AI inference sequence

1. **OpenCV acquisition:** webcam index, RTSP/RTSPS/HTTP(S) camera, uploaded file or a sequential playlist. Source-specific zones are loaded from SQLite. Camera discovery is a separate ONVIF lookup before acquisition.
2. **Preprocessing:** downscale only when needed to fit within 1280×960; each YOLO adapter applies its configured inference image size and normalizes detections to xyxy coordinates in [0,1].
3. **Custom PPE detection:** `models/best.pt`, a ten-class detection checkpoint. Its person output is replaced by `models/yolo11s.pt` person detections when that optional model exists; all PPE outputs and original class IDs remain intact. Otherwise custom checkpoint person detections are retained.
4. **Conditional vehicle detection:** enabled truck/forklift pathway zones select which detector(s) run. Truck: `yolo11s.pt`; forklift: `forklift-yolov8s.pt`. The adapters map labels into app IDs truck=1000, forklift=1001. This stage follows PPE/person inference; it is not GPU-parallel fanout.
5. **Conditional fire/smoke detection:** enabled fire/smoke zones activate `fire-smoke-yolov8n.pt`; app IDs fire=2000, smoke=2001. Both confidence floors are 0.35; smoke can have a stricter operator setting.
6. **Temporal association:** separate person, class-aware vehicle, and class-aware hazard IoU trackers. Vehicle IDs are negative, hazard IDs are offset by 1,000,000. These are short-lived object tracks, not personal identity recognition.
7. **Spatial/temporal rules:** assign each PPE box to at most one person using overlap; compare observed PPE with zone requirements; test feet/centroid against rectangle/polygon; identify pedestrian intrusion and vehicle inside→outside transitions; estimate calibrated speed by a ground-plane homography over approximately 0.5 seconds. Fire/smoke must persist for three processed observations, or fire with confidence ≥0.50 for two consecutive observations. Person-near-hazard requires confirmed hazard, person confidence ≥0.55, image gap ≤0.75 person heights, and two observations.
8. **Outputs:** current violations feed independent (a) event deduplication/persistence, (b) selected hardware alarm demand. Browser streaming receives JSON detections/zones/alerts plus the raw JPEG frame. Browser draws live overlays; stored evidence snapshots are annotated server-side.

## Hardware trigger semantics: do not label all alerts as ADAM triggers

| Condition | Source eligibility | Demand |
|---|---|---|
| Missing PPE persists for ≥8 seconds on the same zone version and track | Recorded video or live camera | DO1 + DO4 |
| Pedestrian intrusion in an enabled pathway whose classes include forklift | Recorded video only | DO1 + DO4 |
| Confirmed fire or smoke | Recorded video only | DO2 + DO5 |
| Forklift overspeed | Recorded video only | DO2 + DO5 |
| No qualifying violation for 2 seconds | Applicable monitored source | DO3 |
| Paused/stopped/not running, or no processed frame for ≥2 seconds | Any | No output demand |

`person_near_fire`, `person_near_smoke`, restricted-zone intrusion outside forklift pathways, vehicle exits, and truck overspeed are software events without their own automatic output mapping. Fire/smoke events themselves already drive DO2/DO5 on recorded sources. Multiple conditions can combine output pairs. The 8-second PPE delay uses monotonic wall-clock time, not a recording's playback timestamp; missed observations/track changes/zone-version changes reset continuity. The follower checks demand about every 50 ms but processing/device latency varies.

The device endpoint is currently hard-coded to `10.0.0.1:502`, device ID 1; DO1–DO5 map to coils 17–21. An async ownership lock serializes manual and automatic control. The mute setting removes only DO1/DO2 from demanded sets; paired DO4/DO5 remain. Muting tries to confirm DO1/DO2 off via coil readback; other automatic state is commanded state rather than continuous readback telemetry. Do not infer physical lamp/buzzer wiring from channel numbers alone.

## Persistence and real-time contract

- SQLite WAL database `backend/data/safety.sqlite3`: `meta`, `zones`, `videos`, `alerts`; zones and alert detail use validated JSON payloads. Source ID partitions zone configurations. Alert acknowledgement and resolution are separate timestamps.
- Uploaded files and evidence JPEGs live in `backend/data/uploads` and `backend/data/snapshots`. A new violation group writes an annotated JPEG and creates one alert per deduplication key `(zone_id, track_id, kind, missing_class_ids)`; disappearance resolves after the configured delay (default 1.5 seconds). Restart closes unfinished alerts. Default retention is 30 days / 5000 alerts, enforced on startup and new events rather than a periodic background job.
- `/ws/stream`: JSON packet followed by binary JPEG on state revision; sequence/frame ID, dimensions, state, source, playlist, counts, detections, zone results, violations and latest 50 alerts. Latest-state polling every 75 ms means frames may be coalesced. Idle heartbeat every 10 seconds, send timeout 8 seconds, maximum 16 viewers.
- REST controls stream lifecycle, zones, settings, uploads, alert history, acknowledgement, snapshots and CSV export. `/ws/adam` is separate manual hardware control; `/api/adam/alarm` gets/sets mute.
- Production uses a shared bearer token and explicit origins. This is one operator workspace, with no per-user role model. Built frontend is served from the same FastAPI origin. Launcher binds 127.0.0.1:8000 with one Uvicorn worker.

## Practical architecture limits to retain in speaker notes

1. One active source per backend; a playlist is sequential playback, not concurrent multi-camera analysis. More Uvicorn workers would duplicate in-memory monitors, trackers and hardware ownership.
2. The PPE/person model is warmed at startup; vehicle/fire models load lazily and can fail when first enabled. `/health` reports basic backend readiness, not camera connectivity, all optional model readiness or ADAM health.
3. Tracking is greedy IoU with a 2-second lifetime, so occlusion and crowding can interrupt continuity. PPE absence is absence of a detected associated box, not direct proof that equipment is absent.
4. Fire proximity uses image geometry, not distance in metres. Speed requires measured ground dimensions, stable camera and planar calibration. Complex polygons fall back to bounding-rectangle ground mapping.
5. The default `max_fps=15` is a cap, not a measured throughput guarantee. PPE, person and enabled auxiliary detectors add sequential cost. Recorded fire sources are sampled at 5 video frames per second, slowing playback when needed rather than skipping extra evidence.
6. Device communication failures log errors and attempt outputs-off; a physical disconnection cannot guarantee the real device's state. This implementation is a monitoring/demo control path, with no implemented safety-rated controller claim.

## Pinned source references

- [Application lifecycle and API, main.py L61–88](https://github.com/tangIwza/Advanctech_Safety_Factory/blob/06d9c46599de696cd88876fea0befb0248d2de2c/backend/main.py#L61-L88)
- [WebSocket state/JPEG protocol, main.py L309–353](https://github.com/tangIwza/Advanctech_Safety_Factory/blob/06d9c46599de696cd88876fea0befb0248d2de2c/backend/main.py#L309-L353)
- [Single worker/source lifecycle and playlists, monitor.py L114–248](https://github.com/tangIwza/Advanctech_Safety_Factory/blob/06d9c46599de696cd88876fea0befb0248d2de2c/backend/monitor.py#L114-L248)
- [Capture, sequential model calls and trackers, monitor.py L260–385](https://github.com/tangIwza/Advanctech_Safety_Factory/blob/06d9c46599de696cd88876fea0befb0248d2de2c/backend/monitor.py#L260-L385)
- [Confirmation, persistence and hardware demand, monitor.py L427–532](https://github.com/tangIwza/Advanctech_Safety_Factory/blob/06d9c46599de696cd88876fea0befb0248d2de2c/backend/monitor.py#L427-L532)
- [Hardware timing and output mappings, adam.py L11–165](https://github.com/tangIwza/Advanctech_Safety_Factory/blob/06d9c46599de696cd88876fea0befb0248d2de2c/backend/adam.py#L11-L165)
- [Manual control and mute/readback, adam.py L168–262](https://github.com/tangIwza/Advanctech_Safety_Factory/blob/06d9c46599de696cd88876fea0befb0248d2de2c/backend/adam.py#L168-L262)
- [PPE/person composition, detector.py](https://github.com/tangIwza/Advanctech_Safety_Factory/blob/06d9c46599de696cd88876fea0befb0248d2de2c/backend/detector.py)
- [Pure rules and IoU tracker, rules.py](https://github.com/tangIwza/Advanctech_Safety_Factory/blob/06d9c46599de696cd88876fea0befb0248d2de2c/backend/rules.py)
- [SQLite and retention, store.py](https://github.com/tangIwza/Advanctech_Safety_Factory/blob/06d9c46599de696cd88876fea0befb0248d2de2c/backend/store.py)
- [Speed projection, speed_calibration.py](https://github.com/tangIwza/Advanctech_Safety_Factory/blob/06d9c46599de696cd88876fea0befb0248d2de2c/backend/speed_calibration.py)
- [Single-process launcher](https://github.com/tangIwza/Advanctech_Safety_Factory/blob/06d9c46599de696cd88876fea0befb0248d2de2c/run_backend.bat)

## Slide-ready AI caption

“Local YOLO models detect people, PPE, vehicles, fire and smoke. A deterministic layer then associates equipment with each person, tracks objects, checks configured zones and confirms temporal events. The application streams live results and stores alert evidence; selected conditions also request ADAM digital outputs.”

## Slide-ready system caption

“One edge computer connects the camera, AI inference service, local alert database and optional ADAM I/O. Operators configure zones, watch live results and review evidence in the browser. HTTPS/REST handles controls and history; WebSockets carry frame/state updates and manual I/O control; Modbus TCP connects the backend to ADAM.”
