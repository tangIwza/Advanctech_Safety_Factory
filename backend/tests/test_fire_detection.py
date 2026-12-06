import numpy as np
import pytest
from dataclasses import replace
from fastapi.testclient import TestClient

from backend.main import create_app
from backend.fire_detector import FireSmokeDetector
from backend.monitor import Monitor, fire_video_skips, person_hazard_gap
from backend.rules import Detection, evaluate_zones
from backend.schemas import ZoneInput
from backend.store import Store
from backend.tests.conftest import FakeDetector, NAMES, zone_payload


def test_smoke_threshold_filters_smoke_without_filtering_fire(tmp_path):
    model_path = tmp_path / 'fire.pt'
    model_path.touch()

    class Rows:
        def cpu(self):
            return self

        def tolist(self):
            return [[10, 10, 40, 40, .40, 0], [20, 20, 50, 50, .40, 1],
                    [30, 30, 60, 60, .70, 0]]

    class Model:
        task = 'detect'
        names = {0: 'smoke', 1: 'fire'}

        def predict(self, frame, **kwargs):
            assert kwargs['conf'] == .35
            return [type('Result', (), {'boxes': type('Boxes', (), {'data': Rows()})()})()]

    detector = FireSmokeDetector(model_path, 'cpu', model_factory=lambda path: Model())
    detections, _ = detector.predict(np.zeros((100, 100, 3), dtype=np.uint8), .25, .50)
    assert [(item.class_name, item.confidence) for item in detections] == [('fire', .40), ('smoke', .70)]


def test_fire_video_sampling_does_not_depend_on_processing_time():
    for fps in (3, 25, 29.97, 30):
        carry = 0
        observed = 0
        for _ in range(100):
            skips, carry = fire_video_skips(fps, carry)
            observed += 1 + skips
        assert abs(observed - 100 * max(1, fps / 5)) < 1.1


def test_fire_and_smoke_are_separate_events_even_when_boxes_overlap(settings):
    store = Store(settings, NAMES)
    store.create_zone(ZoneInput(**zone_payload(kind="fire_smoke")))
    monitor = Monitor(settings, FakeDetector(settings), store)
    monitor.source = {"id": "test-video", "name": "Fixture", "kind": "video", "loop": False}
    frame = np.zeros((100, 100, 3), dtype=np.uint8)
    detections = [Detection(2000, "fire", .8, (.1, .1, .5, .5), 1000001),
                  Detection(2001, "smoke", .7, (.1, .1, .5, .5), 1000002)]
    for _ in range(3):
        monitor._evaluate(frame, detections, emit=True, advance_fire=True)
    assert store.alerts(kind="fire_detected")["total"] == 1
    assert store.alerts(kind="smoke_detected")["total"] == 1


def test_fire_zone_uses_box_center_not_person_anchor(settings):
    store = Store(settings, NAMES)
    zone = store.create_zone(ZoneInput(**{**zone_payload(kind="fire_smoke"),
        "rect": {"x1": 0, "y1": 0, "x2": .5, "y2": .5}}))
    items = [Detection(2000, "fire", .8, (.1, .1, .3, .3), 1000001),
             Detection(2001, "smoke", .7, (.6, .6, .9, .9), 1000002)]
    result = evaluate_zones(items, [zone], {0}, {6, 9})
    assert [item["kind"] for item in result["violations"]] == ["fire_detected"]


def test_proximity_gap_uses_image_aspect_ratio_and_person_height():
    person = (.25, .2, .35, .6)
    assert person_hazard_gap(person, (.3, .4, .5, .8), 1280, 720) == 0
    assert person_hazard_gap(person, (.45, .2, .55, .6), 1280, 720) == pytest.approx(128 / 288)
    assert person_hazard_gap(person, (.25, .7, .35, .8), 1280, 720) == pytest.approx(72 / 288)
    assert person_hazard_gap((.2, .2, .3, .2), (.2, .2, .3, .3), 1280, 720) == float('inf')


