import hashlib
import logging
import math
from pathlib import Path
import threading
import time
from urllib.parse import urlsplit
import uuid

import cv2
import numpy as np

from .adam import ClipSignal
from .config import ROOT
from .rules import PersonTracker, area, evaluate_zones, intersection
from .schemas import PATHWAY_CLASSES
from .store import utc_now
from .vehicle_detector import VehicleDetector
from .vehicle_tracking import VehicleTracker
from .fire_detector import FireSmokeDetector

logger = logging.getLogger(__name__)
ZONE_COLORS = {
    "restricted": (30, 160, 245),
    "vehicle_pathway": (246, 92, 139),
    "truck_pathway": (178, 145, 8),
    "forklift_pathway": (246, 92, 139),
    "fire_smoke": (20, 110, 240),
}

# Process recorded fire/smoke sources at a stable rate in video time. If the
# machine cannot keep up, slow playback rather than skip additional evidence.
FIRE_VIDEO_SAMPLE_FPS = 5.0
FIRE_HIGH_CONFIDENCE = 0.50
SHOE_DISPLAY_PERSON_CONFIDENCE = 0.40
# Image-space heuristic, not a calibrated distance in metres.
NEAR_HAZARD_PERSON_CONFIDENCE = 0.55
NEAR_HAZARD_MAX_PERSON_HEIGHTS = 0.75
NEAR_HAZARD_CONFIRM_FRAMES = 2


def fire_video_skips(source_fps, carry):
    sample_fps = min(source_fps, FIRE_VIDEO_SAMPLE_FPS)
    carry += max(0.0, source_fps / sample_fps - 1)
    skip = int(carry)
    return skip, carry - skip


def display_detections(detections, person_ids, association_threshold):
    """Only display shoe boxes that could be associated with a detected person.

    Keep the original detections for rule evaluation. A missed person can also
    cause a real shoe to be hidden, so absence from the display is not proof.
    """
    people = [item for item in detections
              if item.class_id in person_ids and item.confidence >= SHOE_DISPLAY_PERSON_CONFIDENCE]
    displayed = []
    for item in detections:
        name = item.class_name.lower().strip().replace('_', '-').replace(' ', '-')
        if name in {'shoes', 'safety-shoes'}:
            item_area = area(item.bbox)
            if item_area <= 0 or not any(
                intersection(item.bbox, person.bbox) / item_area >= association_threshold
                for person in people
            ):
                continue
        displayed.append(item)
    return displayed


def person_hazard_gap(person_box, hazard_box, width, height):
    """Shortest image-space box gap in units of the person's box height."""
    person_height = (person_box[3] - person_box[1]) * height
    if width <= 0 or height <= 0 or person_height <= 0:
        return math.inf
    dx = max(0.0, person_box[0] - hazard_box[2], hazard_box[0] - person_box[2]) * width
    dy = max(0.0, person_box[1] - hazard_box[3], hazard_box[1] - person_box[3]) * height
    return math.hypot(dx, dy) / person_height


