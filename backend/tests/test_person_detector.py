import numpy as np
import pytest
from dataclasses import replace

from backend.detector import Detector
from backend.person_detector import PersonDetector
from backend.rules import Detection
from backend.tests.conftest import NAMES


def test_person_detector_uses_person_class_and_maps_to_ppe_schema(tmp_path):
    path = tmp_path / "people.pt"
    path.touch()

    class Rows:
        def cpu(self):
            return self

        def tolist(self):
            return [[20, 10, 100, 90, .8, 3], [0, 0, 10, 10, .9, 0],
                    [50, 50, 50, 80, .7, 3]]

    class Model:
        task = "detect"
        names = {0: "truck", 3: "person"}

        def predict(self, frame, **kwargs):
            assert kwargs["classes"] == [3]
            assert kwargs["conf"] == .3 and kwargs["iou"] == .45
            return [type("Result", (), {"boxes": type("Boxes", (), {"data": Rows()})()})()]

    detector = PersonDetector(path, "cpu", 640, 0, "person", model_factory=lambda _: Model())
    found, _ = detector.predict(np.zeros((100, 200, 3), dtype=np.uint8), .3)
    assert len(found) == 1
    assert (found[0].class_id, found[0].class_name, found[0].bbox) == (0, "person", (.1, .1, .5, .9))


def test_person_detector_rejects_checkpoint_without_person(tmp_path):
    class Model:
        task = "detect"
        names = {0: "truck"}

    with pytest.raises(ValueError, match="no person class"):
        PersonDetector(tmp_path / "bad.pt", "cpu", 640, 0, "person", model_factory=lambda _: Model())


def test_separate_people_replace_only_original_person_boxes(settings, tmp_path, monkeypatch):
    import ultralytics
    import backend.detector as detector_module

    ppe_path = tmp_path / "best.pt"
    people_path = tmp_path / "people.pt"
    ppe_path.touch()
    people_path.touch()

    class Rows:
        def cpu(self):
            return self

        def tolist(self):
            return [[0, 0, 80, 90, .6, 0], [20, 20, 40, 50, .7, 9]]

    class PPEModel:
        task = "detect"
        names = NAMES

        def predict(self, frame, **kwargs):
            return [type("Result", (), {"boxes": type("Boxes", (), {"data": Rows()})()})()]

    class PeopleModel:
        def __init__(self, *args):
            pass

        def predict(self, frame, confidence):
            return [Detection(0, "person", .9, (.3, .2, .6, .9))], 1

    monkeypatch.setattr(ultralytics, "YOLO", lambda _: PPEModel())
    monkeypatch.setattr(detector_module, "PersonDetector", PeopleModel)
    configured = replace(settings, model_path=ppe_path, person_model_path=people_path)
    detector = Detector(configured)
    found, _ = detector.predict(np.zeros((100, 100, 3), dtype=np.uint8), .25)
    assert [(d.class_name, d.bbox) for d in found] == [
        ("safety-vest", (.2, .2, .4, .5)), ("person", (.3, .2, .6, .9))]
    assert detector.info()["person_model"] == {"model_name": "people.pt", "loaded": True}
