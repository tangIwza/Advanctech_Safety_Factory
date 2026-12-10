import hashlib
import numpy as np
import pytest
from backend.clip_models import recording_profile
from backend.loaded_crossing import LoadedCrossingDetector, road_view
from backend.rules import Detection
from backend.vehicle_detector import VehicleDetector


def test_road_model_maps_boxes_to_source_and_drops_ambiguous_cab(monkeypatch):
    lift = Detection(1001, 'forklift', .94, (.10,.20,.35,.90))
    driver = Detection(0, 'person', .80, (.17,.32,.23,.49), operator_candidate=True)
    walker = Detection(0, 'person', .90, (.18,.32,.24,.55))
    uncertain = Detection(0, 'person', .75, (.68,.20,.72,.65), operator_candidate=True)
    rack = Detection(1001, 'forklift', .45, (.6,.1,.8,.88))
    image = np.zeros((720,1280,3),np.uint8)
    def predict(_self, crop, confidence):
        assert crop.shape == (384,1280,3) and confidence == .6
        return [lift,driver,walker,uncertain,rack], 5
    monkeypatch.setattr(VehicleDetector, 'predict', predict)
    detector = object.__new__(LoadedCrossingDetector)
    shown, elapsed = detector.predict(image,.25)
    assert shown == [lift,driver,walker] and elapsed == 5
    _, top, bottom = road_view(image)
    np.testing.assert_allclose(walker.bbox, (.18,(top+.32*(bottom-top))/720,.24,(top+.55*(bottom-top))/720))


def test_crossing_model_requires_matching_file_contents(tmp_path):
    clip = tmp_path/'renamed.mp4'
    clip.write_bytes(b'road')
    dest = tmp_path/'clip_models'/'4'
    dest.mkdir(parents=True)
    weights = dest/(hashlib.sha256(b'road').hexdigest()+'.crossing.pt')
    weights.touch()
    assert recording_profile(tmp_path,clip) == '4/'+weights.name
    other = tmp_path/'other.mp4'
    other.write_bytes(b'lane')
    assert recording_profile(tmp_path,other) is None


@pytest.mark.parametrize('shape', [(540, 960), (720, 1280)])
def test_visibility_cutoffs_use_full_frame_proportions(monkeypatch, shape):
    def predict(_self, crop, confidence):
        # Vertical coordinates here are relative to the 288-pixel road crop.
        return [
            Detection(1001, 'forklift', .99, (.1, .1, .25, .7)),
            Detection(1001, 'forklift', .99, (.5, .1, .535, .7)),
            Detection(0, 'person', .99, (.15, .2, .18, .2 + 20/288), operator_candidate=True),
            Detection(0, 'person', .99, (.15, .2, .18, .2 + 15/288), operator_candidate=True),
            Detection(0, 'person', .99, (.51, .2, .53, .2 + 20/288), operator_candidate=True),
            Detection(0, 'person', .99, (.7, .3, .72, .3 + 32/288)),
            Detection(0, 'person', .99, (.8, .3, .82, .3 + 28/288)),
        ], 5

    monkeypatch.setattr(VehicleDetector, 'predict', predict)
    detector = object.__new__(LoadedCrossingDetector)
    shown, _ = detector.predict(np.zeros((*shape,3),np.uint8), .25)
    assert [(d.class_name, d.operator_candidate) for d in shown] == [
        ('forklift', False), ('person', True), ('person', False),
    ]


def test_recording_visibility_is_loaded_from_its_own_weights(tmp_path):
    from types import SimpleNamespace
    path = tmp_path/'source.crossing.pt'
    path.touch()

    def model_with(settings):
        return lambda _: SimpleNamespace(task='detect', names={0:'forklift', 1:'person'}, ckpt=settings)

    outputs = {'forklift':(1001,'forklift'), 'person':(0,'person')}
    crossing = LoadedCrossingDetector([path], 'cpu', class_outputs=outputs, model_factory=model_with(
        {'road_visibility': {'lift_width_px':58, 'walker_height_px':26, 'walker_confidence':.38}}))
    existing = LoadedCrossingDetector([path], 'cpu', class_outputs=outputs, model_factory=model_with({}))
    assert (crossing.min_lift_width, crossing.min_walker_height) == (58/960, 26/540)
    assert (crossing.min_walker_confidence, existing.min_walker_confidence) == (.38, .60)
    assert (existing.min_lift_width, existing.min_walker_height) == (37/960, 30/540)


def test_side_view_seat_accepts_the_seated_operator_and_keeps_the_pedestrian():
    from backend.rules import associate_forklift_operators
    lift = Detection(1001, 'forklift', .95, (.2, .2, .6, .6), track_id=-1, cab_bottom_fraction=.76)
    seated = Detection(0, 'person', .87, (.34, .33, .43, .49), track_id=1, operator_candidate=True)
    walking = Detection(0, 'person', .90, (.34, .33, .43, .49), track_id=2)
    associate_forklift_operators([seated, walking], [lift])
    assert seated.forklift_operator_of == -1
    assert walking.forklift_operator_of is None
