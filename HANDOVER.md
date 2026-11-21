# AiCS handover

AiCS monitors video for people, personal protective equipment (PPE), and entry into configured safety zones. A FastAPI backend runs Ultralytics YOLO inference and serves a React application. Zones can be rectangles or polygons. PPE rules are evaluated per person; restricted zones alert when a person enters.

## What the new owner needs

- Windows with Python 3.11 (64-bit), Node.js 22.12 or later, npm, and Git.
- The custom YOLO weights, supplied separately as `models/best.pt`. Weights are intentionally excluded from Git. Retrieve `runs/train/weights/best.pt` from the Kaggle kernel `chonathuncheepsathis/advancetech-ppe`, subject to access permissions, or obtain the file from the current owner. The checkpoint metadata and expected SHA-256 are in [models/best.metadata.json](models/best.metadata.json).
- An NVIDIA GPU and current driver for CUDA acceleration, or use CPU. See [GPU setup](docs/GPU_SETUP.md).
- For the configured NWP 561-IP camera shortcut, ONVIF Device Manager installed on the backend computer, Windows PowerShell, and network access to the camera. See the camera section below.

## Install and run on Windows

Open PowerShell in the directory where you want the project, then run:

```powershell
git clone https://github.com/tangIwza/Advanctech_Safety_Factory.git
cd Advanctech_Safety_Factory
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
cd frontend
npx --yes npm@11.6.2 ci --no-fund
npm run build
cd ..
```

Put the trained model at `models/best.pt`. For NVIDIA CUDA, run `setup_gpu.bat` from the project directory after installing dependencies. Then run `run_backend.bat` and open http://127.0.0.1:8000. Stop the server with Ctrl+C in its console. The production frontend build is served by FastAPI, so no separate frontend server is needed for normal use.

The model can be obtained from Kaggle with `kaggle kernels output chonathuncheepsathis/advancetech-ppe -p <output-directory>` after installing and authenticating the Kaggle CLI. Access to that kernel's output is controlled by its owner. Copy the resulting `runs/train/weights/best.pt` to `models/best.pt`.

For frontend development, start the backend in one terminal and run `npm run dev` in `frontend` in another. Open http://127.0.0.1:5173. After frontend edits, run `npm run build` to update the files served by FastAPI.

## Cameras

Select **Live camera** and click **Laptop webcam** for camera index 0 on the backend computer. The **IP camera** button is a shortcut for the original NWP 561-IP camera, using its ONVIF service at `192.168.1.234:16161` and ODM libraries at `C:\Program Files (x86)\Synesis\ODM`. The PowerShell helper is [.runtime/odm-camera-session.ps1](.runtime/odm-camera-session.ps1), and [backend/odm_camera.py](backend/odm_camera.py) runs it.

On the original direct Ethernet setup, the laptop used `192.168.1.254/24` without a gateway. The camera and computer need reachable addresses on the same subnet. Camera addresses and adapter names may differ at a new site; update the helper and its validation before using this shortcut with another camera. The camera may require ONVIF credentials, which are not included. The **Other camera** control accepts a camera index or RTSP/HTTP(S) URL.

If the IP camera fails, check its power, Ethernet link and IP address, then verify ONVIF Device Manager can find it. The shortcut reports disconnected Ethernet and retries failed ONVIF lookups. The shortcut was tested on the original NWP camera; availability and timing depend on the physical connection.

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
