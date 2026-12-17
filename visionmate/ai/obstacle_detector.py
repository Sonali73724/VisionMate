"""Smart obstacle detection combining YOLO hazards and OpenCV corridor cues."""

from __future__ import annotations

import cv2
import numpy as np

from visionmate.ai.types import Detection, DirectionHorizontal, ObstacleAlert, RiskLevel
from visionmate.config.constants import HAZARD_CLASSES


class ObstacleDetector:
    """Evaluates collision risks from object detections and visual proximity cues.

    Note: Camera-based obstacle warnings are supplementary and never replace a
    white cane, guide dog, or accessible mobility aid.
    """

    def __init__(self, warning_distance_m: float = 1.8, danger_distance_m: float = 1.0) -> None:
        self.warning_distance_m = warning_distance_m
        self.danger_distance_m = danger_distance_m

    def set_thresholds(self, warning_distance_m: float, danger_distance_m: float | None = None) -> None:
        self.warning_distance_m = max(0.6, float(warning_distance_m))
        if danger_distance_m is not None:
            self.danger_distance_m = max(0.3, min(self.warning_distance_m - 0.2, float(danger_distance_m)))

    def analyze(self, frame: np.ndarray, detections: list[Detection]) -> ObstacleAlert:
        """Return the highest-priority obstacle alert for the current frame."""
        best_alert = self._evaluate_detections(detections)
        if best_alert is not None and best_alert.risk_level == "danger":
            return best_alert

        wall_alert = self._detect_unlabeled_surface_blockage(frame)
        if best_alert is None:
            return wall_alert
        if wall_alert.risk_level == "danger":
            return wall_alert
        return best_alert

    def _evaluate_detections(self, detections: list[Detection]) -> ObstacleAlert | None:
        hazards = [
            d for d in detections
            if d.label in HAZARD_CLASSES or d.box.area >= 0.20
        ]
        if not hazards:
            return None

        # Prioritize center path hazards, then nearest distance
        def _priority_key(d: Detection) -> tuple[float, float]:
            center_penalty = 0.0 if d.direction == "center" else 0.65
            return (d.distance_m + center_penalty, -d.box.area)

        top = min(hazards, key=_priority_key)
        is_center = top.direction == "center"
        is_large = top.box.area >= 0.28

        if top.distance_m <= self.danger_distance_m or (is_center and is_large):
            risk: RiskLevel = "danger"
        elif top.distance_m <= self.warning_distance_m:
            risk = "caution"
        else:
            risk = "safe"

        if risk == "safe":
            return ObstacleAlert(
                risk_level="safe",
                obstacle_label=top.label,
                direction=top.direction,
                distance_m=top.distance_m,
                suggested_action="Path ahead looks clear.",
                spoken_message=f"Path mostly clear. {top.label.capitalize()} {top.distance_m:.1f} meters on your {top.direction}.",
                should_vibrate=False,
            )

        action = self._choose_evasive_action(top.direction, detections)
        prefix = "Warning! " if risk == "danger" else "Caution. "
        pos = "ahead" if top.direction == "center" else f"on your {top.direction}"
        spoken = f"{prefix}{top.label.capitalize()} {pos}, {top.distance_m:.1f} meters away. {action}"

        return ObstacleAlert(
            risk_level=risk,
            obstacle_label=top.label,
            direction=top.direction,
            distance_m=top.distance_m,
            suggested_action=action,
            spoken_message=spoken,
            should_vibrate=True,
        )

    def _choose_evasive_action(
        self,
        hazard_dir: DirectionHorizontal,
        detections: list[Detection],
    ) -> str:
        if hazard_dir == "left":
            return "Keep slightly to your right."
        if hazard_dir == "right":
            return "Keep slightly to your left."

        left_blocked = any(d.direction == "left" and d.distance_m <= self.warning_distance_m for d in detections)
        right_blocked = any(d.direction == "right" and d.distance_m <= self.warning_distance_m for d in detections)
        if not right_blocked and left_blocked:
            return "Move slightly to your right."
        if not left_blocked and right_blocked:
            return "Move slightly to your left."
        if left_blocked and right_blocked:
            return "Stop and check carefully before stepping forward."
        return "Move slightly to your right."

    def _detect_unlabeled_surface_blockage(self, frame: np.ndarray) -> ObstacleAlert:
        """Detect flat walls, closed doors, or dense step edges directly ahead."""
        if frame is None or frame.size == 0:
            return ObstacleAlert(
                risk_level="safe",
                obstacle_label="none",
                direction="center",
                distance_m=5.0,
                suggested_action="No frame available.",
                spoken_message="Camera frame unavailable.",
                should_vibrate=False,
            )

        h, w = frame.shape[:2]
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY) if frame.ndim == 3 else frame
        center_roi = gray[int(h * 0.25) : int(h * 0.80), int(w * 0.28) : int(w * 0.72)]
        if center_roi.size == 0:
            return ObstacleAlert("safe", "none", "center", 5.0, "Path clear.", "Path ahead appears clear.", False)

        edges = cv2.Canny(center_roi, 60, 160)
        edge_density = float(np.mean(edges > 0))
        laplacian_var = float(cv2.Laplacian(center_roi, cv2.CV_64F).var())

        # Very low texture + low variance directly in front often means camera is right against a wall/door
        if edge_density < 0.012 and laplacian_var < 35.0:
            return ObstacleAlert(
                risk_level="danger",
                obstacle_label="wall or flat obstacle",
                direction="center",
                distance_m=0.7,
                suggested_action="Stop and check ahead with your cane.",
                spoken_message="Warning! Wall or close obstacle directly ahead. Stop and check before moving.",
                should_vibrate=True,
            )

        # Horizontal step-like edge clusters in lower frame may indicate stairs or curb
        lower_roi = gray[int(h * 0.55) : int(h * 0.92), int(w * 0.20) : int(w * 0.80)]
        sobel_y = np.abs(cv2.Sobel(lower_roi, cv2.CV_64F, 0, 1, ksize=3))
        horiz_ratio = float(np.mean(sobel_y > 45.0))
        if horiz_ratio > 0.24:
            return ObstacleAlert(
                risk_level="caution",
                obstacle_label="stairs or uneven surface",
                direction="center",
                distance_m=1.4,
                suggested_action="Slow down and check for steps or surface changes.",
                spoken_message="Caution. Possible stairs or uneven ground ahead. Proceed carefully.",
                should_vibrate=True,
            )

        return ObstacleAlert(
            risk_level="safe",
            obstacle_label="none",
            direction="center",
            distance_m=4.0,
            suggested_action="Path ahead looks clear.",
            spoken_message="Path ahead looks clear.",
            should_vibrate=False,
        )
