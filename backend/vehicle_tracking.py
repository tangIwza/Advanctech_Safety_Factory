from collections import deque
import math

from .rules import PersonTracker, box_anchor
from .speed_calibration import VehicleMotion


class VehicleTracker(PersonTracker):
    """Associate vehicle boxes and estimate image speed per track."""

    SPEED_WINDOW_SECONDS = 0.5
    MAX_SAMPLE_GAP_SECONDS = 1.0

    def __init__(self):
        super().__init__(class_aware=True)
        self.samples = {}
        self.frame_size = None

    def update(self, vehicles, timestamp, width, height):
        if (width, height) != self.frame_size:
            self.samples.clear()
            self.frame_size = (width, height)

        super().update(vehicles, timestamp)
        current_samples = {}
        for vehicle in vehicles:
            track_id = vehicle.track_id
            history = self.samples.get(track_id, deque())
            x, y = box_anchor(vehicle.bbox)
            vehicle.speed_px_s = None
            vehicle.motion = None
            if history and not 0 < timestamp - history[-1][0] <= self.MAX_SAMPLE_GAP_SECONDS:
                history.clear()
            history.append((timestamp, x, y))
            cutoff = timestamp - self.SPEED_WINDOW_SECONDS
            while len(history) > 1 and history[1][0] <= cutoff:
                history.popleft()
            start_time, start_x, start_y = history[0]
            if start_time <= cutoff:
                seconds = timestamp - start_time
                vehicle.motion = VehicleMotion((start_x, start_y), (x, y), seconds, (width, height))
                vehicle.speed_px_s = math.hypot((x - start_x) * width, (y - start_y) * height) / seconds
            current_samples[track_id] = history
            # Keep vehicle IDs separate from person IDs in the alert store and overlay.
            vehicle.track_id = -track_id
        self.samples = current_samples
