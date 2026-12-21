"""Shared data models for VisionMate AI perception modules."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal


DirectionHorizontal = Literal["left", "center", "right"]
DistanceBand = Literal["near", "medium", "far"]
RiskLevel = Literal["safe", "caution", "danger"]


@dataclass(frozen=True)
class BoundingBox:
    """Normalized [0..1] and pixel bounding box coordinates."""

    x1: float
    y1: float
    x2: float
    y2: float

    @property
    def width(self) -> float:
        return max(0.0, self.x2 - self.x1)

    @property
    def height(self) -> float:
        return max(0.0, self.y2 - self.y1)

    @property
    def center_x(self) -> float:
        return (self.x1 + self.x2) / 2.0

    @property
    def center_y(self) -> float:
        return (self.y1 + self.y2) / 2.0

    @property
    def area(self) -> float:
        return self.width * self.height


@dataclass
class Detection:
    """Single object detection result with spatial context."""

    label: str
    confidence: float
    box: BoundingBox  # normalized [0..1]
    direction: DirectionHorizontal = "center"
    distance_m: float = 2.5
    distance_band: DistanceBand = "medium"

    def to_speech(self, include_distance: bool = True) -> str:
        article = "an" if self.label[:1].lower() in "aeiou" else "a"
        pos = "in front of you" if self.direction == "center" else f"on your {self.direction}"
        if include_distance:
            return f"{article.capitalize()} {self.label} is {pos}, about {self.distance_m:.1f} meters away."
        return f"{article.capitalize()} {self.label} is {pos}."


@dataclass
class ObstacleAlert:
    """Safety alert produced by the obstacle awareness module."""

    risk_level: RiskLevel
    obstacle_label: str
    direction: DirectionHorizontal
    distance_m: float
    suggested_action: str
    spoken_message: str
    should_vibrate: bool = False


@dataclass
class OCRResult:
    """Extracted text and metadata from camera document scanning."""

    text: str
    confidence: float
    engine_used: str
    line_count: int
    warnings: list[str] = field(default_factory=list)


@dataclass
class CurrencyResult:
    """Currency recognition output with explicit confidence threshold flag."""

    currency_code: str
    denomination: str
    confidence: float
    is_confident: bool
    spoken_message: str


@dataclass
class FaceAwarenessResult:
    """Consent-aware person & face presence output."""

    person_count: int
    face_count: int
    recognized_names: list[str]
    descriptions: list[str]
    consent_enabled: bool
    spoken_summary: str
    expressions: list[str] = field(default_factory=list)


@dataclass
class SearchGuidance:
    """Directional tracking guidance when searching for a specific object."""

    requested_query: str
    resolved_label: str
    found: bool
    detection: Detection | None
    spoken_guidance: str


@dataclass
class NavigationInstruction:
    """Combined visual + location navigation guidance."""

    primary_instruction: str
    corridor_clearance: Literal["left", "center", "right", "blocked"]
    landmarks: list[str]
    gps_location: tuple[float, float] | None
    safety_note: str
