from dataclasses import replace

import numpy as np
import pytest
from fastapi.testclient import TestClient

from backend.main import create_app
from backend.monitor import Monitor
from backend.rules import Detection, evaluate_zones
from backend.schemas import Zone, ZoneInput
from backend.speed_calibration import VehicleMotion, estimate_kmh
from backend.store import Store
from backend.tests.conftest import FakeDetector, NAMES, zone_payload
from backend.vehicle_tracking import VehicleTracker


def pathway(**changes):
    payload = {**zone_payload(kind="restricted"), "kind": "vehicle_pathway",
               "rect": {"x1": .2, "y1": .2, "x2": .8, "y2": .8}, **changes}
    return Zone(**payload, id="path", updated_at="2026-11-26T00:00:00+00:00")


def vehicle(x, track_id=-1, name="truck"):
    return Detection(1000 if name == "truck" else 1001, name, .9, (x, .3, x + .1, .5), track_id)


def evaluate(items, state, zone=None):
    return evaluate_zones(items, [zone or pathway()], {0}, {6, 9}, vehicle_states=state)


@pytest.mark.parametrize("name", ["truck", "forklift"])
def test_exit_requires_observed_inside_to_outside_transition(name):
    state = {}
    assert not evaluate([vehicle(.05, name=name)], state)["violations"]
    assert not evaluate([vehicle(.3, name=name)], state)["violations"]
    exited = evaluate([vehicle(.85, name=name)], state)["violations"]
    assert len(exited) == 1
    assert exited[0]["kind"] == "vehicle_exit" and exited[0]["vehicle_class"] == name
    assert evaluate([vehicle(.85, name=name)], state)["violations"]
    assert not evaluate([vehicle(.3, name=name)], state)["violations"]


def test_pathway_detects_people_and_uses_polygon_shape():
    points = [{"x": .1, "y": .1}, {"x": .9, "y": .1}, {"x": .1, "y": .9}]
    zone = pathway(shape="polygon", points=points)
    people = [Detection(0, "person", .9, (.15, .15, .25, .3), 1),
              Detection(0, "person", .9, (.7, .6, .8, .7), 2)]
    result = evaluate(people, {}, zone)
    assert [v["track_id"] for v in result["violations"]] == [1]
    assert result["violations"][0]["kind"] == "intrusion"


@pytest.mark.parametrize("lane", ["vehicle_pathway", "forklift_pathway"])
def test_confirmed_cab_operator_and_pedestrian_in_same_lane(lane):
    forklift = Detection(1001, "forklift", .92, (.25, .26, .65, .76), -1)
    driver = Detection(0, "person", .91, (.36, .33, .44, .49), 1, operator_candidate=True)
    worker = Detection(0, "person", .9, (.6, .40, .70, .75), 2)
    zone = pathway(kind=lane, speed_calibration={"width_m": 6, "length_m": 6}, max_speed_kmh=5)
    forklift.motion = VehicleMotion((.35, .5), (.45, .5), .5)
    result = evaluate([worker, driver, forklift], {}, zone)
    assert {p["track_id"] for p in result["people"]} == {1, 2}
    assert [(v["kind"], v["track_id"]) for v in result["violations"]] == [
        ("intrusion", 2), ("vehicle_overspeed", -1)]
    assert driver.public()["forklift_operator_of"] == -1
    assert driver.public()["class_name"] == "person"
    assert "forklift_operator_of" not in worker.public()

    # The same track is a pedestrian as soon as it leaves the cab.
    driver.bbox = (.31, .44, .41, .75)
    assert evaluate([driver, forklift], {}, pathway(kind=lane))["violations"][0]["track_id"] == 1
    assert "forklift_operator_of" not in driver.public()


def test_overlap_alone_or_ambiguous_vehicle_does_not_exempt_anyone():
    forklift = Detection(1001, "forklift", .92, (.25, .26, .65, .76), -1)
    person = Detection(0, "person", .94, (.36, .33, .44, .49), 1)
    assert evaluate([person, forklift], {})["violations"][0]["track_id"] == 1
    person.operator_candidate = True
    weak = replace(person, confidence=.35)
    assert evaluate([weak, forklift], {})["violations"][0]["track_id"] == 1
    for vehicles in ([], [forklift, replace(forklift, track_id=-2)]):
        assert evaluate([person, *vehicles], {})["violations"][0]["track_id"] == 1
        assert person.forklift_operator_of is None
    second = replace(person, track_id=2)
    assert {v["track_id"] for v in evaluate([person, second, forklift], {})["violations"]} == {1, 2}


