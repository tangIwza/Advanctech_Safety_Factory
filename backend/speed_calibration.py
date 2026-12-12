"""Estimate travel using a measured ground rectangle or a local reference line."""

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
    frame_size: tuple[int, int] | None = None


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


def estimate_reference_kmh(motion: VehicleMotion, start, end, distance_m):
    """A local uniform scale; use image dimensions to preserve pixel aspect ratio."""
    if motion.frame_size is None or motion.seconds <= 0:
        return None
    width, height = motion.frame_size
    if width <= 0 or height <= 0:
        return None
    reference_pixels = math.hypot((end.x - start.x) * width, (end.y - start.y) * height)
    if reference_pixels <= 0:
        return None
    travelled_pixels = math.hypot((motion.end[0] - motion.start[0]) * width,
                                  (motion.end[1] - motion.start[1]) * height)
    return round(3.6 * travelled_pixels * distance_m / reference_pixels / motion.seconds, 1)