def draw_overlay(frame, detections, zones, evaluation):
    image = frame.copy()
    h, w = image.shape[:2]
    red_people = {item["track_id"] for item in evaluation["violations"]}
    red_zones = {item["zone_id"] for item in evaluation["violations"]}
    for zone in zones:
        if not zone.enabled:
            continue
        custom = tuple(int(zone.color[i:i+2], 16) for i in (5, 3, 1)) if zone.color else None
        color = (68, 68, 239) if zone.id in red_zones else custom or ZONE_COLORS.get(zone.kind, (100, 190, 30))
        r = zone.rect
        a, b = (int(r.x1*w), int(r.y1*h)), (int(r.x2*w), int(r.y2*h))
        if zone.shape == "polygon":
            vertices = np.array([(round(point.x*w), round(point.y*h)) for point in zone.points], dtype=np.int32)
            cv2.polylines(image, [vertices], True, color, 2, cv2.LINE_AA)
        else:
            cv2.rectangle(image, a, b, color, 2)
        cv2.putText(image, zone.name.encode("ascii", "replace").decode()[:35], (a[0]+4, min(h-8, a[1]+20)), cv2.FONT_HERSHEY_SIMPLEX, 0.55, color, 2)
    for item in detections:
        a, b = (int(item.bbox[0]*w), int(item.bbox[1]*h)), (int(item.bbox[2]*w), int(item.bbox[3]*h))
        color = ((0, 100, 240) if item.class_name == "fire" else (225, 145, 30)) if item.class_id in {2000, 2001} else ((68, 68, 239) if item.track_id in red_people else (240, 135, 60) if item.track_id else (70, 200, 70))
        cv2.rectangle(image, a, b, color, 2)
        label = item.class_name
        if item.class_id in {2000, 2001}:
            label += f" {item.confidence:.0%}"
        if item.speed_kmh is not None:
            label += f" | ~{item.speed_kmh:.1f} km/h"
        elif item.speed_px_s is not None:
            label += f" | {item.speed_px_s:.0f} px/s"
        cv2.putText(image, label, (a[0]+2, max(15, a[1]-5)), cv2.FONT_HERSHEY_SIMPLEX, 0.45, color, 1, cv2.LINE_AA)
    return image


