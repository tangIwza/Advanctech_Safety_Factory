#!/bin/zsh
set -eu
cd "$(dirname "$0")"
export YOLO_CONFIG_DIR="$PWD/backend/data/ultralytics"
export YOLO_OFFLINE=true
exec .venv/bin/python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --workers 1
