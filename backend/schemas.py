from typing import Literal
import math
from pydantic import BaseModel, ConfigDict, Field, model_validator
from .geometry import is_convex_quad, validate_polygon

PATHWAY_CLASSES = {
    "vehicle_pathway": frozenset({"truck", "forklift"}),
    "truck_pathway": frozenset({"truck"}),
    "forklift_pathway": frozenset({"forklift"}),
}
ZoneKind = Literal["ppe", "restricted", "worker_walkway", "vehicle_pathway", "truck_pathway", "forklift_pathway", "fire_smoke"]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Rect(StrictModel):
    x1: float = Field(ge=0, le=1)
    y1: float = Field(ge=0, le=1)
    x2: float = Field(ge=0, le=1)
    y2: float = Field(ge=0, le=1)

    @model_validator(mode="after")
    def ordered(self):
        if self.x2 - self.x1 < 0.005 or self.y2 - self.y1 < 0.005:
            raise ValueError("Rectangle must have positive width and height of at least 0.005")
        return self


class Point(StrictModel):
    x: float = Field(ge=0, le=1)
    y: float = Field(ge=0, le=1)


class SpeedCalibration(StrictModel):
    width_m: float = Field(ge=0.1, le=1000)
    length_m: float = Field(ge=0.1, le=1000)


class ReferenceLineCalibration(StrictModel):
    method: Literal["reference_line"] = "reference_line"
    start: Point
    end: Point
    distance_m: float = Field(default=1.0, ge=0.1, le=1000)

    @model_validator(mode="after")
    def visible_line(self):
        if math.hypot(self.end.x - self.start.x, self.end.y - self.start.y) < 0.005:
            raise ValueError("Reference line is too short; draw two distinct points")
        return self


class ZoneInput(StrictModel):
    source_id: str = Field(min_length=1, max_length=120)
    name: str = Field(min_length=1, max_length=80)
    kind: ZoneKind
    color: str | None = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$")
    shape: Literal["rectangle", "polygon"] = "rectangle"
    rect: Rect | None = None
    points: list[Point] | None = Field(default=None, min_length=3, max_length=64)
    required_class_ids: list[int] = Field(default_factory=list, max_length=20)
    anchor: Literal["feet", "centroid"] = "feet"
    enabled: bool = True
    speed_calibration: SpeedCalibration | ReferenceLineCalibration | None = None
    max_speed_kmh: float | None = Field(default=None, gt=0, le=200)

    def ground_corners(self):
        if self.points is not None:
            corners = tuple((point.x, point.y) for point in self.points)
            if is_convex_quad(corners):
                return corners
        rect = self.rect
        return ((rect.x1, rect.y1), (rect.x2, rect.y1), (rect.x2, rect.y2), (rect.x1, rect.y2))

    @model_validator(mode="after")
    def meaningful(self):
        if self.shape == "polygon":
            if not self.points:
                raise ValueError("Polygon zones require points")
            validate_polygon([(point.x, point.y) for point in self.points])
            self.rect = Rect(x1=min(point.x for point in self.points), y1=min(point.y for point in self.points),
                             x2=max(point.x for point in self.points), y2=max(point.y for point in self.points))
        elif self.rect is None or self.points is not None:
            raise ValueError("Rectangle zones require rect and must not contain polygon points")
        self.name = self.name.strip()
        if not self.name:
            raise ValueError("Zone name cannot be blank")
        if len(set(self.required_class_ids)) != len(self.required_class_ids):
            raise ValueError("Required PPE classes must be unique")
        if self.kind == "ppe" and not self.required_class_ids:
            raise ValueError("Select at least one required PPE class")
        if self.kind != "ppe" and self.required_class_ids:
            raise ValueError("Only PPE zones have PPE requirements")
        if self.kind == "worker_walkway" and self.anchor != "feet":
            raise ValueError("Worker walkways use the feet anchor")
        if self.speed_calibration is not None:
            if self.kind not in PATHWAY_CLASSES:
                raise ValueError("Speed calibration is only available on vehicle pathways")
        if self.max_speed_kmh is not None and self.speed_calibration is None:
            raise ValueError("Set the pathway calibration before setting a maximum speed")
        return self


class Zone(ZoneInput):
    id: str
    version: int = 1
    updated_at: str


class ZonePatch(StrictModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    kind: ZoneKind | None = None
    color: str | None = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$")
    rect: Rect | None = None
    shape: Literal["rectangle", "polygon"] | None = None
    points: list[Point] | None = Field(default=None, min_length=3, max_length=64)
    required_class_ids: list[int] | None = Field(default=None, max_length=20)
    anchor: Literal["feet", "centroid"] | None = None
    enabled: bool | None = None
    speed_calibration: SpeedCalibration | ReferenceLineCalibration | None = None
    max_speed_kmh: float | None = Field(default=None, gt=0, le=200)
    expected_version: int | None = Field(default=None, ge=1)


class StartRequest(StrictModel):
    kind: Literal["camera", "video"]
    address: str | None = Field(default=None, max_length=2048)
    video_id: str | None = Field(default=None, max_length=100)
    video_ids: list[str] | None = Field(default=None, min_length=1, max_length=100)
    loop: bool = False

    @model_validator(mode="after")
    def source(self):
        if self.kind == "camera" and (not self.address or self.video_id or self.video_ids):
            raise ValueError("Camera mode requires an address and no video_id")
        if self.kind == "video" and (self.address or bool(self.video_id) == bool(self.video_ids)):
            raise ValueError("Video mode requires either video_id or video_ids and no camera address")
        if self.video_ids and (len(set(self.video_ids)) != len(self.video_ids) or any(not value or len(value) > 100 for value in self.video_ids)):
            raise ValueError("Video IDs must be unique and non-empty")
        return self


class MonitorSettings(StrictModel):
    confidence: float = Field(default=0.25, ge=0.05, le=0.95)
    smoke_confidence: float = Field(default=0.35, ge=0.35, le=0.95)
    association_threshold: float = Field(default=0.5, ge=0.2, le=0.95)
    resolve_after_seconds: float = Field(default=1.5, ge=0.2, le=10)
