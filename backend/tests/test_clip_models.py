import hashlib

from backend.clip_models import recording_profile


def test_profile_requires_identical_recording_and_survives_a_rename(tmp_path):
    clip = tmp_path / "clip.mp4"
    clip.write_bytes(b"original")
    assert recording_profile(tmp_path, clip) is None
    directory = tmp_path / "clip_models" / "8"
    directory.mkdir(parents=True)
    weight = directory / (hashlib.sha256(b"original").hexdigest() + ".pt")
    weight.touch()
    assert recording_profile(tmp_path, clip) == f"8/{weight.name}"
    renamed = clip.rename(tmp_path / "renamed.mp4")
    assert recording_profile(tmp_path, renamed) == f"8/{weight.name}"
    clip.write_bytes(b"distinct")
    assert recording_profile(tmp_path, clip) is None


def test_role_checkpoint_maps_both_people_to_existing_person_class(tmp_path):
    from types import SimpleNamespace

    import numpy as np

    from backend.vehicle_detector import VehicleDetector

    path = tmp_path / "roles.pt"
    path.touch()
    rows = np.array([[10, 10, 80, 90, .9, 0], [81, 20, 92, 90, .9, 1],
                     [22, 18, 38, 42, .9, 2]])
    model = SimpleNamespace(task="detect", names={0: "forklift", 1: "person", 2: "forklift_operator"},
                            predict=lambda *args, **kwargs: [SimpleNamespace(boxes=SimpleNamespace(
                                data=SimpleNamespace(cpu=lambda: rows)))])
    outputs = {"person": (7, "worker"), "forklift": (1001, "forklift")}
    detector = VehicleDetector([path], "cpu", model_factory=lambda _: model, class_outputs=outputs)
    found, _ = detector.predict(np.zeros((100, 100, 3), dtype=np.uint8), .25)
    assert [(d.class_id, d.class_name, d.operator_candidate) for d in found] == [
        (1001, "forklift", False), (7, "worker", False), (7, "worker", True)]


def test_firetrace_view_deduplicates_inset_and_projects_back_to_camera():
    import cv2
    import numpy as np
    from backend.firetrace_view import analysis_frame, camera_box, inset_rect, inset_step

    frame = np.full((270, 480, 3), 30, dtype=np.uint8)
    x, y, w, h = inset_rect(15)
    cv2.rectangle(frame, (x, y), (x+w-1, y+h-1), (120, 235, 240), 2)
    assert inset_step(frame) == 15
    clean = analysis_frame(frame, 15)
    assert clean[19, 440].sum() == 0 and frame[19, 440].sum() > 0
    assert np.array_equal(clean[100,120], frame[100,120])
    projected = camera_box((.30,.26,.40,.50), 15)
    assert .75 < projected[0] < projected[2] < .84
    assert 0 < projected[1] < projected[3] < .20
    assert camera_box((.01,.04,.03,.1), 15) == (.01,.04,.03,.1)


def test_profiled_fire_retains_short_flashes_and_respects_zone_enable(settings):
    from types import SimpleNamespace
    from unittest.mock import Mock
    import numpy as np
    from backend.monitor import Monitor, fire_video_skips
    from backend.rules import Detection
    from backend.store import Store
    from backend.tests.conftest import FakeDetector, NAMES

    assert fire_video_skips(29.97, 0, 30) == (0, 0.0)
    detector = FakeDetector(settings)
    person_id = min(detector.person_ids)
    detector.predict = Mock(side_effect=lambda *args, **kwargs: ([], 0))
    monitor = Monitor(settings, detector, Store(settings, NAMES))
    outputs = [Detection(person_id, 'person', .8, (.1,.1,.2,.2)),
               Detection(2000, 'fire', .8, (.3,.3,.4,.4)),
               Detection(2001, 'smoke', .4, (.4,.4,.5,.5))]
    monitor._clip_model = Mock(return_value=SimpleNamespace(predict=lambda *args: (outputs, 1)))
    source = {'clip_model_kind':'firetrace', 'clip_model':'test.firetrace.pt'}
    frame = np.zeros((270,480,3), np.uint8)
    for enabled, threshold, classes in [(False,.35,[]),(True,.35,['fire','smoke']),(True,.5,['fire'])]:
        people, _, hazards, _ = monitor._predict_frame(source, frame, .25, threshold, set(), enabled)
        assert [p.class_name for p in people] == ['person']
        assert [item.class_name for item in hazards] == classes


def test_fire_growth_keeps_same_track_and_does_not_merge_separate_flames():
    from backend.rules import Detection, PersonTracker
    from backend.firetrace_view import update_view_tracks

    tracker = PersonTracker(class_aware=True)
    initial = Detection(2000, 'fire', .9, (.45,.4,.46,.42))
    update_view_tracks(tracker, [initial], 0, 0, (2000,))
    spread = Detection(2000, 'fire', .8, (.38,.39,.47,.45))
    separate = Detection(2000, 'fire', .9, (.51,.4,.54,.44))
    update_view_tracks(tracker, [spread, separate], 0, .04, (2000,))
    assert spread.track_id == initial.track_id and separate.track_id != initial.track_id


def test_cnc_recording_requires_both_parts_and_same_video_content(tmp_path):
    clip = tmp_path / 'renamed.mp4'
    clip.write_bytes(b'CNC')
    directory = tmp_path / 'clip_models' / '3'
    directory.mkdir(parents=True)
    weights = directory / (hashlib.sha256(b'CNC').hexdigest()+'.firetrace.pt')
    weights.touch()
    assert recording_profile(tmp_path, clip) is None
    weights.with_suffix('.npz').touch()
    assert recording_profile(tmp_path, clip) == '3/'+weights.name
    unrelated = tmp_path / 'different.mp4'
    unrelated.write_bytes(b'XYZ')
    assert recording_profile(tmp_path, unrelated) is None
