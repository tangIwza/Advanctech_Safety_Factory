import subprocess
from unittest.mock import Mock
from xml.etree import ElementTree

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


def test_portable_onvif_resolves_local_stream_and_rejects_external(monkeypatch):
    replies = [
        '<root><Media><XAddr>http://192.168.1.234:16161/onvif/Media</XAddr></Media></root>',
        '<root><Profiles token="main&amp;1"/><Profiles token="secondary"/></root>',
        '<root><Uri>rtsp://192.168.1.234/main</Uri></root>',
        '<root><Uri>rtsp://another-host/stream</Uri></root>',
    ]
    request = Mock(side_effect=[ElementTree.fromstring(item) for item in replies])
    monkeypatch.setattr(odm_camera, '_onvif_request', request)
    assert odm_camera._resolve_onvif_streams() == ['rtsp://192.168.1.234/main']
    assert 'main&amp;1' in request.call_args_list[2].args[1]


def test_portable_onvif_rejects_media_service_on_other_host(monkeypatch):
    request = Mock(return_value=ElementTree.fromstring('<root><Media><XAddr>http://other-host/Media</XAddr></Media></root>'))
    monkeypatch.setattr(odm_camera, '_onvif_request', request)
    with pytest.raises(RuntimeError, match='media service'):
        odm_camera._resolve_onvif_streams()
    assert request.call_count == 1
