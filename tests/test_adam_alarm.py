from types import SimpleNamespace
import asyncio
import threading

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend import adam


class Reply:
    def __init__(self, bits=None, error=False):
        self.bits = bits or []
        self.error = error

    def isError(self):
        return self.error


class Device:
    def __init__(self, *args, **kwargs):
        self.outputs = {17: True, 18: True, 19: False, 20: True, 21: True}
        self.fail_read = False

    def connect(self):
        return True

    def close(self):
        pass

    def write_coil(self, address, value, device_id):
        self.outputs[address] = value
        return Reply()

    def read_coils(self, address, count, device_id):
        return Reply([self.outputs[address + i] for i in range(count)], self.fail_read)


def setup_client(monkeypatch, device):
    monkeypatch.setattr(adam, 'ModbusTcpClient', lambda *args, **kwargs: device)
    app = FastAPI()
    adam.register_adam(app, SimpleNamespace(allowed_origins=[], api_token=''))
    return TestClient(app), app


def test_mute_silences_only_alarm_and_filters_automatic_demand(monkeypatch):
    device = Device()
    client, app = setup_client(monkeypatch, device)
    assert client.put('/api/adam/alarm', json={'muted': True}).json() == {'muted': True}
    assert device.outputs == {17: False, 18: False, 19: False, 20: True, 21: True}
    assert app.state.adam_alarm.filter({1, 2, 4, 5}) == {4, 5}
    assert client.put('/api/adam/alarm', json={'muted': False}).json() == {'muted': False}
    assert app.state.adam_alarm.filter({1, 2, 4, 5}) == {1, 2, 4, 5}


def test_mute_does_not_claim_success_without_readback(monkeypatch):
    device = Device()
    device.fail_read = True
    client, app = setup_client(monkeypatch, device)
    assert client.put('/api/adam/alarm', json={'muted': True}).status_code == 503
    assert app.state.adam_alarm.muted is False


def ppe_violation(track=1, zone='ppe-zone'):
    return {'kind': 'missing_ppe', 'zone_id': zone, 'track_id': track}


def test_ppe_alarm_needs_eight_continuous_seconds_and_preserves_mute():
    signal = adam.ClipSignal()
    versions = {'ppe-zone': 1}
    for moment in range(8):
        signal.frame([ppe_violation()], set(), moment, versions)
        assert 1 not in signal.outputs and 4 not in signal.outputs
    signal.frame([ppe_violation()], set(), 8, versions)
    assert signal.outputs == {1, 4}
    alarm = adam.HardwareAlarm()
    alarm.muted = True
    assert alarm.filter(signal.outputs) == {4}
    alarm.muted = False
    assert alarm.filter(signal.outputs) == {1, 4}


def test_ppe_confirmation_resets_for_compliance_new_person_or_changed_zone():
    signal = adam.ClipSignal()
    for moment in range(7):
        signal.frame([ppe_violation()], set(), moment, {'ppe-zone': 1})
    signal.frame([], set(), 7, {'ppe-zone': 1})
    for moment in range(8, 15):
        signal.frame([ppe_violation(track=2)], set(), moment, {'ppe-zone': 1})
        assert 1 not in signal.outputs
    signal.frame([ppe_violation(track=2)], set(), 15, {'ppe-zone': 2})
    assert 1 not in signal.outputs
    for moment in range(16, 24):
        signal.frame([ppe_violation(track=2)], set(), moment, {'ppe-zone': 2})
    assert signal.outputs == {1, 4}
    signal.reset()
    assert signal.outputs == set() and not signal.ppe_first_seen


def test_other_alerts_keep_existing_priority_and_delay():
    signal = adam.ClipSignal()
    signal.frame([{'kind': 'fire_detected', 'zone_id': 'fire'}], set(), 0)
    assert signal.outputs == {2, 5}
    signal.frame([{'kind': 'intrusion', 'zone_id': 'forklift'}], {'forklift'}, 1)
    assert signal.outputs == {1, 4}


def test_automatic_outputs_send_ppe_alarm_and_orange_to_device(monkeypatch):
    writes = []

    class RecordingDevice(Device):
        connected = True

        def write_coil(self, address, value, device_id):
            writes.append((address, value))
            return super().write_coil(address, value, device_id)

    device = RecordingDevice()
    monkeypatch.setattr(adam, 'ModbusTcpClient', lambda *args, **kwargs: device)
    monitor = SimpleNamespace(lock=threading.RLock(), state='running',
                              clip_signal=SimpleNamespace(demand=lambda: {1, 4}))

    async def exercise():
        stopping = asyncio.Event()
        task = asyncio.create_task(adam.follow_clip(monitor, asyncio.Lock(), stopping, adam.HardwareAlarm()))
        for _ in range(50):
            if (adam.COILS[1], True) in writes and (adam.COILS[4], True) in writes:
                break
            await asyncio.sleep(.01)
        stopping.set()
        await task

    asyncio.run(exercise())
    assert (adam.COILS[1], True) in writes
    assert (adam.COILS[4], True) in writes
