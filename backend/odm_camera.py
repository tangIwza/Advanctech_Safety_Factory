import logging
import os
from pathlib import Path
import subprocess
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import ProxyHandler, Request, build_opener
from xml.etree import ElementTree
from xml.sax.saxutils import escape

from .config import ROOT

logger = logging.getLogger(__name__)
CAMERA_HOST = "192.168.1.234"
DEVICE_SERVICE = f"http://{CAMERA_HOST}:16161/onvif/device_service"
LOOKUP_ERRORS = {
    20: "ONVIF did not return the media profiles from 192.168.1.234:16161.",
    21: "The NWP camera returned an empty media profile list.",
    22: "The camera's media profiles did not provide a usable local RTSP stream URL.",
}


def _resolve_streams(command: list[str]) -> list[str]:
    for attempt in range(2):
        try:
            result = subprocess.run(
                command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                text=True, errors="replace", timeout=50, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except OSError:
            raise RuntimeError("Windows PowerShell could not start the IP camera helper.") from None
        except subprocess.TimeoutExpired:
            failure = "The ONVIF lookup timed out at 192.168.1.234:16161."
        else:
            streams = list(dict.fromkeys(line.strip() for line in result.stdout.splitlines() if line.startswith("rtsp://")))
            if result.returncode == 0 and streams:
                return streams
            if result.returncode == 10:
                raise RuntimeError("AiCS could not load the installed ONVIF Device Manager libraries.")
            if result.returncode == 23:
                raise RuntimeError("Windows reports that Ethernet is disconnected. Check camera power and both ends of the LAN cable, then click IP camera.")
            if result.returncode and result.returncode not in LOOKUP_ERRORS:
                raise RuntimeError(f"The IP camera PowerShell helper failed to run (exit code {result.returncode}).")
            failure = LOOKUP_ERRORS.get(result.returncode, LOOKUP_ERRORS[22])
        logger.warning("NWP lookup attempt %d: %s", attempt + 1, failure)
        if attempt == 0:
            time.sleep(1)
    raise RuntimeError(failure + " AiCS tried twice.")


def _onvif_request(url: str, body: str):
    envelope = ('<?xml version="1.0" encoding="utf-8"?>'
                '<s:Envelope xmlns:s="http://www.w3.org/2003/05/soap-envelope" '
                'xmlns:tds="http://www.onvif.org/ver10/device/wsdl" '
                'xmlns:trt="http://www.onvif.org/ver10/media/wsdl" '
                'xmlns:tt="http://www.onvif.org/ver10/schema"><s:Body>'
                + body + '</s:Body></s:Envelope>')
    request = Request(url, data=envelope.encode(), method="POST",
                      headers={"Content-Type": "application/soap+xml; charset=utf-8"})
    try:
        with build_opener(ProxyHandler({})).open(request, timeout=6) as response:
            return ElementTree.fromstring(response.read(1_000_000))
    except HTTPError as error:
        if error.code in (401, 403):
            raise RuntimeError("The NWP camera requires ONVIF authentication.") from None
        raise RuntimeError(f"The NWP camera rejected the ONVIF request (HTTP {error.code}).") from None
    except (URLError, TimeoutError, OSError, ElementTree.ParseError):
        raise RuntimeError("Cannot read ONVIF from the NWP camera at 192.168.1.234:16161. Check camera power and LAN.") from None


def _local_url(value, schemes):
    try:
        parsed = urlsplit(value or "")
        return parsed.scheme in schemes and parsed.hostname == CAMERA_HOST and not parsed.username and not parsed.password
    except ValueError:
        return False


def _resolve_onvif_streams():
    capabilities = _onvif_request(DEVICE_SERVICE, '<tds:GetCapabilities><tds:Category>Media</tds:Category></tds:GetCapabilities>')
    media_url = next((item.text for node in capabilities.iter() if node.tag.rsplit('}', 1)[-1] == 'Media'
                      for item in node.iter() if item.tag.rsplit('}', 1)[-1] == 'XAddr'), None)
    if not _local_url(media_url, {'http', 'https'}):
        raise RuntimeError("The NWP camera did not provide a usable local ONVIF media service.")
    profiles = _onvif_request(media_url, '<trt:GetProfiles/>')
    tokens = [node.get('token') for node in profiles.iter() if node.tag.rsplit('}', 1)[-1] == 'Profiles' and node.get('token')]
    streams = []
    for token in tokens:
        body = ('<trt:GetStreamUri><trt:StreamSetup><tt:Stream>RTP-Unicast</tt:Stream>'
                '<tt:Transport><tt:Protocol>RTSP</tt:Protocol></tt:Transport></trt:StreamSetup>'
                f'<trt:ProfileToken>{escape(token)}</trt:ProfileToken></trt:GetStreamUri>')
        try:
            response = _onvif_request(media_url, body)
        except RuntimeError:
            logger.warning("NWP media profile did not return a stream")
            continue
        for node in response.iter():
            if node.tag.rsplit('}', 1)[-1] == 'Uri' and _local_url(node.text, {'rtsp'}):
                if node.text not in streams:
                    streams.append(node.text)
    if not streams:
        raise RuntimeError("The NWP camera did not provide a usable local RTSP stream.")
    return streams


def ip_camera_streams() -> list[str]:
    if os.name != "nt":
        return _resolve_onvif_streams()
    script = ROOT / ".runtime" / "odm-camera-session.ps1"
    if not script.is_file():
        raise RuntimeError("The IP camera helper .runtime/odm-camera-session.ps1 is missing.")
    powershell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    return _resolve_streams([str(powershell), "-NoProfile", "-NonInteractive", "-File", str(script), "-ResolveOnly"])
