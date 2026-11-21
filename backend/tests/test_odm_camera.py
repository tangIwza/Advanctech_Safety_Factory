import subprocess
from unittest.mock import Mock

import pytest

from backend import odm_camera


@pytest.mark.parametrize("first", [
    subprocess.CompletedProcess([], 20, stdout=""),
    subprocess.CompletedProcess([], 22, stdout=""),
    subprocess.TimeoutExpired([], timeout=30),
])
def test_profile_lookup_recovers_on_retry(monkeypatch, first):
    stream = "rtsp://192.168.1.234/example"
    run = Mock(side_effect=[first, subprocess.CompletedProcess([], 0, stdout=stream)])
    monkeypatch.setattr(odm_camera.subprocess, "run", run)
    monkeypatch.setattr(odm_camera.time, "sleep", lambda seconds: None)
    assert odm_camera._resolve_streams(["test-helper"]) == [stream]
    assert run.call_count == 2


@pytest.mark.parametrize(("code", "calls", "detail"), [
    (10, 1, "libraries"),
    (20, 2, "media profiles"),
    (21, 2, "empty media profile list"),
    (22, 2, "RTSP stream URL"),
    (23, 1, "Ethernet is disconnected"),
])
def test_lookup_reports_failed_stage(monkeypatch, code, calls, detail):
    run = Mock(return_value=subprocess.CompletedProcess([], code, stdout=""))
    monkeypatch.setattr(odm_camera.subprocess, "run", run)
    monkeypatch.setattr(odm_camera.time, "sleep", lambda seconds: None)
    with pytest.raises(RuntimeError, match=detail):
        odm_camera._resolve_streams(["test-helper"])
    assert run.call_count == calls
