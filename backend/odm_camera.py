import logging
import os
from pathlib import Path
import subprocess
import time

from .config import ROOT

logger = logging.getLogger(__name__)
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


def ip_camera_streams() -> list[str]:
    if os.name != "nt":
        raise RuntimeError("The NWP IP camera preset requires Windows and ONVIF Device Manager.")
    script = ROOT / ".runtime" / "odm-camera-session.ps1"
    if not script.is_file():
        raise RuntimeError("The IP camera helper .runtime/odm-camera-session.ps1 is missing.")
    powershell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    return _resolve_streams([str(powershell), "-NoProfile", "-NonInteractive", "-File", str(script), "-ResolveOnly"])
