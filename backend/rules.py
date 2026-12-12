"""Pure, deterministic zone rules. All coordinates are normalized xyxy."""

from dataclasses import dataclass
import math

from .schemas import PATHWAY_CLASSES, ReferenceLineCalibration, Zone
from .geometry import point_in_polygon, polygon_area
from .speed_calibration import VehicleMotion, estimate_kmh, estimate_reference_kmh

PERSON_NAMES = {"person", "people", "human", "pedestrian", "worker"}
OPERATOR_MIN_CONFIDENCE = 0.60
BODY_PARTS = {"ear", "face", "foot", "feet", "hands", "hand", "head"}
PPE_NAMES = {
    "ear-mufs", "earmuffs", "ear-muffs", "face-mask", "mask", "glasses",
    "safety-glasses", "goggles", "gloves", "helmet", "hardhat", "hard-hat",
    "shoes", "safety-shoes", "safety-suit", "safety-vest", "vest",
    "face-guard", "medical-suit", "ear-protection", "hearing-protection",
}


def classify_name(name):
    name = name.lower().strip().replace("_", "-").replace(" ", "-")
    return "person" if name in PERSON_NAMES else "body_part" if name in BODY_PARTS else "ppe" if name in PPE_NAMES else "other"


@dataclass
class Detection:
    class_id: int
    class_name: str
    confidence: float
    bbox: tuple[float, float, float, float]
    track_id: int | None = None
    speed_px_s: float | None = None
    motion: VehicleMotion | None = None
    speed_kmh: float | None = None
    operator_candidate: bool = False
    forklift_operator_of: int | None = None
    vest_status: str | None = None
    cab_bottom_fraction: float = .65

    def public(self):
        value = {"class_id": self.class_id, "class_name": self.class_name,
                 "confidence": round(self.confidence, 4), "bbox": list(self.bbox), "track_id": self.track_id}
        if self.vest_status is not None:
            value["vest_status"] = self.vest_status
        if self.forklift_operator_of is not None:
            value["forklift_operator_of"] = self.forklift_operator_of
        if self.speed_px_s is not None:
            value["speed_px_s"] = round(self.speed_px_s, 1)
        if self.speed_kmh is not None:
            value["speed_kmh"] = self.speed_kmh
        return value


def area(box):
    return max(0, box[2] - box[0]) * max(0, box[3] - box[1])


def intersection(a, b):
    return max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))


def iou(a, b):
    overlap = intersection(a, b)
    return overlap / max(1e-9, area(a) + area(b) - overlap)


class PersonTracker:
    """Short-lived one-to-one IoU tracks for alert deduplication, not identity."""

    def __init__(self, *, class_aware=False):
        self.tracks = {}
        self.next_id = 1
        self.class_aware = class_aware

    def update(self, people, now, expanding_classes=()):
        self.tracks = {key: value for key, value in self.tracks.items() if now - value[1] <= 2.0}
        candidates = []
        for index, person in enumerate(people):
            for track_id, (box, _, class_id) in self.tracks.items():
                if self.class_aware and person.class_id != class_id:
                    continue
                overlap = iou(person.bbox, box)
                if overlap < 0.2 and person.class_id in expanding_classes:
                    smaller = min(area(person.bbox), area(box))
                    if smaller and intersection(person.bbox, box) / smaller >= .65:
                        # A flame can spread across its old box between frames.
                        # Prefer ordinary IoU matches during assignment.
                        overlap = .2
                if overlap >= 0.2:
                    candidates.append((overlap, index, track_id))
        assigned_people, assigned_tracks = set(), set()
        for _, index, track_id in sorted(candidates, reverse=True):
            if index not in assigned_people and track_id not in assigned_tracks:
                people[index].track_id = track_id
                assigned_people.add(index)
                assigned_tracks.add(track_id)
        for index, person in enumerate(people):
            if index not in assigned_people:
                person.track_id = self.next_id
                self.next_id += 1
            self.tracks[person.track_id] = (person.bbox, now, person.class_id)


def associate_ppe(people, equipment, threshold=0.5):
    """Each PPE box has at most one owner; overlapping workers cannot share it."""
    assigned = {person.track_id: set() for person in people}
    for item in equipment:
        item_area = area(item.bbox)
        if item_area <= 0:
            continue
        candidates = []
        center_x = (item.bbox[0] + item.bbox[2]) / 2
        for person in people:
            ratio = intersection(item.bbox, person.bbox) / item_area
            if ratio >= threshold:
                px = (person.bbox[0] + person.bbox[2]) / 2
                horizontal_distance = abs(center_x - px) / max(1e-6, person.bbox[2] - person.bbox[0])
                candidates.append((ratio, -horizontal_distance, -area(person.bbox), person.track_id))
        if candidates:
            owner = max(candidates)[-1]
            assigned[owner].add(item.class_id)
    return assigned


