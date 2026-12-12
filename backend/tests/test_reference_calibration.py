import pytest

from backend.rules import Detection, evaluate_zones
from backend.schemas import Point, Zone
from backend.speed_calibration import VehicleMotion, estimate_reference_kmh
from backend.vehicle_tracking import VehicleTracker


LINE = {"method": "reference_line", "start": {"x": .1, "y": .2},
        "end": {"x": .2, "y": .2}, "distance_m": 1}


@pytest.mark.parametrize("size", [(1280, 720), (640, 360), (1920, 1080)])
def test_reference_scale_is_resolution_independent(size):
    motion = VehicleMotion((.3, .4), (.4, .4), .5, size)
    assert estimate_reference_kmh(motion, Point(x=.1, y=.2), Point(x=.2, y=.2), 1) == 7.2


def test_reference_scale_accounts_for_frame_aspect_ratio_and_direction():
    # A vertical 72px reference is 1m; a horizontal 128px movement is 1.778m.
    motion = VehicleMotion((.3, .4), (.4, .4), .5, (1280, 720))
    assert estimate_reference_kmh(motion, Point(x=.1, y=.2), Point(x=.1, y=.3), 1) == 12.8
    diagonal = VehicleMotion((.3, .4), (.4, .5), .5, (1280, 720))
    assert estimate_reference_kmh(diagonal, Point(x=.1, y=.1), Point(x=.2, y=.2), 1) == 7.2
    stopped = VehicleMotion((.3, .4), (.3, .4), .5, (1280, 720))
    assert estimate_reference_kmh(stopped, Point(x=.1, y=.2), Point(x=.2, y=.2), 1) == 0
    assert estimate_reference_kmh(VehicleMotion((0, 0), (1, 1), .5), Point(x=0, y=0), Point(x=1, y=0), 1) is None


def test_tracker_keeps_image_size_for_reference_calibration():
    tracker = VehicleTracker()
    first = Detection(1001, "forklift", .9, (.3, .3, .4, .5))
    second = Detection(1001, "forklift", .9, (.31, .3, .41, .5))
    tracker.update([first], 0, 1280, 720)
    tracker.update([second], .6, 1280, 720)
    assert second.motion.frame_size == (1280, 720)
    assert estimate_reference_kmh(second.motion, Point(x=.1, y=.2), Point(x=.2, y=.2), 1) == .6


def test_reference_speed_drives_limit_and_still_respects_polygon_membership():
    zone = Zone(id="lane", updated_at="", source_id="test", name="Forklift", kind="forklift_pathway",
                rect={"x1": 0, "y1": 0, "x2": 1, "y2": 1}, required_class_ids=[],
                speed_calibration=LINE, max_speed_kmh=5)
    forklift = Detection(1001, "forklift", .9, (.35, .2, .45, .4), -1)
    forklift.motion = VehicleMotion((.3, .4), (.4, .4), .5, (1280, 720))
    result = evaluate_zones([forklift], [zone], {0}, {6, 9})
    assert forklift.speed_kmh == 7.2
    assert result["violations"][0]["kind"] == "vehicle_overspeed"
    polygon = zone.model_copy(update={"shape": "polygon", "points": [Point(x=0, y=0), Point(x=1, y=0), Point(x=0, y=1)]})
    forklift.motion = VehicleMotion((.8, .8), (.4, .4), .5, (1280, 720))
    result = evaluate_zones([forklift], [polygon], {0}, {6, 9})
    assert forklift.speed_kmh is None
    assert not result["violations"]


def test_api_switches_legacy_calibration_to_line_and_persists_it(client):
    payload = {"source_id": "video", "name": "Lane", "kind": "forklift_pathway", "enabled": False,
               "rect": {"x1": 0, "y1": 0, "x2": 1, "y2": 1},
               "speed_calibration": {"width_m": 3, "length_m": 10}, "max_speed_kmh": 5}
    created = client.post("/api/zones", json=payload)
    assert created.status_code == 201
    original = created.json()
    changed = client.patch("/api/zones/" + original["id"], json={"speed_calibration": LINE, "expected_version": 1})
    assert changed.status_code == 200
    assert changed.json()["speed_calibration"] == LINE
    saved = client.get("/api/zones", params={"source_id": "video"}).json()["items"][0]
    assert saved["speed_calibration"] == LINE and saved["max_speed_kmh"] == 5


@pytest.mark.parametrize("changes", [
    {"end": LINE["start"]}, {"end": {"x": .1001, "y": .2001}},
    {"distance_m": 0}, {"start": {"x": -1, "y": .2}}, {"width_m": 3},
])
def test_api_rejects_invalid_reference_calibration(client, changes):
    response = client.post("/api/zones", json={
        "source_id": "video", "name": "Lane", "kind": "forklift_pathway", "enabled": False,
        "rect": {"x1": 0, "y1": 0, "x2": 1, "y2": 1}, "speed_calibration": {**LINE, **changes},
    })
    assert response.status_code == 422
