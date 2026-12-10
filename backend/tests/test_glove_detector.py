from dataclasses import replace

import numpy as np
import torch
import ultralytics

from backend.detector import Detector
from backend.glove_appearance import GloveAppearance, patch_features
from backend.tests.conftest import NAMES


def test_specialist_replaces_only_gloves_and_respects_threshold(settings, tmp_path, monkeypatch):
    base_path = tmp_path / "best.pt"
    glove_path = base_path.with_suffix(".gloves.pt")
    base_path.touch()
    glove_path.touch()

    class Model:
        task = "detect"
        ckpt = {"glove_image_size": 832}

        def __init__(self, path):
            self.for_gloves = path == str(glove_path)
            self.names = {0: "gloves"} if self.for_gloves else NAMES

        def predict(self, image, conf, **kwargs):
            assert kwargs["imgsz"] == (832 if self.for_gloves else 640)
            raw = (
                [[20, 10, 40, 30, 0.8, 0]]
                if self.for_gloves
                else [[5, 5, 95, 95, 0.99, 0], [0, 0, 20, 20, 0.97, 5], [5, 5, 30, 25, 0.9, 6]]
            )
            data = torch.tensor([r for r in raw if r[4] >= conf])
            return [type("Result", (), {"boxes": type("Boxes", (), {"data": data})()})()]

    monkeypatch.setattr(ultralytics, "YOLO", Model)
    config = replace(settings, model_path=base_path, person_model_path=tmp_path / "missing.pt")
    detector = Detector(config)
    frame = np.zeros((100, 100, 3), np.uint8)
    found, _ = detector.predict(frame, 0.25)
    assert [d.class_name for d in found] == ["person", "helmet", "gloves"]
    assert (found[-1].class_id, found[-1].bbox) == (5, (0.2, 0.1, 0.4, 0.3))
    assert detector.info()["glove_model"]["loaded"]
    found, _ = detector.predict(frame, 0.85, include_people=False)
    assert [d.class_name for d in found] == ["helmet"]
    features = patch_features(frame).size
    detector.glove_appearance = GloveAppearance(
        {
            "w1": torch.zeros(1, features),
            "b1": torch.zeros(1),
            "w2": torch.ones(1),
            "bias": -1.0,
            "cutoff": 0.0,
        }
    )
    found, _ = detector.predict(frame, 0.25)
    assert [d.class_name for d in found] == ["person", "helmet"]
