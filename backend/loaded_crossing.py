"""Road view shared by the two outdoor forklift recordings."""
from .rules import OPERATOR_MIN_CONFIDENCE, fits_forklift_cab
from .vehicle_detector import VehicleDetector

REFERENCE_WIDTH = 960
REFERENCE_HEIGHT = 540
ROAD_TOP = 176
ROAD_BOTTOM = 464
# Minimum visible extents in the full 960 × 540 reference view.
MIN_LIFT_WIDTH = 37 / REFERENCE_WIDTH
MIN_WALKER_HEIGHT = 30 / REFERENCE_HEIGHT
MIN_DRIVER_HEIGHT = 18 / REFERENCE_HEIGHT


def road_view(frame):
    height = frame.shape[0]
    top = round(height * ROAD_TOP / REFERENCE_HEIGHT)
    bottom = round(height * ROAD_BOTTOM / REFERENCE_HEIGHT)
    return frame[top:bottom], top, bottom


class LoadedCrossingDetector(VehicleDetector):
    min_lift_width = MIN_LIFT_WIDTH
    min_walker_height = MIN_WALKER_HEIGHT
    min_walker_confidence = .60
    cab_bottom_fraction = .65

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Optional presentation visibility limits stored with the trained weights.
        if not self.models:
            return
        model, _ = self.models[0]
        visibility = (getattr(model, 'ckpt', None) or {}).get('road_visibility', {})
        if 'lift_width_px' in visibility:
            self.min_lift_width = visibility['lift_width_px'] / REFERENCE_WIDTH
        if 'walker_height_px' in visibility:
            self.min_walker_height = visibility['walker_height_px'] / REFERENCE_HEIGHT
        self.min_walker_confidence = visibility.get('walker_confidence', .60)
        self.cab_bottom_fraction = visibility.get('cab_bottom_fraction', .65)

    def predict(self, frame, confidence):
        road, top, bottom = road_view(frame)
        # At the camera's native scale, the validation footage has lower-scoring
        # lift hypotheses on loading racks and on the red tow tractor.
        detections, elapsed = super().predict(road, max(min(.60, self.min_walker_confidence), confidence))
        visible = []
        height = frame.shape[0]
        for item in detections:
            x, y, right, foot = item.bbox
            y1 = (top + y * (bottom - top)) / height
            y2 = (top + foot * (bottom - top)) / height
            if item.class_name == 'forklift':
                if item.confidence < .80 or right - x < self.min_lift_width:
                    continue
                item.cab_bottom_fraction = self.cab_bottom_fraction
            else:
                min_height = MIN_DRIVER_HEIGHT if item.operator_candidate else self.min_walker_height
                min_confidence = OPERATOR_MIN_CONFIDENCE if item.operator_candidate else self.min_walker_confidence
                if y2 - y1 < min_height or item.confidence < min_confidence:
                    continue
            item.bbox = (x, y1, right, y2)
            visible.append(item)
        forklifts = [item for item in visible if item.class_name == 'forklift']
        # Ambiguous cab silhouettes are omitted from this demo's on-foot population.
        confirmed = [item for item in visible if not item.operator_candidate or
                     (item.confidence >= OPERATOR_MIN_CONFIDENCE and
                      sum(fits_forklift_cab(item.bbox, lift.bbox, lift.cab_bottom_fraction) for lift in forklifts) == 1)]
        return confirmed, elapsed
