"""Tests for ObjectDetector spatial estimation and ObstacleDetector safety alerts."""

from __future__ import annotations

import numpy as np

from visionmate.ai.object_detector import ObjectDetector, classify_direction, estimate_distance_m
from visionmate.ai.obstacle_detector import ObstacleDetector
from visionmate.ai.types import BoundingBox, Detection


def test_spatial_direction_and_distance() -> None:
    assert classify_direction(0.20) == "left"
    assert classify_direction(0.50) == "center"
    assert classify_direction(0.85) == "right"

    near = estimate_distance_m("chair", 0.70)
    far = estimate_distance_m("chair", 0.15)
    assert near < far


def test_object_detector_custom_and_draw(sample_bgr_frame) -> None:
    mock_dets = [
        Detection("chair", 0.91, BoundingBox(0.05, 0.2, 0.30, 0.85)),
        Detection("bottle", 0.82, BoundingBox(0.45, 0.4, 0.55, 0.65)),
    ]
    detector = ObjectDetector(custom_infer_fn=lambda _f: mock_dets, confidence_threshold=0.5)
    results = detector.detect(sample_bgr_frame)

    assert len(results) == 2
    chair = next(d for d in results if d.label == "chair")
    assert chair.direction == "left"
    assert chair.distance_band == "near"

    drawn = ObjectDetector.draw_detections(sample_bgr_frame, results)
    assert drawn.shape == sample_bgr_frame.shape


def test_yolo_postprocess_decodes_yolov8_tensor() -> None:
    detector = ObjectDetector(confidence_threshold=0.5, input_size=320)
    # Standard YOLOv8 output tensor shape: [1, 4 + 80, N]
    tensor = np.zeros((1, 84, 2), dtype=np.float32)
    # Anchor 0: center=(160, 160), w=80, h=160, class 56 (chair) = 0.88
    tensor[0, 0:4, 0] = [160.0, 160.0, 80.0, 160.0]
    tensor[0, 4 + 56, 0] = 0.88
    # Anchor 1: low confidence ignored
    tensor[0, 0:4, 1] = [50.0, 50.0, 20.0, 20.0]
    tensor[0, 4 + 0, 1] = 0.10

    dets = detector._postprocess_yolo_output(tensor, orig_w=640, orig_h=480, scale=0.5, dx=0, dy=40)
    assert len(dets) == 1
    assert dets[0].label == "chair"
    assert dets[0].direction == "center"
    assert dets[0].confidence == 0.88


def test_obstacle_detector_evasive_guidance(sample_bgr_frame) -> None:
    obs = ObstacleDetector(warning_distance_m=2.0, danger_distance_m=1.2)

    center_chair = Detection(
        label="chair",
        confidence=0.9,
        box=BoundingBox(0.35, 0.15, 0.65, 0.95),
        direction="center",
        distance_m=0.9,
        distance_band="near",
    )
    alert = obs.analyze(sample_bgr_frame, [center_chair])
    assert alert.risk_level == "danger"
    assert alert.should_vibrate is True
    assert "Warning!" in alert.spoken_message
    assert "right" in alert.suggested_action.lower()


def test_obstacle_detector_flat_wall_detection() -> None:
    obs = ObstacleDetector()
    flat_wall = np.full((480, 640, 3), 120, dtype=np.uint8)
    alert = obs.analyze(flat_wall, [])
    assert alert.risk_level == "danger"
    assert alert.should_vibrate is True
    assert "wall" in alert.obstacle_label.lower()