@pytest.mark.parametrize('hazard_name,hazard_id', [('fire', 2000), ('smoke', 2001)])
def test_nearby_person_alert_requires_confirmed_hazard_and_repeated_pair(settings, hazard_name, hazard_id):
    store = Store(settings, NAMES)
    zone = store.create_zone(ZoneInput(**zone_payload(kind='fire_smoke')))
    monitor = Monitor(settings, FakeDetector(settings), store)
    monitor.source = {'id': 'test-video', 'name': 'Fixture', 'kind': 'video', 'loop': False}
    frame = np.zeros((720, 1280, 3), dtype=np.uint8)
    person = Detection(0, 'person', .8, (.56, .3, .66, .7), 1)
    hazard = Detection(hazard_id, hazard_name, .4, (.4, .2, .55, .6), 1000001)
    for _ in range(3):
        monitor._evaluate(frame, [person, hazard], emit=True, advance_fire=True)
    assert store.alerts(kind='person_near_' + hazard_name)['total'] == 0
    monitor._evaluate(frame, [person, hazard], emit=True)  # a refresh must not advance confirmation
    assert store.alerts(kind='person_near_' + hazard_name)['total'] == 0
    monitor._evaluate(frame, [person, hazard], emit=True, advance_fire=True)
    monitor._evaluate(frame, [person, hazard], emit=True, advance_fire=True)
    events = store.alerts(kind='person_near_' + hazard_name)
    assert events['total'] == 1
    event = events['items'][0]
    assert event['track_id'] == 1 and event['hazard_bbox'] == list(hazard.bbox)
    assert event['hazard_track_id'] == 1000001 and event['snapshot_url']
    assert any(v['kind'] == 'person_near_' + hazard_name for v in monitor.evaluation['violations'])
    store.update_zone(ZoneInput(**{**zone_payload(kind='fire_smoke'), 'enabled': False}), zone.id, zone.version)
    monitor._evaluate(frame, [person, hazard], emit=True)
    assert store.alerts(kind='person_near_' + hazard_name)['items'][0]['resolved_at'] is not None


def test_nearby_person_alert_excludes_distant_or_low_confidence_people(settings):
    store = Store(settings, NAMES)
    store.create_zone(ZoneInput(**zone_payload(kind='fire_smoke')))
    monitor = Monitor(settings, FakeDetector(settings), store)
    monitor.source = {'id': 'test-video', 'name': 'Fixture', 'kind': 'video', 'loop': False}
    frame = np.zeros((720, 1280, 3), dtype=np.uint8)
    smoke = Detection(2001, 'smoke', .8, (.1, .1, .2, .3), 1000001)
    distant = Detection(0, 'person', .9, (.8, .6, .9, .9), 1)
    uncertain = Detection(0, 'person', .3, (.15, .1, .25, .4), 2)
    for _ in range(5):
        monitor._evaluate(frame, [smoke, distant, uncertain], emit=True, advance_fire=True)
    assert store.alerts(kind='smoke_detected')['total'] == 1
    assert store.alerts(kind='person_near_smoke')['total'] == 0


def test_interrupted_proximity_must_be_confirmed_again(settings):
    store = Store(settings, NAMES)
    store.create_zone(ZoneInput(**zone_payload(kind='fire_smoke')))
    monitor = Monitor(settings, FakeDetector(settings), store)
    monitor.source = {'id': 'test-video', 'name': 'Fixture', 'kind': 'video', 'loop': False}
    frame = np.zeros((720, 1280, 3), dtype=np.uint8)
    person = Detection(0, 'person', .8, (.2, .2, .4, .8), 1)
    smoke = Detection(2001, 'smoke', .8, (.35, .2, .5, .6), 1000001)
    for items in ([person, smoke], [person, smoke], [person, smoke], [smoke], [person, smoke]):
        monitor._evaluate(frame, items, emit=True, advance_fire=True)
    assert store.alerts(kind='person_near_smoke')['total'] == 0
    monitor._evaluate(frame, [person, smoke], emit=True, advance_fire=True)
    assert store.alerts(kind='person_near_smoke')['total'] == 1