def fits_forklift_cab(person_box, vehicle_box, cab_bottom_fraction=.65):
    person_area = area(person_box)
    if person_area <= 0 or area(vehicle_box) <= 0:
        return False
    px, feet = box_anchor(person_box)
    x1, y1, x2, y2 = vehicle_box
    return (intersection(person_box, vehicle_box) >= .9 * person_area
            and .1 <= (px - x1) / (x2 - x1) <= .9
            and 0 < (feet - y1) / (y2 - y1) <= cab_bottom_fraction)


def associate_forklift_operators(people, forklifts):
    """Confirm the detector's operator prediction against one visible cab."""
    candidates = {}
    vehicle_matches = {}
    for person in people:
        person.forklift_operator_of = None
        if not person.operator_candidate or person.confidence < OPERATOR_MIN_CONFIDENCE or person.track_id is None:
            continue
        for vehicle in forklifts:
            if vehicle.track_id is not None and fits_forklift_cab(person.bbox, vehicle.bbox, vehicle.cab_bottom_fraction):
                candidates.setdefault(person.track_id, []).append(vehicle.track_id)
                vehicle_matches[vehicle.track_id] = vehicle_matches.get(vehicle.track_id, 0) + 1
    for person in people:
        matches = candidates.get(person.track_id, [])
        if len(matches) == 1 and vehicle_matches[matches[0]] == 1:
            person.forklift_operator_of = matches[0]


def box_anchor(box, anchor="feet"):
    x1, y1, x2, y2 = box
    return (x1 + x2) / 2, y2 if anchor == "feet" else (y1 + y2) / 2


def inside(person, zone):
    return point_inside(box_anchor(person.bbox, zone.anchor), zone)


def point_inside(point, zone):
    rect = zone.rect
    if not (rect.x1 <= point[0] <= rect.x2 and rect.y1 <= point[1] <= rect.y2):
        return False
    return zone.shape == "rectangle" or point_in_polygon(point, [(vertex.x, vertex.y) for vertex in zone.points])


def distance_to_walkway(point, zone):
    """Distance in normalized image coordinates to the closest walkway edge."""
    corners = [(p.x, p.y) for p in zone.points] if zone.points else zone.ground_corners()
    distance = math.inf
    for a, b in zip(corners, corners[1:] + corners[:1]):
        dx, dy = b[0] - a[0], b[1] - a[1]
        t = ((point[0] - a[0]) * dx + (point[1] - a[1]) * dy) / (dx * dx + dy * dy)
        t = max(0.0, min(1.0, t))
        distance = min(distance, math.hypot(point[0] - a[0] - t * dx, point[1] - a[1] - t * dy))
    return distance


def evaluate_walkways(people, walkways):
    results = {zone.id: {"zone_id": zone.id, "occupancy": 0, "violation_count": 0,
                         "violating_track_ids": []} for zone in walkways}
    enabled = [zone for zone in walkways if zone.enabled]
    violations = []
    if not enabled:
        return results, violations
    for person in people:
        feet = box_anchor(person.bbox)
        occupied = [zone for zone in enabled if point_inside(feet, zone)]
        if occupied:
            for zone in occupied:
                results[zone.id]["occupancy"] += 1
        elif person.track_id is not None:
            # Outside the union of allowed paths. Report once, against the closest path.
            zone = enabled[0] if len(enabled) == 1 else min(enabled, key=lambda z: distance_to_walkway(feet, z))
            results[zone.id]["violating_track_ids"].append(person.track_id)
            results[zone.id]["violation_count"] += 1
            violations.append({"zone_id": zone.id, "zone_name": zone.name, "source_id": zone.source_id,
                               "track_id": person.track_id, "kind": "outside_walkway",
                               "person_bbox": list(person.bbox), "missing_class_ids": []})
    return results, violations