def test_operator_exemption_applies_only_to_pedestrian_rules():
    forklift = Detection(1001, "forklift", .9, (.25, .26, .65, .76), -1)
    driver = Detection(0, "person", .9, (.36, .33, .44, .49), 1, operator_candidate=True)
    zones = [pathway(kind="worker_walkway", rect={"x1": 0, "y1": 0, "x2": .1, "y2": .1}),
             pathway(kind="restricted").model_copy(update={"id": "restricted"}),
             pathway(kind="ppe", required_class_ids=[6]).model_copy(update={"id": "ppe"})]
    result = evaluate_zones([driver, forklift], zones, {0}, {6})
    assert [v["kind"] for v in result["violations"]] == ["intrusion", "missing_ppe"]
    assert all(v["track_id"] == 1 for v in result["violations"])


def test_operator_only_does_not_create_an_event_or_request_lane_alarm(settings):
    store = Store(settings, NAMES)
    config = pathway(kind="forklift_pathway")
    store.create_zone(ZoneInput.model_validate(config.model_dump(exclude={"id", "version", "updated_at"})))
    monitor = Monitor(settings, FakeDetector(settings), store)
    monitor.source = {"id": "test-video", "name": "Fixture", "kind": "video", "loop": False}
    frame = np.zeros((100, 100, 3), dtype=np.uint8)
    forklift = Detection(1001, "forklift", .9, (.25, .26, .65, .76), -1)
    driver = Detection(0, "person", .9, (.36, .33, .44, .49), 1, operator_candidate=True)
    monitor._evaluate(frame, [driver, forklift], emit=True, advance_fire=True)
    assert store.alerts()["total"] == 0
    assert not monitor.clip_signal.outputs.intersection({1, 4})

    pedestrian = Detection(0, "person", .9, (.64, .4, .72, .7), 2)
    monitor._evaluate(frame, [driver, forklift, pedestrian], emit=True, advance_fire=True)
    assert [a["track_id"] for a in store.alerts()["items"]] == [2]
    assert monitor.clip_signal.outputs == {1, 4}


def test_disappearing_or_new_track_does_not_count_as_exit(settings):
    store = Store(settings, NAMES)
    zone = store.create_zone(ZoneInput.model_validate(pathway().model_dump(exclude={"id", "version", "updated_at"})))
    monitor = Monitor(settings, FakeDetector(settings), store)
    monitor.source = {"id": "test-video", "name": "Fixture", "kind": "video", "loop": False}
    frame = np.zeros((100, 100, 3), dtype=np.uint8)
    first = vehicle(.3)
    monitor.vehicle_tracker.update([first], 0, 100, 100)
    monitor._evaluate(frame, [first], emit=True)
    assert monitor.vehicle_states[(zone.id, first.track_id)] == "inside"
    monitor.vehicle_tracker.update([], 10, 100, 100)
    monitor._evaluate(frame, [], emit=True)
    assert not monitor.vehicle_states
    second = vehicle(.85)
    monitor.vehicle_tracker.update([second], 10, 100, 100)
    monitor._evaluate(frame, [second], emit=True)
    assert store.alerts()["total"] == 0


def test_pathway_alert_is_recorded_and_resolved_on_reentry(settings, monkeypatch):
    store = Store(settings, NAMES)
    zone = store.create_zone(ZoneInput.model_validate(pathway().model_dump(exclude={"id", "version", "updated_at"})))
    monitor = Monitor(settings, FakeDetector(settings), store)
    monitor.source = {"id": "test-video", "name": "Fixture", "kind": "video", "loop": False}
    monitor.vehicle_tracker.update([vehicle(.3)], 0, 100, 100)
    frame = np.zeros((100, 100, 3), dtype=np.uint8)
    now = [0.0]
    monkeypatch.setattr("backend.monitor.time.monotonic", lambda: now[0])
    monitor._evaluate(frame, [vehicle(.3)], emit=True)
    now[0] = .1
    monitor._evaluate(frame, [vehicle(.85)], emit=True)
    alert = store.alerts(kind="vehicle_exit")["items"][0]
    assert alert["zone_id"] == zone.id and alert["vehicle_class"] == "truck"
    assert alert["resolved_at"] is None and alert["snapshot_url"]
    now[0] = 2
    monitor._evaluate(frame, [vehicle(.3)], emit=True)
    assert store.alerts(kind="vehicle_exit")["items"][0]["resolved_at"] is not None


