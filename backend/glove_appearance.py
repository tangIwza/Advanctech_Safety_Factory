"""Classify the appearance inside a proposed glove box independently of its wearer."""

import cv2
import numpy as np


_HOG = cv2.HOGDescriptor((32, 32), (16, 16), (8, 8), (8, 8), 9)


def patch_features(image):
    patch = cv2.resize(image, (32, 32), interpolation=cv2.INTER_AREA)
    lab = cv2.cvtColor(patch, cv2.COLOR_BGR2LAB)
    hsv = cv2.cvtColor(patch, cv2.COLOR_BGR2HSV)
    color = (cv2.resize(lab, (4, 4), interpolation=cv2.INTER_AREA).astype(np.float32) - 128) / 48
    hist = cv2.calcHist([hsv], [0, 1], None, [12, 4], [0, 180, 0, 256])
    texture = _HOG.compute(lab[:, :, 0].copy()).flatten()
    return np.concatenate((color.flatten(), np.sqrt(hist.flatten() / hist.sum()), texture))


def glove_crop(image, xyxy):
    h, w = image.shape[:2]
    x1, y1, x2, y2 = xyxy
    left, top = max(0, int(np.floor(x1))), max(0, int(np.floor(y1)))
    right, bottom = min(w, int(np.ceil(x2))), min(h, int(np.ceil(y2)))
    return image[top:bottom, left:right]


class GloveAppearance:
    def __init__(self, state):
        self.w1, self.b1, self.w2 = [np.asarray(state[key], dtype=np.float32) for key in ("w1", "b1", "w2")]
        self.bias = float(state["bias"])
        self.cutoff = float(state["cutoff"])

    def score(self, image, xyxy):
        crop = glove_crop(image, xyxy)
        if crop.size == 0:
            return float("-inf")
        feature = patch_features(crop)
        hidden = np.maximum(self.w1 @ feature + self.b1, 0)
        return float(self.w2 @ hidden) + self.bias