def test_fire_requires_three_processed_frames_deduplicates_and_resets(settings):
    store = Store(settings, NAMES)
    zone = store.create_zone(ZoneInput(**zone_payload(kind="fire_smoke")))
    monitor = Monitor(settings, FakeDetector(settings), store)
    monitor.source = {"id": "test-video", "name": "Fixture", "kind": "video", "loop": False}
    frame = np.zeros((100, 100, 3), dtype=np.uint8)
    item = Detection(2000, "fire", .4, (.1, .1, .3, .3), 1000001)
    monitor._evaluate(frame, [item], emit=True, advance_fire=True)
    monitor._evaluate(frame, [item], emit=True)  # refresh is not a new frame
    monitor._evaluate(frame, [item], emit=True, advance_fire=True)
    assert store.alerts()["total"] == 0
    monitor._evaluate(frame, [item], emit=True, advance_fire=True)
    monitor._evaluate(frame, [item], emit=True, advance_fire=True)
    alert = store.alerts(kind="fire_detected")["items"][0]
    assert store.alerts()["total"] == 1 and alert["snapshot_url"] and alert["confidence"] == .4
    store.update_zone(ZoneInput(**{**zone_payload(kind="fire_smoke"), "enabled": False}), zone.id, zone.version)
    monitor._evaluate(frame, [item], emit=True)
    assert store.alerts()["items"][0]["resolved_at"] is not None
    assert not monitor.fire_confirmations
    monitor._clear_gates()
    assert not monitor.fire_confirmations


def test_interrupted_fire_observations_do_not_confirm(settings):
    store = Store(settings, NAMES)
    store.create_zone(ZoneInput(**zone_payload(kind="fire_smoke")))
    monitor = Monitor(settings, FakeDetector(settings), store)
    monitor.source = {"id": "test-video", "name": "Fixture", "kind": "video", "loop": False}
    frame = np.zeros((100, 100, 3), dtype=np.uint8)
    fire = Detection(2000, "fire", .4, (.1, .1, .3, .3), 1000001)
    for items in ([fire], [fire], [], [fire], [fire]):
        monitor._evaluate(frame, items, emit=True, advance_fire=True)
    assert store.alerts()["total"] == 0
    monitor._evaluate(frame, [fire], emit=True, advance_fire=True)
    assert store.alerts(kind="fire_detected")["total"] == 1


def test_high_confidence_fire_requires_two_consecutive_frames(settings):
    store = Store(settings, NAMES)
    store.create_zone(ZoneInput(**zone_payload(kind="fire_smoke")))
    monitor = Monitor(settings, FakeDetector(settings), store)
    monitor.source = {"id": "test-video", "name": "Fixture", "kind": "video", "loop": False}
    frame = np.zeros((100, 100, 3), dtype=np.uint8)
    high = Detection(2000, "fire", .7, (.1, .1, .3, .3), 1000001)
    low = Detection(2000, "fire", .4, (.1, .1, .3, .3), 1000001)
    for items in ([high], [], [high], [low]):
        monitor._evaluate(frame, items, emit=True, advance_fire=True)
    assert store.alerts(kind="fire_detected")["total"] == 0
    monitor._evaluate(frame, [], emit=True, advance_fire=True)
    monitor._evaluate(frame, [high], emit=True, advance_fire=True)
    assert store.alerts(kind="fire_detected")["total"] == 0
    monitor._evaluate(frame, [high], emit=True, advance_fire=True)
    assert store.alerts(kind="fire_detected")["total"] == 1


def test_fire_api_requires_weights_and_preserves_ppe_schema(settings, tmp_path):
    model = tmp_path / "fire.pt"
    settings = replace(settings, fire_model_path=model)
    with TestClient(create_app(settings, FakeDetector)) as client:
        assert client.post('/api/zones', json=zone_payload(kind='fire_smoke')).status_code == 422
        model.touch()
        assert client.post('/api/zones', json=zone_payload(kind='fire_smoke')).status_code == 201
        assert len(client.get('/api/classes').json()['classes']) == 10
        assert client.get('/api/alerts?kind=smoke_detected').status_code == 200
        assert client.get('/api/alerts?kind=person_near_fire').status_code == 200
        assert client.get('/api/alerts?kind=person_near_smoke').status_code == 200
        assert client.get('/api/settings').json()['smoke_confidence'] == .35
        assert client.put('/api/settings', json={'smoke_confidence': .45}).json()['smoke_confidence'] == .45
        assert client.put('/api/settings', json={'smoke_confidence': .2}).status_code == 422