def test_api_preserves_legacy_model_schema_and_stores_pathway(settings, tmp_path):
    truck, forklift = tmp_path / "truck.pt", tmp_path / "forklift.pt"
    truck.touch()
    forklift.touch()
    settings = replace(settings, truck_model_path=truck, forklift_model_path=forklift)
    with TestClient(create_app(settings, FakeDetector)) as client:
        info = client.get('/api/classes').json()
        assert len(info['classes']) == 10
        assert [item['name'] for item in info['vehicle_classes']] == ['truck', 'forklift']
        response = client.post('/api/zones', json=pathway().model_dump(exclude={'id', 'version', 'updated_at'}))
        assert response.status_code == 201
        assert response.json()['kind'] == 'vehicle_pathway'
        assert client.get('/api/alerts?kind=vehicle_exit').status_code == 200
    assert Store(settings, NAMES).zones('test-video')[0].kind == 'vehicle_pathway'


@pytest.mark.parametrize(("kind", "matching", "other"), [
    ("truck_pathway", "truck", "forklift"),
    ("forklift_pathway", "forklift", "truck"),
])
def test_separate_pathways_filter_occupancy_and_exits_but_alert_for_people(kind, matching, other):
    zone = pathway(kind=kind)
    state = {}
    entered = [vehicle(.3, -1, matching), vehicle(.4, -2, other),
               Detection(0, "person", .9, (.3, .3, .4, .5), 1)]
    result = evaluate(entered, state, zone)
    assert result["zone_results"][0]["occupancy"] == 1
    assert [item["kind"] for item in result["violations"]] == ["intrusion"]
    assert evaluate([vehicle(.85, -2, other)], state, zone)["violations"] == []
    exits = evaluate([vehicle(.85, -1, matching)], state, zone)["violations"]
    assert [item["vehicle_class"] for item in exits] == [matching]


def test_enabled_pathway_needs_only_its_model(settings, tmp_path):
    truck = tmp_path / "truck.pt"
    truck.touch()
    settings = replace(settings, truck_model_path=truck, forklift_model_path=tmp_path / "missing.pt")
    with TestClient(create_app(settings, FakeDetector)) as client:
        payload = pathway(kind="truck_pathway").model_dump(exclude={"id", "version", "updated_at"})
        truck_zone = client.post("/api/zones", json=payload)
        assert truck_zone.status_code == 201
        forklift_zone = client.post("/api/zones", json={**payload, "kind": "forklift_pathway"})
        assert forklift_zone.status_code == 422
        assert "forklift" in forklift_zone.json()["detail"]
        # A saved rule can switch to a disabled pathway before installing its model.
        edit = client.patch(f"/api/zones/{truck_zone.json()['id']}",
                            json={"kind": "forklift_pathway", "enabled": False})
        assert edit.status_code == 200


def test_speed_uses_original_frame_pixels_and_source_seconds():
    tracker = VehicleTracker()
    first = vehicle(.3)
    tracker.update([first], 0.0, 1920, 1080)
    assert first.speed_px_s is None
    moved = Detection(1000, "truck", .9, (.33, .32, .43, .52))
    tracker.update([moved], .6, 1920, 1080)
    assert moved.track_id == first.track_id
    expected = np.hypot(.03 * 1920, .02 * 1080) / .6
    assert moved.speed_px_s == pytest.approx(expected)
    assert moved.public()["speed_px_s"] == round(expected, 1)


def test_speed_resets_on_track_gap_class_change_and_resize():
    tracker = VehicleTracker()
    truck = vehicle(.3)
    tracker.update([truck], 0.0, 1000, 800)
    forklift = vehicle(.3, name="forklift")
    tracker.update([forklift], .55, 1000, 800)
    assert forklift.track_id != truck.track_id
    assert forklift.speed_px_s is None
    tracker.update([], .65, 1000, 800)
    returned = vehicle(.3, name="forklift")
    tracker.update([returned], .8, 1000, 800)
    assert returned.track_id == forklift.track_id and returned.speed_px_s is None
    stationary = vehicle(.3, name="forklift")
    tracker.update([stationary], 1.4, 1000, 800)
    assert stationary.speed_px_s == 0.0
    resized = vehicle(.3, name="forklift")
    tracker.update([resized], 2.0, 1280, 720)
    assert resized.speed_px_s is None