class Monitor:
    """One decoder/inference worker shared by all connected viewers."""

    def __init__(self, settings, detector, store):
        self.settings, self.detector, self.store = settings, detector, store
        self.lock = threading.RLock()
        self.clip_signal = ClipSignal()
        self.lifecycle = threading.RLock()
        self.evaluation_lock = threading.RLock()
        self.stop_event = threading.Event()
        self.paused = threading.Event()
        self.thread = None
        self.revision = 0
        self.state = "idle"
        self.error = None
        self.source = None
        self.playlist = None
        self.jpeg = None
        self.last_frame = None
        self.detections = []
        self.evaluation = {"violations": [], "zone_results": [], "people": []}
        self.gates = {}
        self.tracker = PersonTracker()
        self.vehicle_tracker = VehicleTracker()
        self.fire_tracker = PersonTracker(class_aware=True)
        self.fire_detector = None
        self.fire_confirmations = {}
        self.fire_high_confirmations = {}
        self.proximity_confirmations = {}
        self.vehicle_detectors = {}
        self.vehicle_states = {}
        self.vehicle_zone_signatures = {}
        self.frame_id = 0
        self.frames_processed = 0
        self.fps = 0.0
        self.inference_ms = 0.0
        self.position_seconds = 0.0
        self.duration_seconds = 0.0
        self.ready_event = threading.Event()

    def videos(self):
        videos = [{"id": row["id"], "name": row["name"], "size": row["size"], "sample": False}
                  for row in self.store.videos()]
        if (ROOT / "uploads/Safety Helmet Videos.mp4").is_file():
            videos.insert(0, {"id": "sample-video", "name": "Safety Helmet Videos.mp4", "size": 0, "sample": True})
        return videos

    def resolve_source(self, request):
        if request.kind == "camera":
            address = request.address.strip()
            if address.isdigit():
                if int(address) > 32:
                    raise ValueError("Camera index must be between 0 and 32")
                target = int(address)
                label = "Laptop webcam" if target == 0 else f"Camera {target}"
            else:
                parsed = urlsplit(address)
                if parsed.scheme not in {"rtsp", "rtsps", "http", "https"} or not parsed.hostname:
                    raise ValueError("Enter a camera index or an RTSP/HTTP(S) stream URL")
                target, label = address, "Network camera"
            return {"id": "camera-" + hashlib.sha256(address.encode()).hexdigest()[:24], "name": label,
                    "kind": "camera", "loop": False}, target
        if request.video_id == "sample-video" and (ROOT / "uploads/Safety Helmet Videos.mp4").is_file():
            return {"id": "sample-video", "name": "Safety Helmet Videos.mp4", "kind": "video", "loop": request.loop}, str(ROOT / "uploads/Safety Helmet Videos.mp4")
        for video in self.store.videos():
            if video["id"] == request.video_id:
                return {"id": video["id"], "name": video["name"], "kind": "video", "loop": request.loop}, str(self.store.uploads / video["filename"])
        raise KeyError("Video not found")

    def start(self, request, *, source_name=None):
        if request.kind == "video":
            ids = request.video_ids or [request.video_id]
            playlist = [self.resolve_source(request.model_copy(update={"video_id": video_id, "video_ids": None})) for video_id in ids]
        else:
            playlist = [self.resolve_source(request)]
        source, target = playlist[0]
        if source_name is not None:
            source["name"] = source_name
        with self.lifecycle:
            self.stop()
            with self.lock:
                self.clip_signal.reset()
                self.source, self.state, self.error = source, "opening", None
                self.playlist = {"video_ids": [item[0]["id"] for item in playlist], "index": 0, "loop": request.loop} if request.kind == "video" else None
                self.jpeg, self.last_frame = None, None
                self.detections = []
                self.evaluation = {"violations": [], "zone_results": [], "people": []}
                self.tracker = PersonTracker()
                self.vehicle_tracker = VehicleTracker()
                self.fire_tracker = PersonTracker(class_aware=True)
                self.fire_confirmations.clear()
                self.fire_high_confirmations.clear()
                self.proximity_confirmations.clear()
                self.vehicle_states.clear()
                self.vehicle_zone_signatures.clear()
                self.frames_processed = 0
                self.position_seconds = self.duration_seconds = 0
                self.stop_event = threading.Event()
                self.paused.clear()
                self.ready_event.clear()
                self.revision += 1
            self.thread = threading.Thread(target=self._worker, args=(source, target, playlist), name="ppe-inference", daemon=True)
            self.thread.start()
            if not self.ready_event.wait(8):
                self.stop_event.set()
                raise RuntimeError("Opening the source timed out; wait for it to stop before retrying")
            if self.error:
                raise ValueError(self.error)

    def stop(self):
        with self.lifecycle:
            self.stop_event.set()
            self.paused.clear()
            if self.thread and self.thread.is_alive():
                self.thread.join(timeout=8)
                if self.thread.is_alive():
                    raise RuntimeError("The capture driver is still stopping; retry shortly")
            with self.evaluation_lock:
                for entry in self.gates.values():
                    self.store.resolve(entry["id"], "monitoring_stopped")
                self.gates.clear()
            with self.lock:
                if self.source:
                    self.state = "stopped"
                self.fps = 0
                self.revision += 1

    def pause(self, value):
        with self.lock:
            if self.state not in {"running", "paused"}:
                raise ValueError("No running source")
            self.clip_signal.reset()
            self.paused.set() if value else self.paused.clear()
            self.state = "paused" if value else "running"
            self.revision += 1

    def _capture(self, target):
        if isinstance(target, int):
            cap = cv2.VideoCapture(target, cv2.CAP_DSHOW) if __import__('os').name == "nt" else cv2.VideoCapture(target)
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
            return cap
        if str(target).startswith(("rtsp://", "rtsps://", "http://", "https://")):
            return cv2.VideoCapture(target, cv2.CAP_FFMPEG, [cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, 5000, cv2.CAP_PROP_READ_TIMEOUT_MSEC, 3000])
        return cv2.VideoCapture(target)

    def _worker(self, source, target, playlist):
        cap = None
        try:
            cap = self._capture(target)
            if not cap.isOpened():
                raise ValueError("Unable to open the video or camera; check its connection and format")
            fps = cap.get(cv2.CAP_PROP_FPS)
            fps = fps if 0 < fps <= 240 else 25
            total = cap.get(cv2.CAP_PROP_FRAME_COUNT)
            with self.lock:
                self.duration_seconds = total / fps if source["kind"] == "video" and total > 0 else 0
                self.state = "running"
                self.revision += 1
            self.ready_event.set()
            skip_fraction = 0.0
            fire_skip_fraction = 0.0
            playlist_index = 0
            frames_in_clip = 0
            while not self.stop_event.is_set():
                if self.paused.wait(0) and not self.stop_event.wait(0.05):
                    continue
                started = time.monotonic()
                ok, frame = cap.read()
                if not ok or frame is None:
                    if source["kind"] == "video" and frames_in_clip == 0:
                        raise ValueError("Video has no readable frames; check its format")
                    if source["kind"] == "video" and (playlist_index + 1 < len(playlist) or source["loop"]):
                        playlist_index = (playlist_index + 1) % len(playlist)
                        next_source, next_target = playlist[playlist_index]
                        cap.release()
                        cap = self._capture(next_target)
                        if not cap.isOpened():
                            raise ValueError("Unable to open the next video in the playlist")
                        fps = cap.get(cv2.CAP_PROP_FPS)
                        fps = fps if 0 < fps <= 240 else 25
                        total = cap.get(cv2.CAP_PROP_FRAME_COUNT)
                        with self.evaluation_lock:
                            self._clear_gates()
                            self.tracker = PersonTracker()
                            self.vehicle_tracker = VehicleTracker()
                            self.fire_tracker = PersonTracker(class_aware=True)
                            self.vehicle_states.clear()
                            self.vehicle_zone_signatures.clear()
                            with self.lock:
                                source = next_source
                                self.source = source
                                self.playlist["index"] = playlist_index
                                self.clip_signal.reset()
                                self.jpeg, self.last_frame = None, None
                                self.detections = []
                                self.evaluation = {"violations": [], "zone_results": [], "people": []}
                                self.position_seconds = 0
                                self.duration_seconds = total / fps if total > 0 else 0
                                self.revision += 1
                        frames_in_clip = 0
                        skip_fraction = fire_skip_fraction = 0.0
                        continue
                    if source["kind"] == "video":
                        with self.lock:
                            self.state = "ended"
                        break
                    raise ValueError("Camera stream disconnected; reconnect the source")
                frames_in_clip += 1
                capture_time = time.monotonic()
                video_position = 0.0
                if source["kind"] == "video":
                    video_position = cap.get(cv2.CAP_PROP_POS_FRAMES) / fps
                    presentation_time = cap.get(cv2.CAP_PROP_POS_MSEC) / 1000
                    capture_time = (presentation_time if math.isfinite(presentation_time) and presentation_time > 0
                                    else max(0.0, video_position - 1 / fps))
                h, w = frame.shape[:2]
                scale = min(1, 1280 / w, 960 / h)
                if scale < 1:
                    frame = cv2.resize(frame, (round(w * scale), round(h * scale)), interpolation=cv2.INTER_AREA)
                options = self.store.monitor_settings()
                detections, inference_ms = self.detector.predict(frame, options.confidence)
                vehicle_classes = {name for zone in self.store.zones(source["id"]) if zone.enabled
                                   for name in PATHWAY_CLASSES.get(zone.kind, ())}
                vehicles, vehicle_ms = self._predict_vehicles(vehicle_classes, frame, options.confidence)
                inference_ms += vehicle_ms
                fire_zones = any(zone.enabled and zone.kind == "fire_smoke" for zone in self.store.zones(source["id"]))
                hazards = []
                if fire_zones:
                    if self.fire_detector is None:
                        self.fire_detector = FireSmokeDetector(self.settings.fire_model_path, self.detector.device,
                                                               self.settings.image_size)
                    hazards, fire_ms = self.fire_detector.predict(frame, options.confidence, options.smoke_confidence)
                    inference_ms += fire_ms
                if self.stop_event.is_set():
                    break
                if self.paused.is_set():
                    continue
                with self.evaluation_lock:
                    self.vehicle_tracker.update(vehicles, capture_time, w, h)
                    detections.extend(vehicles)
                    self.fire_tracker.update(hazards, time.monotonic())
                    for hazard in hazards:
                        hazard.track_id += 1000000
                    detections.extend(hazards)
                    people = [item for item in detections if item.class_id in self.detector.person_ids]
                    self.tracker.update(people, time.monotonic())
                    self._evaluate(frame, detections, emit=True, advance_fire=True)
                    success, buffer = cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, 82])
                    if not success:
                        raise ValueError("Unable to encode video frame")
                    with self.lock:
                        self.last_frame, self.detections = frame, detections
                        self.jpeg = buffer.tobytes()
                        self.frame_id += 1
                        self.frames_processed += 1
                        self.inference_ms = round(inference_ms, 1)
                        self.position_seconds = video_position
                        self.fps = round(1 / max(0.001, time.monotonic() - started), 1)
                        self.revision += 1
                playback_fps = min(fps, FIRE_VIDEO_SAMPLE_FPS) if source["kind"] == "video" and fire_zones else min(fps, self.settings.max_fps)
                self.stop_event.wait(max(0, 1 / playback_fps - (time.monotonic() - started)))
                if source["kind"] == "video":
                    if fire_zones:
                        skip, fire_skip_fraction = fire_video_skips(fps, fire_skip_fraction)
                    else:
                        skip_fraction += max(0, (time.monotonic() - started) * fps - 1)
                        skip = min(120, int(skip_fraction))
                        skip_fraction -= skip
                    for _ in range(skip):
                        if not cap.grab():
                            break
        except Exception as error:
            # Capture errors are deliberately generic: camera URLs can contain credentials.
            logger.error("Monitoring stopped (%s)", type(error).__name__)
            with self.lock:
                self.error = str(error) if isinstance(error, ValueError) else "Monitoring failed; inspect the backend log and reconnect"
                self.state = "error"
        finally:
            if cap is not None:
                cap.release()
            self.ready_event.set()
            self._clear_gates()
            with self.lock:
                if self.stop_event.is_set() and self.state != "error":
                    self.state = "stopped"
                self.fps = 0
                self.revision += 1

    def _predict_vehicles(self, classes, frame, confidence):
        detections, inference_ms = [], 0.0
        for name in sorted(classes):
            detector = self.vehicle_detectors.get(name)
            if detector is None:
                path = self.settings.vehicle_model_paths[name]
                if not path.is_file():
                    raise ValueError(f"Missing {name} model weights. See HANDOVER.md.")
                detector = VehicleDetector([path], self.detector.device, vehicle_class=name)
                self.vehicle_detectors[name] = detector
            results, elapsed = detector.predict(frame, confidence)
            detections.extend(results)
            inference_ms += elapsed
        return detections, inference_ms

    def _clear_gates(self):
        with self.evaluation_lock:
            self.fire_confirmations.clear()
            self.fire_high_confirmations.clear()
            self.proximity_confirmations.clear()
            for entry in self.gates.values():
                self.store.resolve(entry["id"], "monitoring_stopped")
            self.gates.clear()

    def _evaluate(self, frame, detections, emit, advance_fire=False):
        source = self.source
        if not source:
            return
        zones = self.store.zones(source["id"])
        options = self.store.monitor_settings()
        signatures = {zone.id: (zone.kind, zone.shape, zone.rect.model_dump_json(),
                               tuple((p.x, p.y) for p in zone.points or []), zone.anchor)
                      for zone in zones if zone.enabled and zone.kind in PATHWAY_CLASSES}
        alive = {-track_id for track_id in self.vehicle_tracker.tracks}
        self.vehicle_states = {key: state for key, state in self.vehicle_states.items()
                               if key[0] in signatures and key[1] in alive
                               and self.vehicle_zone_signatures.get(key[0]) == signatures[key[0]]}
        self.vehicle_zone_signatures = signatures
        evaluation = evaluate_zones(detections, zones, self.detector.person_ids, self.detector.ppe_ids,
                                    options.association_threshold, self.vehicle_states)
        versions = {zone.id: zone.version for zone in zones if zone.enabled and zone.kind == "fire_smoke"}
        fire_items = [item for item in evaluation["violations"] if item["kind"] in {"fire_detected", "smoke_detected"}]
        fire_keys = {(item["zone_id"], versions[item["zone_id"]], item["track_id"], item["kind"]) for item in fire_items}
        high_fire_keys = {(item["zone_id"], versions[item["zone_id"]], item["track_id"], item["kind"])
                          for item in fire_items if item["kind"] == "fire_detected"
                          and item["confidence"] >= FIRE_HIGH_CONFIDENCE}
        if advance_fire:
            self.fire_confirmations = {key: self.fire_confirmations.get(key, 0) + 1 for key in fire_keys}
            self.fire_high_confirmations = {key: self.fire_high_confirmations.get(key, 0) + 1 for key in high_fire_keys}
        else:
            self.fire_confirmations = {key: count for key, count in self.fire_confirmations.items() if key in fire_keys}
            self.fire_high_confirmations = {key: count for key, count in self.fire_high_confirmations.items() if key in high_fire_keys}
        evaluation["violations"] = [item for item in evaluation["violations"]
            if item["kind"] not in {"fire_detected", "smoke_detected"} or
            self.fire_confirmations.get((item["zone_id"], versions[item["zone_id"]], item["track_id"], item["kind"]), 0) >= 3 or
            self.fire_high_confirmations.get((item["zone_id"], versions[item["zone_id"]], item["track_id"], item["kind"]), 0) >= 2]
        # Only confirmed hazards can produce a proximity event. Treat people
        # and hazards as image-space boxes, not a calibrated real-world range.
        h, w = frame.shape[:2]
        people = [item for item in detections if item.class_id in self.detector.person_ids
                  and item.track_id is not None and item.confidence >= NEAR_HAZARD_PERSON_CONFIDENCE]
        candidates = {}
        for hazard in evaluation["violations"]:
            if hazard["kind"] not in {"fire_detected", "smoke_detected"}:
                continue
            hazard_name = "fire" if hazard["kind"] == "fire_detected" else "smoke"
            for person in people:
                gap = person_hazard_gap(person.bbox, hazard["person_bbox"], w, h)
                if gap > NEAR_HAZARD_MAX_PERSON_HEIGHTS:
                    continue
                key = (hazard["zone_id"], versions[hazard["zone_id"]], person.track_id, hazard_name)
                candidate = {"zone_id": hazard["zone_id"], "zone_name": hazard["zone_name"],
                             "source_id": hazard["source_id"], "track_id": person.track_id,
                             "kind": "person_near_" + hazard_name, "missing_class_ids": [],
                             "person_bbox": list(person.bbox), "hazard_bbox": hazard["person_bbox"],
                             "hazard_track_id": hazard["track_id"], "hazard_confidence": hazard["confidence"],
                             "person_confidence": round(person.confidence, 4), "proximity_ratio": round(gap, 3)}
                if key not in candidates or gap < candidates[key][0]:
                    candidates[key] = (gap, candidate)
        if advance_fire:
            self.proximity_confirmations = {key: self.proximity_confirmations.get(key, 0) + 1 for key in candidates}
        else:
            self.proximity_confirmations = {key: count for key, count in self.proximity_confirmations.items() if key in candidates}
        evaluation["violations"].extend(candidate for key, (_, candidate) in candidates.items()
                                        if self.proximity_confirmations.get(key, 0) >= NEAR_HAZARD_CONFIRM_FRAMES)
        for result in evaluation["zone_results"]:
            if result["zone_id"] in versions:
                confirmed = [item["track_id"] for item in evaluation["violations"] if item["zone_id"] == result["zone_id"]]
                result["violation_count"], result["violating_track_ids"] = len(confirmed), confirmed
        if emit:
            now = time.monotonic()
            current = {}
            for item in evaluation["violations"]:
                key = (item["zone_id"], item["track_id"], item["kind"], tuple(item["missing_class_ids"]))
                current[key] = item
            newcomers = [key for key in current if key not in self.gates]
            snapshot = None
            if newcomers:
                snapshot = uuid.uuid4().hex + '.jpg'
                shown = display_detections(detections, self.detector.person_ids, options.association_threshold)
                annotated = draw_overlay(frame, shown, zones, evaluation)
                ok, buffer = cv2.imencode('.jpg', annotated, [cv2.IMWRITE_JPEG_QUALITY, 85])
                if ok:
                    (self.store.snapshots / snapshot).write_bytes(buffer.tobytes())
                else:
                    snapshot = None
            for key, item in current.items():
                if key not in self.gates:
                    payload = {**item, "source_name": source["name"],
                               "missing_classes": [self.detector.names[value] for value in item["missing_class_ids"]]}
                    self.gates[key] = {"id": self.store.add_alert(payload, snapshot), "last_seen": now}
                self.gates[key]["last_seen"] = now
            enabled = {zone.id for zone in zones if zone.enabled}
            for key, entry in list(self.gates.items()):
                if key not in current and (key[0] not in enabled or now - entry["last_seen"] >= options.resolve_after_seconds):
                    self.store.resolve(entry["id"])
                    del self.gates[key]
            if newcomers:
                self.store.prune()
        with self.lock:
            self.evaluation = evaluation
            if advance_fire and not self.stop_event.is_set() and not self.paused.is_set():
                ppe_versions = {z.id: z.version for z in zones if z.enabled and z.kind == "ppe"}
                video = source["kind"] == "video"
                pathways = {z.id for z in zones if video and z.enabled and "forklift" in PATHWAY_CLASSES.get(z.kind, ())}
                if ppe_versions or pathways or (video and versions):
                    violations = evaluation["violations"] if video else [item for item in evaluation["violations"] if item["kind"] == "missing_ppe"]
                    self.clip_signal.frame(violations, pathways, time.monotonic(), ppe_versions)
                else:
                    self.clip_signal.reset()

    def refresh(self, rules_changed=False):
        with self.evaluation_lock:
            if self.last_frame is not None:
                self._evaluate(self.last_frame, self.detections, emit=self.state == "running")
                if rules_changed:
                    current = {(item["zone_id"], item["track_id"], item["kind"], tuple(item["missing_class_ids"])) for item in self.evaluation["violations"]}
                    for key, entry in list(self.gates.items()):
                        if key not in current:
                            self.store.resolve(entry["id"], "rule_changed")
                            del self.gates[key]
            with self.lock:
                self.revision += 1

    def snapshot(self):
        # Lock order matches the worker: evaluation first, then public state.
        with self.evaluation_lock, self.lock:
            zones = self.store.zones(self.source["id"]) if self.source else []
            shown = display_detections(self.detections, self.detector.person_ids,
                                       self.store.monitor_settings().association_threshold)
            counts = dict.fromkeys([*self.detector.names.values(), "truck", "forklift", "fire", "smoke"], 0)
            for detection in shown:
                counts[detection.class_name] += 1
            h, w = self.last_frame.shape[:2] if self.last_frame is not None else (0, 0)
            packet = {
                "type": "frame", "sequence": self.revision, "frame_id": self.frame_id,
                "timestamp": utc_now(), "has_frame": self.jpeg is not None,
                "width": w, "height": h, "state": self.state, "error": self.error,
                "source": self.source, "playlist": self.playlist, "fps": self.fps, "inference_ms": self.inference_ms,
                "frames_processed": self.frames_processed, "position_seconds": self.position_seconds,
                "duration_seconds": self.duration_seconds, "counts": counts,
                "detections": [item.public() for item in shown],
                "zones": [zone.model_dump(mode="json") for zone in zones],
                **self.evaluation, "active_alert_count": len(self.gates),
                "alerts": self.store.alerts(limit=50)["items"],
            }
            return packet, self.jpeg
