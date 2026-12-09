import asyncio
import logging
import secrets
import time

from fastapi import WebSocket, WebSocketDisconnect
from pymodbus.client import ModbusTcpClient

log = logging.getLogger(__name__)
COILS = {1: 17, 2: 18, 3: 19, 4: 20, 5: 21}


def write(client, channel, value):
    reply = client.write_coil(address=COILS[channel], value=value, device_id=1)
    if reply is None or reply.isError():
        raise IOError(f"DO{channel} write failed")


def all_off(client):
    failed = []
    for output in COILS:
        try:
            write(client, output, False)
        except Exception:
            failed.append(str(output))
    if failed:
        raise IOError("OFF not confirmed for DO " + ", ".join(failed))

def toggle_outputs(active, channel):
    if channel == 3:
        return active ^ {3} if not active.intersection({4, 5}) else active
    pair = {1, 4} if channel in (1, 4) else {2, 5}
    result = active - pair if channel in active else active | pair
    if result.intersection({4, 5}):
        return result - {3}
    return result | {3}


def apply_changes(client, active, target):
    for channel in sorted(active - target):
        write(client, channel, False)
    for channel in sorted(target - active):
        write(client, channel, True)


class ClipSignal:
    """Frame-derived demand. Call under the monitor lock."""
    def __init__(self):
        self.reset()

    def reset(self):
        self.outputs = set()
        self.last_frame = None
        self.clear_since = None

    def frame(self, violations, forklift_zones, now):
        if self.last_frame is not None and now - self.last_frame >= 2:
            self.reset()
        self.last_frame = now
        target = set()
        for item in violations:
            kind = item["kind"]
            if kind == "intrusion" and item["zone_id"] in forklift_zones:
                target.update((1, 4))
            if kind in ("fire_detected", "smoke_detected") or (
                kind == "vehicle_overspeed" and item.get("vehicle_class") == "forklift"
            ):
                target.update((2, 5))
        if target:
            self.outputs = target
            self.clear_since = None
        else:
            if self.clear_since is None:
                self.clear_since = now
            if now - self.clear_since >= 2:
                self.outputs = {3}

    def demand(self):
        if self.last_frame is None or time.monotonic() - self.last_frame >= 2:
            return set()
        return self.outputs.copy()


async def follow_clip(monitor, owner, stopping):
    client = None
    active = set()
    off_pending = False
    retry_at = 0
    try:
        while not stopping.is_set():
            if not owner.locked() and time.monotonic() >= retry_at:
                async with owner:
                    with monitor.lock:
                        target = monitor.clip_signal.demand() if monitor.state == "running" else set()
                    if target != active or off_pending or (client and not target):
                        try:
                            if client is None:
                                client = ModbusTcpClient("10.0.0.1", port=502, timeout=1, retries=0)
                                if not await asyncio.to_thread(client.connect):
                                    raise IOError("ADAM unreachable")
                                await asyncio.to_thread(all_off, client)
                            with monitor.lock:
                                target = monitor.clip_signal.demand() if monitor.state == "running" else set()
                            await asyncio.to_thread(apply_changes, client, active, target)
                            active = target
                            off_pending = False
                        except Exception:
                            off_pending = bool(active or (client and client.connected)) or off_pending
                            log.exception("Automatic ADAM command failed")
                            try:
                                if client and client.connected:
                                    await asyncio.to_thread(all_off, client)
                                    off_pending = False
                            except Exception:
                                log.exception("ADAM OFF not confirmed")
                            active = set()
                            retry_at = time.monotonic() + 2
                        if not active and client:
                            client.close()
                            client = None
            elif owner.locked():
                # Manual control initializes and clears all outputs itself.
                if client:
                    client.close()
                    client = None
                active = set()
            await asyncio.sleep(0.05)
    finally:
        if client:
            try:
                if not owner.locked():
                    await asyncio.to_thread(all_off, client)
            finally:
                client.close()


def register_adam(app, settings):
    owner = asyncio.Lock()

    @app.websocket("/ws/adam")
    async def control(socket: WebSocket):
        origin = socket.headers.get("origin", "").rstrip("/")
        protocols = socket.scope.get("subprotocols", [])
        token = next((p[7:] for p in protocols if p.startswith("bearer.")), "")
        if origin not in settings.allowed_origins or (
            settings.api_token and not secrets.compare_digest(settings.api_token, token)
        ):
            await socket.close(code=1008)
            return
        await socket.accept(subprotocol="adam" if "adam" in protocols else None)
        if owner.locked():
            await socket.close(code=4409, reason="Panel in use")
            return
        async with owner:
            client = ModbusTcpClient("10.0.0.1", port=502, timeout=3, retries=0)
            connected = False
            code, reason = 1000, "Disconnected"
            try:
                connected = await asyncio.to_thread(client.connect)
                if not connected:
                    raise ConnectionError("Device unreachable")
                await asyncio.to_thread(all_off, client)
                await asyncio.to_thread(write, client, 3, True)
                active = {3}
                while True:
                    await socket.send_json({"active": sorted(active)})
                    message = await asyncio.wait_for(socket.receive_text(), 25)
                    while message == "ping":
                        message = await asyncio.wait_for(socket.receive_text(), 25)
                    if message == "disconnect":
                        break
                    if message not in ("0", "1", "2", "3", "4", "5"):
                        raise ValueError("Invalid channel")
                    if message == "0":
                        await asyncio.to_thread(all_off, client)
                        active = set()
                    else:
                        target = toggle_outputs(active, int(message))
                        await asyncio.to_thread(apply_changes, client, active, target)
                        active = target
            except WebSocketDisconnect:
                pass
            except Exception as exc:
                log.warning("ADAM session ended: %s", exc)
                code, reason = 4500, "Device or session error"
            finally:
                try:
                    if connected:
                        await asyncio.to_thread(all_off, client)
                except Exception:
                    log.exception("ADAM outputs OFF not confirmed")
                    code, reason = 4501, "OFF not confirmed"
                finally:
                    client.close()
                try:
                    await socket.close(code=code, reason=reason)
                except (RuntimeError, WebSocketDisconnect, OSError):
                    pass

    return owner
