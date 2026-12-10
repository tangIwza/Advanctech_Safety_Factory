import time

import cv2
import numpy as np
import pytest

from backend.monitor import Monitor
from backend.schemas import StartRequest, ZoneInput
from backend.store import Store
from backend.tests.conftest import FakeDetector, NAMES, zone_payload


class RecordingDetector(FakeDetector):
    def __init__(self, settings):
        super().__init__(settings)
        self.monitor = None
        self.seen = []

    def predict(self, frame, confidence, *, excluded_ppe=frozenset()):
        source_id = self.monitor.source['id']
        self.seen.append((source_id, [zone.name for zone in self.monitor.store.zones(source_id)]))
        return [], 0.1


def make_monitor(settings):
    store = Store(settings, NAMES)
    for video_id in ('first', 'second'):
        filename = video_id + '.mp4'
        writer = cv2.VideoWriter(str(store.uploads / filename), cv2.VideoWriter_fourcc(*'mp4v'), 15, (64, 64))
        assert writer.isOpened()
        for _ in range(4):
            writer.write(np.zeros((64, 64, 3), dtype=np.uint8))
        writer.release()
        store.add_video(video_id, filename, filename, 1)
        store.create_zone(ZoneInput(**{**zone_payload(video_id, 'restricted'), 'name': video_id + ' zone'}))
    detector = RecordingDetector(settings)
    monitor = Monitor(settings, detector, store)
    detector.monitor = monitor
    return monitor, detector


def wait_until(condition, timeout=8):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if condition():
            return
        time.sleep(.02)
    pytest.fail('Timed out waiting for playlist playback')


def test_playlist_loops_in_order_with_source_specific_zones(settings):
    monitor, detector = make_monitor(settings)
    try:
        monitor.start(StartRequest(kind='video', video_ids=['first', 'second'], loop=True))
        wait_until(lambda: len([detector.seen[i] for i in range(len(detector.seen))
                               if i == 0 or detector.seen[i][0] != detector.seen[i - 1][0]]) >= 3)
        transitions = [item for i, item in enumerate(detector.seen) if i == 0 or item[0] != detector.seen[i - 1][0]]
        assert transitions[:3] == [('first', ['first zone']), ('second', ['second zone']), ('first', ['first zone'])]
        assert monitor.snapshot()[0]['playlist']['loop'] is True
        monitor.pause(True)
        assert monitor.snapshot()[0]['state'] == 'paused'
        monitor.pause(False)
        assert monitor.snapshot()[0]['state'] == 'running'
    finally:
        monitor.stop()


def test_playlist_without_loop_ends_and_invalid_ids_do_not_stop_current(settings):
    monitor, detector = make_monitor(settings)
    try:
        monitor.start(StartRequest(kind='video', video_ids=['first', 'second'], loop=False))
        with pytest.raises(KeyError):
            monitor.start(StartRequest(kind='video', video_ids=['first', 'missing'], loop=True))
        assert monitor.state in {'running', 'ended'}
        wait_until(lambda: monitor.state in {'ended', 'error'})
        assert monitor.state == 'ended'
        transitions = [item[0] for i, item in enumerate(detector.seen) if i == 0 or item[0] != detector.seen[i - 1][0]]
        assert transitions == ['first', 'second']
        assert monitor.snapshot()[0]['playlist']['index'] == 1
    finally:
        monitor.stop()


def test_playlist_input_rejects_duplicates_and_supports_legacy_single_video():
    with pytest.raises(ValueError):
        StartRequest(kind='video', video_ids=['first', 'first'])
    assert StartRequest(kind='video', video_id='first').video_id == 'first'
