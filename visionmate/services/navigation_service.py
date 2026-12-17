"""Smart navigation assistance combining visual cues, landmarks, and GPS."""

from __future__ import annotations

from typing import Callable, Optional

import cv2
import numpy as np

from visionmate.ai.types import Detection, NavigationInstruction
from visionmate.config.constants import NAVIGATION_LANDMARKS, SAFETY_DISCLAIMER


class NavigationService:
    """Provides supplementary directional awareness using pathways, landmarks, and GPS."""

    def __init__(
        self,
        location_provider: Optional[Callable[[], tuple[float, float] | None]] = None,
    ) -> None:
        self._location_provider = location_provider

    def analyze_navigation(
        self,
        frame: np.ndarray,
        detections: list[Detection],
    ) -> NavigationInstruction:
        """Analyze walkable path clearance and visible landmarks."""
        gps = self._location_provider() if self._location_provider else None
        landmarks = [
            f"{d.label} ({d.direction}, {d.distance_m:.1f}m)"
            for d in detections
            if d.label in NAVIGATION_LANDMARKS
        ]

        clearance = self._estimate_clear_corridor(frame, detections)
        if clearance == "blocked":
            primary = "Path ahead has close obstacles. Pause and check with your cane before stepping."
        elif clearance == "left":
            primary = "Left corridor appears clearer. Bear slightly left while checking your path."
        elif clearance == "right":
            primary = "Right corridor appears clearer. Bear slightly right while checking your path."
        else:
            primary = "Center path appears open for the next few steps."

        if landmarks:
            primary += f" Nearby landmarks: {', '.join(landmarks[:3])}."

        return NavigationInstruction(
            primary_instruction=primary,
            corridor_clearance=clearance,
            landmarks=landmarks,
            gps_location=gps,
            safety_note=SAFETY_DISCLAIMER,
        )

    @staticmethod
    def _estimate_clear_corridor(
        frame: np.ndarray,
        detections: list[Detection],
    ) -> str:
        scores = {"left": 0.0, "center": 0.0, "right": 0.0}

        for det in detections:
            if det.distance_m <= 2.3:
                scores[det.direction] += max(0.5, 3.0 - det.distance_m)

        # Add lightweight floor-region edge clutter penalty from lower half of frame
        if frame is not None and frame.size > 0:
            h, w = frame.shape[:2]
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY) if frame.ndim == 3 else frame
            floor = gray[int(h * 0.55) : int(h * 0.92), :]
            edges = cv2.Canny(floor, 70, 170)
            third = max(1, w // 3)
            scores["left"] += float(np.mean(edges[:, :third] > 0)) * 2.5
            scores["center"] += float(np.mean(edges[:, third : 2 * third] > 0)) * 2.5
            scores["right"] += float(np.mean(edges[:, 2 * third :] > 0)) * 2.5

        if all(val > 1.8 for val in scores.values()):
            return "blocked"

        best_dir = min(("center", "left", "right"), key=lambda k: scores[k])
        return best_dir
