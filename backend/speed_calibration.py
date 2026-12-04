"""Estimate ground travel from a flat pathway and its physical dimensions."""

from dataclasses import dataclass
from functools import lru_cache
import math

import cv2
import numpy as np

from .geometry import point_in_polygon


@dataclass(frozen=True)
class VehicleMotion:
    start: tuple[float, float]
    end: tuple[float, float]
    seconds: float


@lru_cache(maxsize=128)
def image_to_ground(corners, width_m, length_m):
    ground = ((0, 0), (width_m, 0), (width_m, length_m), (0, length_m))
    return cv2.getPerspectiveTransform(np.float32(corners), np.float32(ground))


def estimate_kmh(motion: VehicleMotion, corners, width_m, length_m):
    if not (point_in_polygon(motion.start, corners) and point_in_polygon(motion.end, corners)):
        return None
    mapping = image_to_ground(corners, width_m, length_m)
    points = cv2.perspectiveTransform(np.float64([[motion.start, motion.end]]), mapping)[0]
    metres = math.dist(points[0], points[1])
    return round(3.6 * metres / motion.seconds, 1)