def evaluate_zones(detections, zones: list[Zone], person_ids, ppe_ids, threshold=0.5, vehicle_states=None, *, vest_class_id=None):
    people = [item for item in detections if item.class_id in person_ids]
    equipment = [item for item in detections if item.class_id in ppe_ids]
    assigned = associate_ppe(people, equipment, threshold)
    if vest_class_id is not None:
        for person in people:
            present = assigned[person.track_id]
            if person.vest_status == "wearing":
                present.add(vest_class_id)
            elif person.vest_status == "not_wearing" and vest_class_id in present:
                # Conflicting visual evidence should not generate a missing-vest alert.
                person.vest_status = "unobservable"
            if person.vest_status == "unobservable":
                present.discard(vest_class_id)
    associate_forklift_operators(people, [item for item in detections if item.class_name == "forklift"])
    pedestrians = [person for person in people if person.forklift_operator_of is None]
    walkway_results, violations = evaluate_walkways(pedestrians, [zone for zone in zones if zone.kind == "worker_walkway"])
    zone_results = []
    displayed_speed_areas = {}
    for item in detections:
        item.speed_kmh = None
    for zone in zones:
        if zone.kind == "worker_walkway":
            zone_results.append(walkway_results[zone.id])
            continue
        if zone.kind == "fire_smoke":
            hazards = [item for item in detections if item.class_id in {2000, 2001}
                       and item.track_id is not None and zone.enabled
                       and point_inside(box_anchor(item.bbox, "centroid"), zone)]
            for item in hazards:
                violations.append({"zone_id": zone.id, "zone_name": zone.name, "source_id": zone.source_id,
                                   "track_id": item.track_id, "kind": item.class_name + "_detected",
                                   "missing_class_ids": [], "person_bbox": list(item.bbox),
                                   "confidence": round(item.confidence, 4)})
            zone_results.append({"zone_id": zone.id, "occupancy": len(hazards),
                                 "violation_count": len(hazards),
                                 "violating_track_ids": [item.track_id for item in hazards]})
            continue
        if zone.kind in PATHWAY_CLASSES:
            classes = PATHWAY_CLASSES[zone.kind]
            vehicles = [item for item in detections if item.class_name in classes and item.track_id is not None]
            lane_users = pedestrians if "forklift" in classes else people
            people_inside = [person for person in lane_users if zone.enabled and inside(person, zone)]
            vehicle_inside = [vehicle for vehicle in vehicles if zone.enabled and inside(vehicle, zone)]
            offenders = []
            for person in people_inside:
                offenders.append(person.track_id)
                violations.append({"zone_id": zone.id, "zone_name": zone.name, "source_id": zone.source_id,
                                   "track_id": person.track_id, "kind": "intrusion", "missing_class_ids": [],
                                   "person_bbox": list(person.bbox)})
            calibration = zone.speed_calibration
            if calibration is not None and vehicle_inside:
                corners = zone.ground_corners()
                area_in_frame = polygon_area(corners)
                for vehicle in vehicle_inside:
                    if vehicle.motion is None:
                        continue
                    if not (point_inside(vehicle.motion.start, zone) and point_inside(vehicle.motion.end, zone)):
                        continue
                    if isinstance(calibration, ReferenceLineCalibration):
                        speed = estimate_reference_kmh(vehicle.motion, calibration.start, calibration.end,
                                                       calibration.distance_m)
                    else:
                        speed = estimate_kmh(vehicle.motion, corners, calibration.width_m, calibration.length_m)
                    if speed is None:
                        continue
                    # Prefer the more local calibration for the label in overlapping zones.
                    if area_in_frame < displayed_speed_areas.get(vehicle.track_id, math.inf):
                        displayed_speed_areas[vehicle.track_id] = area_in_frame
                        vehicle.speed_kmh = speed
                    if zone.max_speed_kmh is not None and speed > zone.max_speed_kmh:
                        offenders.append(vehicle.track_id)
                        violations.append({
                            "zone_id": zone.id, "zone_name": zone.name, "source_id": zone.source_id,
                            "track_id": vehicle.track_id, "kind": "vehicle_overspeed",
                            "vehicle_class": vehicle.class_name, "missing_class_ids": [],
                            "person_bbox": list(vehicle.bbox), "speed_kmh": speed,
                            "max_speed_kmh": zone.max_speed_kmh,
                        })
            if vehicle_states is not None and zone.enabled:
                for vehicle in vehicles:
                    key = (zone.id, vehicle.track_id)
                    is_inside = inside(vehicle, zone)
                    previous = vehicle_states.get(key)
                    if is_inside:
                        vehicle_states[key] = "inside"
                    elif previous in {"inside", "exited"}:
                        vehicle_states[key] = "exited"
                        offenders.append(vehicle.track_id)
                        violations.append({"zone_id": zone.id, "zone_name": zone.name, "source_id": zone.source_id,
                                           "track_id": vehicle.track_id, "kind": "vehicle_exit",
                                           "vehicle_class": vehicle.class_name, "missing_class_ids": [],
                                           "person_bbox": list(vehicle.bbox)})
            zone_results.append({"zone_id": zone.id, "occupancy": len(vehicle_inside),
                                 "violation_count": len(offenders), "violating_track_ids": offenders})
            continue
        occupants = [person for person in people if zone.enabled and inside(person, zone)]
        offenders = []
        for person in occupants:
            required = set(zone.required_class_ids)
            if person.vest_status == "unobservable":
                required.discard(vest_class_id)
            missing = sorted(required - assigned[person.track_id])
            if zone.kind == "restricted" or missing:
                offenders.append(person.track_id)
                violations.append({
                    "zone_id": zone.id, "zone_name": zone.name, "source_id": zone.source_id,
                    "track_id": person.track_id, "kind": "intrusion" if zone.kind == "restricted" else "missing_ppe",
                    "missing_class_ids": missing if zone.kind == "ppe" else [],
                    "person_bbox": list(person.bbox),
                })
        zone_results.append({"zone_id": zone.id, "occupancy": len(occupants),
                             "violation_count": len(offenders), "violating_track_ids": offenders})
    return {"violations": violations, "zone_results": zone_results,
            "people": [{"track_id": person.track_id, "present_class_ids": sorted(assigned[person.track_id])} for person in people]}