def test_calibration_corrects_perspective_and_rejects_outside_samples():
    corners = ((.375, .25), (.625, .25), (.75, .75), (.25, .75))
    far_half = VehicleMotion((.5, .25), (.5, .50), 2)
    near_half = VehicleMotion((.5, .50), (.5, .75), 2)
    assert estimate_kmh(far_half, corners, 4, 20) == 24.0
    assert estimate_kmh(near_half, corners, 4, 20) == 12.0
    assert estimate_kmh(VehicleMotion((.5, .1), (.5, .5), 2), corners, 4, 20) is None


def test_overspeed_only_counts_matching_vehicle_and_records_limit(settings):
    store = Store(settings, NAMES)
    config = pathway(kind="truck_pathway", speed_calibration={"width_m": 6, "length_m": 6}, max_speed_kmh=5)
    zone = store.create_zone(ZoneInput.model_validate(config.model_dump(exclude={"id", "version", "updated_at"})))
    monitor = Monitor(settings, FakeDetector(settings), store)
    monitor.source = {"id": "test-video", "name": "Fixture", "kind": "video", "loop": False}
    frame = np.zeros((100, 100, 3), dtype=np.uint8)
    truck = vehicle(.4)
    forklift = vehicle(.4, -2, "forklift")
    truck.motion = forklift.motion = VehicleMotion((.35, .5), (.45, .5), .5)
    monitor._evaluate(frame, [truck, forklift], emit=True)
    monitor._evaluate(frame, [truck, forklift], emit=True)
    assert truck.public()["speed_kmh"] == 7.2
    assert "speed_kmh" not in forklift.public()
    alerts = store.alerts(kind="vehicle_overspeed")["items"]
    assert len(alerts) == 1
    alert = alerts[0]
    assert alert["zone_id"] == zone.id and alert["vehicle_class"] == "truck"
    assert alert["speed_kmh"] == 7.2 and alert["max_speed_kmh"] == 5
    assert alert["snapshot_url"] is not None

    # Exactly on the limit is within the rule.
    result = evaluate([truck], {}, config.model_copy(update={"max_speed_kmh": 7.2}))
    assert not result["violations"]


def test_create_edit_and_clear_speed_configuration(client):
    payload = pathway(kind="truck_pathway", enabled=False).model_dump(exclude={"id", "version", "updated_at"})
    calibration = {"width_m": 3.5, "length_m": 20}
    assert client.post("/api/zones", json={**payload, "max_speed_kmh": 10}).status_code == 422
    response = client.post("/api/zones", json={**payload, "speed_calibration": calibration, "max_speed_kmh": 10})
    assert response.status_code == 201
    zone = response.json()
    assert zone["max_speed_kmh"] == 10 and zone["speed_calibration"] == calibration
    assert client.get("/api/alerts?kind=vehicle_overspeed").status_code == 200
    assert "speed_kmh,max_speed_kmh" in client.get("/api/alerts/export").text
    cleared = client.patch(f"/api/zones/{zone['id']}",
                           json={"speed_calibration": None, "max_speed_kmh": None, "kind": "restricted"})
    assert cleared.status_code == 200 and cleared.json()["max_speed_kmh"] is None


def test_complex_polygon_calibrates_with_bounds_and_preserves_membership(client):
    payload = pathway(kind="truck_pathway", enabled=False).model_dump(exclude={"id", "version", "updated_at"})
    points = [{"x": .1, "y": .1}, {"x": .8, "y": .1}, {"x": .3, "y": .3}, {"x": .1, "y": .8}]
    response = client.post("/api/zones", json={
        **payload, "shape": "polygon", "points": points, "speed_calibration": {"width_m": 3, "length_m": 10},
    })
    assert response.status_code == 201
    zone = Zone.model_validate(response.json()).model_copy(update={"enabled": True})
    assert zone.ground_corners() == ((.1, .1), (.8, .1), (.8, .8), (.1, .8))
    truck = Detection(1000, "truck", .9, (.1, .3, .2, .5), -1)
    truck.motion = VehicleMotion((.55, .55), (.15, .5), .5)
    result = evaluate([truck], {}, zone)
    assert result["zone_results"][0]["occupancy"] == 1
    assert truck.speed_kmh is None  # The first sample was outside the actual polygon.
    truck.motion = VehicleMotion((.15, .4), (.15, .5), .5)
    evaluate([truck], {}, zone)
    assert truck.speed_kmh == 10.3
