# AiCS handover

AiCS monitors video for people, personal protective equipment (PPE), and entry into configured safety zones. A FastAPI backend runs Ultralytics YOLO inference and serves a React application. Zones can be rectangles or polygons. PPE rules are evaluated per person; restricted zones alert when a person enters.

## What the new owner needs

- Windows with Python 3.11 (64-bit), Node.js 22.12 or later, npm, and Git.
- The custom YOLO checkpoint `best.pt` from the project owner or the [Kaggle run](https://www.kaggle.com/code/chonathuncheepsathis/advancetech-ppe), subject to access permissions. The checkpoint metadata and expected SHA-256 are in [models/best.metadata.json](models/best.metadata.json).
- An NVIDIA GPU and current driver for CUDA acceleration, or use CPU. See [GPU setup](docs/GPU_SETUP.md).
- For the configured NWP 561-IP camera shortcut, network access to the camera; Windows additionally requires ONVIF Device Manager and PowerShell. See the camera section below.

## Install and run on Windows

Clone the project, then replace the example path with the location of the custom checkpoint.

```powershell
git clone https://github.com/tangIwza/Advanctech_Safety_Factory.git
cd Advanctech_Safety_Factory
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\setup_windows.ps1 -PpeCheckpoint "C:\path\to\best.pt"
.\run_backend.bat
```

The setup script verifies the custom checkpoint, copies it to `models/best.pt`, installs dependencies, builds the frontend and fetches the two vehicle checkpoints listed below. Omit `-PpeCheckpoint` if the exact checkpoint is already in `models/`. Add `-SkipVehicleModels` to set up PPE and restricted zones only.

For NVIDIA CUDA, run `setup_gpu.bat` after setup and before starting the backend. Open <http://127.0.0.1:8000> and try **Laptop webcam** or upload a video. Stop the server with Ctrl+C in its console. FastAPI serves the built frontend.

If you have access to the original Kaggle output, run `kaggle kernels output chonathuncheepsathis/advancetech-ppe -p <output-directory>` with the authenticated Kaggle CLI. Pass the downloaded `runs/train/weights/best.pt` to the setup script. To train your own checkpoint, use [ppe-training-10classes.ipynb](ppe-training-10classes.ipynb) and point `PPE_MODEL_PATH` at the resulting weights. Use the [manual setup commands](README.md#เริ่มใช้บนเครื่องนี้) when working with a different checkpoint.

For frontend development, start the backend in one terminal and run `npm run dev` in `frontend` in another. Open http://127.0.0.1:5173. After frontend edits, run `npm run build` to update the files served by FastAPI.

## Cameras

Select **Live camera** and click **Laptop webcam** for camera index 0 on the backend computer. The **IP camera** button is a shortcut for the original NWP 561-IP camera, using its ONVIF service at `192.168.1.234:16161`. On macOS it queries ONVIF directly; on Windows it uses ODM libraries at `C:\Program Files (x86)\Synesis\ODM` via [.runtime/odm-camera-session.ps1](.runtime/odm-camera-session.ps1).

On the original direct Ethernet setup, the laptop used `192.168.1.254/24` without a gateway. The camera and computer need reachable addresses on the same subnet. Camera addresses and adapter names may differ at a new site; update the helper and its validation before using this shortcut with another camera. The camera may require ONVIF credentials, which are not included. The **Other camera** control accepts a camera index or RTSP/HTTP(S) URL.

If the IP camera fails, check its power, Ethernet link and IP address. On Windows, also verify ONVIF Device Manager can find it. The shortcut was tested on the original NWP camera; availability and timing depend on the physical connection.

For an enabled PPE zone, a tracked person with missing required PPE must be observed continuously for 8 seconds before ADAM output DO4 (orange light) and DO1 (Alarm 1) are requested. The timer restarts if the person is no longer reported as missing PPE, their track changes, the zone is edited, the source changes, or monitoring pauses/stops. Visual alerts are immediate. The Input source mute control suppresses the audible DO1/DO2 outputs; the light can remain active. Continuous detection can still be wrong or interrupted by occlusion, so validate the camera view and detection results before relying on the physical warning.

## Vehicle pathways

In Live Monitoring, start a source and draw a rectangle or polygon. Choose **Truck pathway** or **Forklift pathway** in the zone editor. Each zone counts its selected vehicle class and records a vehicle-exit alert when a tracked vehicle of that class moves from inside to outside. Both zone types alert when a person is detected inside. Previously saved Vehicle pathway zones continue to count both classes and can be changed to a specific class in the editor.

The selected zone anchor is the bounding box bottom-center or centroid. A detection on the boundary counts as inside. An exit requires an inside and an outside observation tied to the same track. A vehicle disappearing behind an obstacle can interrupt that track and cause the system to miss its exit.

To estimate speed in km/h, create or edit a truck/forklift pathway and open **Speed calibration**. The default method is **Draw a reference line (default 1 m)**. On the video preview, drag a line or click its two ends across a ground segment whose actual length is known. The preview freezes when drawing starts. The reference distance defaults to 1 metre and can be changed to match the measured segment. Save the zone; select it in Live Monitoring to see the reference line. The tracker converts pixel displacement using this local pixels-to-metres scale, accounting for the image width and height. A single line does not correct perspective: place it near the vehicle's travel area and validate the result against a known speed.

Existing width/length calibrations remain supported under **Ground rectangle / perspective calibration**. Draw a rectangle or mark the four corners of a flat rectangular section of the lane with a polygon. For a four-corner polygon, click the two corners across the lane first, then the other two in order around the perimeter. Enter the real width and length of the marked section. For other polygon shapes, the dimensions refer to the enclosing rectangle in the image; the original polygon still defines where the rule applies.

AiCS maps the four image corners to a ground rectangle of those dimensions and projects each vehicle's bounding box bottom-center into it. It divides the resulting displacement in metres by the elapsed time over roughly half a second, then multiplies by 3.6. It uses video timestamps for recordings, falling back to frame index divided by source FPS, and frame arrival time for live cameras. It shows px/s when a tracked vehicle lacks an applicable ground calibration. When calibrated zones overlap, the label shows the estimate from the smallest matching area, and each zone evaluates its own limit.

Enter **Maximum speed (km/h)** to enable overspeed alerts for the vehicle class assigned to that pathway. Leave it blank to show speed without overspeed alerts. The estimate depends on the marked corners, dimensions, camera position, and tracking quality. Measure and validate the lane against a known vehicle speed before using the limit operationally. Recalibrate if the camera moves or its zoom changes.

Pathways use `models/yolo11s.pt` for people when available, falling back to the PPE checkpoint's person class if it is missing; see `PPE_PERSON_MODEL_PATH` in the README. Trucks use `models/yolo11s.pt`, and forklifts use `models/forklift-yolov8s.pt`. Set `TRUCK_MODEL_PATH` or `FORKLIFT_MODEL_PATH` to override vehicle weights. AiCS runs the model for each class requested by an enabled pathway, using the configured confidence threshold and inference device. Mixed pathways require both vehicle models.

For bends, calibrate appropriate short, flat segments with measured dimensions and validate against a known speed. The estimate uses displacement between two positions over roughly half a second, so it can underestimate curved travel; turning also changes the box bottom-center. For forklift and pedestrian CCTV clips, sample observations and download links, see [docs/CCTV_CLIPS_TH.md](docs/CCTV_CLIPS_TH.md).

Vehicle weights are fetched from their upstream sources and checked by SHA-256. The truck model is the official Ultralytics YOLO11-S checkpoint. The starting forklift model is [keremberke/yolov8s-forklift-detection](https://huggingface.co/keremberke/yolov8s-forklift-detection) at revision `e81851d`. The following commands are for manual setup. Compare the hashes with the corresponding values in [setup_windows.ps1](setup_windows.ps1). Verify licensing before redistribution or commercial use.

```powershell
curl.exe -L --fail -o models/yolo11s.pt https://github.com/ultralytics/assets/releases/download/v8.3.0/yolo11s.pt
curl.exe -L --fail -o models/forklift-yolov8s.pt https://huggingface.co/keremberke/yolov8s-forklift-detection/resolve/e81851d/best.pt
Get-FileHash models/yolo11s.pt, models/forklift-yolov8s.pt -Algorithm SHA256
```

The forklift model is an initial checkpoint, not validated for this site's camera angles. The truck model labeled some small yard vehicles as trucks in the supplied factory footage. Evaluate with labeled examples of both vehicles and people, including distances, occlusions and lighting conditions, before relying on pathway alerts.

## Project map

| Location | Purpose |
| --- | --- |
| `backend/main.py` | FastAPI endpoints, WebSocket stream, access controls |
| `backend/monitor.py` | Camera/video capture, inference worker, stream lifecycle |
| `backend/rules.py`, `backend/geometry.py` | PPE association, zone and alert evaluation |
| `backend/store.py` | SQLite persistence, uploaded videos and alert snapshots |
| `frontend/src/` | React interface, video canvas, zone editor and alert feed |
| `training/` and `ppe-training-10classes.ipynb` | SH17 data preparation and model training |
| `docs/` | GPU, UI theme, polygon and validation details |

`backend/.env.example` lists supported environment variables. Set them in the process environment before starting; the example file is documentation and is not automatically loaded. Runtime data defaults to `backend/data/`, and uploaded videos and snapshots are local. The database and uploaded files are excluded from Git, so back them up separately if they need to be transferred.

## Verify and troubleshoot

```powershell
.\.venv\Scripts\python.exe -m pip install -r backend/requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest backend/tests tests -q
cd frontend
npm test
npm run build
```

Visit http://127.0.0.1:8000/health for backend health and http://127.0.0.1:8000/api/classes for the loaded model classes and selected device. If the backend cannot start, check `models/best.pt`, dependencies and the console output. If a camera disconnects, reconnect its power and LAN cable and retry.

The included checkpoint metadata reports a best validation mAP50 of 0.44923 at epoch 41. Validate the model, camera views and alert rules in the target environment before relying on them operationally.

## Deployment and ownership

The default launcher binds to localhost for a single backend worker. Production mode requires `PPE_ENV=production`, a random `PPE_API_TOKEN` of at least 32 URL-safe characters, and explicit allowed origins. Review authentication, TLS, backups, network exposure and host access before deployment. Never commit tokens, camera credentials, videos, personal data, the database, or local runtime logs. Review licensing of Ultralytics, the dataset, model weights and other dependencies before commercial deployment or redistribution.

Existing users should transfer separately the model weights, needed videos, configuration, and any approved database/snapshot backup. Confirm who maintains the Kaggle kernel, GitHub repository, camera accounts and deployment machine.
