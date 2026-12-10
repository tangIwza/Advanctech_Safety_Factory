import numpy as np
import pytest

from backend.monitor import Monitor
from backend.rules import Detection
from backend.schemas import ZoneInput
from backend.store import Store
from backend.tests.conftest import FakeDetector, NAMES, zone_payload


@pytest.mark.parametrize('source_kind', ['camera', 'video'])
def test_ppe_zone_triggers_orange_and_alarm_after_confirmation(settings, monkeypatch, source_kind):
    store = Store(settings, NAMES)
    zone = store.create_zone(ZoneInput(**{**zone_payload('source-1'), 'required_class_ids': [6]}))
    monitor = Monitor(settings, FakeDetector(settings), store)
    monitor.source = {'id': 'source-1', 'name': 'Test', 'kind': source_kind, 'loop': False}
    monitor.state = 'running'
    clock = [0.0]
    monkeypatch.setattr('backend.monitor.time.monotonic', lambda: clock[0])
    frame = np.zeros((60, 80, 3), dtype=np.uint8)
    person = Detection(0, 'person', .9, (.1, .1, .4, .9), 1)
    for second in range(9):
        clock[0] = float(second)
        monitor._evaluate(frame, [person], emit=True, advance_fire=True)
        assert (1 in monitor.clip_signal.outputs) == (second == 8)
    assert monitor.clip_signal.outputs == {1, 4}
    assert store.alerts(kind='missing_ppe')['total'] == 1
    assert zone.enabled
