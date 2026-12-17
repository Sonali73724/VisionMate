"""Lightweight, mobile-compatible YOLO object detector with spatial estimation."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Callable, Iterable, Optional

import cv2
import numpy as np

from visionmate.ai.types import BoundingBox, Detection, DirectionHorizontal, DistanceBand
from visionmate.config.constants import COCO_CLASSES, KNOWN_OBJECT_HEIGHTS_M
from visionmate.core.platform_utils import get_asset_path

logger = logging.getLogger(__name__)


def classify_direction(center_x: float) -> DirectionHorizontal:
    """Map normalized horizontal center [0..1] to left / center / right."""
    if center_x < 0.36:
        return "left"
    if center_x > 0.64:
        return "right"
    return "center"


def estimate_distance_m(label: str, box_height_norm: float, focal_factor: float = 0.88) -> float:
    """Estimate approximate distance in meters using pinhole geometry priors.

    Uses standard smartphone vertical FOV (~60 deg => focal_factor ~ 0.87).
    """
    if box_height_norm <= 0.02:
        return 8.0
    ref_height = KNOWN_OBJECT_HEIGHTS_M.get(label, 0.75)
    distance = (ref_height * focal_factor) / box_height_norm
    return float(max(0.3, min(12.0, round(distance, 2))))


def classify_distance_band(distance_m: float) -> DistanceBand:
    if distance_m <= 1.5:
        return "near"
    if distance_m <= 3.5:
        return "medium"
    return "far"


class ObjectDetector:
    """Real-time YOLO object detector supporting ONNX (OpenCV DNN / ORT) & Ultralytics.

    On Android APKs, OpenCV DNN + exported YOLOv8n/YOLOv5n `.onnx` runs efficiently
    without bundling multi-gigabyte PyTorch binaries.
    """

    def __init__(
        self,
        model_path: Optional[Path | str] = None,
        confidence_threshold: float = 0.45,
        nms_threshold: float = 0.45,
        input_size: int = 320,
        classes: Iterable[str] = COCO_CLASSES,
        backend: str = "auto",
        custom_infer_fn: Optional[Callable[[np.ndarray], list[Detection]]] = None,
    ) -> None:
        self.confidence_threshold = confidence_threshold
        self.nms_threshold = nms_threshold
        self.input_size = input_size
        self.classes = tuple(classes)
        self.backend = backend
        self.custom_infer_fn = custom_infer_fn

        self.model_path = Path(model_path) if model_path else self._discover_default_model()
        self._active_backend: str = "uninitialized"
        self._cv_net = None
        self._ort_session = None
        self._yolo_model = None
        self._init_backend()

    @property
    def active_backend(self) -> str:
        return self._active_backend

    def set_confidence_threshold(self, value: float) -> None:
        self.confidence_threshold = max(0.15, min(0.95, float(value)))

    def _discover_default_model(self) -> Path:
        models_dir = get_asset_path("models")
        for candidate in ("yolov8n.onnx", "yolov5n.onnx", "yolov8n.pt"):
            path = models_dir / candidate
            if path.exists():
                return path
        return models_dir / "yolov8n.onnx"

    def _init_backend(self) -> None:
        if self.custom_infer_fn is not None:
            self._active_backend = "custom"
            return

        if self.backend in ("auto", "onnx_cv2") and self.model_path.suffix == ".onnx" and self.model_path.exists():
            try:
                self._cv_net = cv2.dnn.readNetFromONNX(str(self.model_path))
                self._active_backend = "onnx_cv2"
                logger.info("Loaded YOLO ONNX model via OpenCV DNN: %s", self.model_path)
                return
            except Exception as exc:
                logger.warning("OpenCV DNN ONNX load failed (%s), trying fallbacks.", exc)

        if self.backend in ("auto", "onnxruntime") and self.model_path.suffix == ".onnx" and self.model_path.exists():
            try:
                import onnxruntime as ort  # type: ignore

                self._ort_session = ort.InferenceSession(
                    str(self.model_path),
                    providers=["CPUExecutionProvider"],
                )
                self._active_backend = "onnxruntime"
                logger.info("Loaded YOLO ONNX model via ONNXRuntime: %s", self.model_path)
                return
            except Exception as exc:
                logger.warning("ONNXRuntime load failed: %s", exc)

        if self.backend in ("auto", "ultralytics"):
            try:
                from ultralytics import YOLO  # type: ignore

                pt_candidate = self.model_path
                if pt_candidate.suffix != ".pt" and not pt_candidate.exists():
                    pt_candidate = get_asset_path("models", "yolov8n.pt")
                if pt_candidate.exists():
                    self._yolo_model = YOLO(str(pt_candidate))
                    self._active_backend = "ultralytics"
                    logger.info("Loaded Ultralytics YOLO model: %s", pt_candidate)
                    return
            except Exception as exc:
                logger.debug("Ultralytics backend unavailable: %s", exc)

        self._active_backend = "no_weights_fallback"
        logger.warning(
            "No YOLO weights found at %s. Run scripts/export_mobile_models.py to generate yolov8n.onnx.",
            self.model_path,
        )

    def detect(self, frame: np.ndarray) -> list[Detection]:
        """Run object detection on a BGR frame and return spatially enriched detections."""
        if frame is None or frame.size == 0:
            return []

        if self.custom_infer_fn is not None:
            raw = self.custom_infer_fn(frame)
            return [self._enrich_spatial(d) for d in raw if d.confidence >= self.confidence_threshold]

        if self._active_backend == "onnx_cv2" and self._cv_net is not None:
            return self._detect_onnx_cv2(frame)
        if self._active_backend == "onnxruntime" and self._ort_session is not None:
            return self._detect_onnxruntime(frame)
        if self._active_backend == "ultralytics" and self._yolo_model is not None:
            return self._detect_ultralytics(frame)
        return []

    def _enrich_spatial(self, det: Detection) -> Detection:
        direction = classify_direction(det.box.center_x)
        dist = estimate_distance_m(det.label, det.box.height)
        band = classify_distance_band(dist)
        return Detection(
            label=det.label,
            confidence=det.confidence,
            box=det.box,
            direction=direction,
            distance_m=dist,
            distance_band=band,
        )

    def _letterbox(self, frame: np.ndarray) -> tuple[np.ndarray, float, int, int]:
        h, w = frame.shape[:2]
        size = self.input_size
        scale = min(size / w, size / h)
        nw, nh = int(round(w * scale)), int(round(h * scale))
        resized = cv2.resize(frame, (nw, nh), interpolation=cv2.INTER_LINEAR)
        canvas = np.full((size, size, 3), 114, dtype=np.uint8)
        dx = (size - nw) // 2
        dy = (size - nh) // 2
        canvas[dy : dy + nh, dx : dx + nw] = resized
        return canvas, scale, dx, dy

    def _postprocess_yolo_output(
        self,
        output: np.ndarray,
        orig_w: int,
        orig_h: int,
        scale: float,
        dx: int,
        dy: int,
    ) -> list[Detection]:
        """Decode standard YOLOv8 [1, 4+C, N] or YOLOv5 [1, N, 5+C] ONNX tensors."""
        preds = np.squeeze(output)
        if preds.ndim != 2:
            return []

        # YOLOv8 outputs shape (4 + num_classes, num_anchors); transpose to (N, 4+C)
        expected_cols = {4 + len(self.classes), 5 + len(self.classes)}
        if preds.shape[1] not in expected_cols and preds.shape[0] in expected_cols:
            preds = preds.T

        num_cols = preds.shape[1]
        if num_cols < 6:
            return []

        has_obj_conf = num_cols == 5 + len(self.classes)
        boxes_xywh: list[list[int]] = []
        scores: list[float] = []
        class_ids: list[int] = []

        for row in preds:
            if has_obj_conf:
                obj_conf = float(row[4])
                if obj_conf < self.confidence_threshold:
                    continue
                cls_scores = row[5:]
                cls_id = int(np.argmax(cls_scores))
                conf = obj_conf * float(cls_scores[cls_id])
            else:
                cls_scores = row[4:]
                cls_id = int(np.argmax(cls_scores))
                conf = float(cls_scores[cls_id])

            if conf < self.confidence_threshold or cls_id >= len(self.classes):
                continue

            cx, cy, bw, bh = row[0], row[1], row[2], row[3]
            x1 = (cx - bw / 2.0 - dx) / scale
            y1 = (cy - bh / 2.0 - dy) / scale
            w_px = bw / scale
            h_px = bh / scale

            boxes_xywh.append([int(x1), int(y1), int(w_px), int(h_px)])
            scores.append(conf)
            class_ids.append(cls_id)

        if not boxes_xywh:
            return []

        indices = cv2.dnn.NMSBoxes(
            boxes_xywh,
            scores,
            self.confidence_threshold,
            self.nms_threshold,
        )
        if len(indices) == 0:
            return []

        detections: list[Detection] = []
        for idx in np.array(indices).flatten():
            x, y, bw, bh = boxes_xywh[idx]
            x1 = max(0.0, min(1.0, x / max(1, orig_w)))
            y1 = max(0.0, min(1.0, y / max(1, orig_h)))
            x2 = max(0.0, min(1.0, (x + bw) / max(1, orig_w)))
            y2 = max(0.0, min(1.0, (y + bh) / max(1, orig_h)))
            label = self.classes[class_ids[idx]]
            det = Detection(
                label=label,
                confidence=round(float(scores[idx]), 3),
                box=BoundingBox(x1=x1, y1=y1, x2=x2, y2=y2),
            )
            detections.append(self._enrich_spatial(det))

        detections.sort(key=lambda d: (d.distance_m, -d.confidence))
        return detections

    def _detect_onnx_cv2(self, frame: np.ndarray) -> list[Detection]:
        h, w = frame.shape[:2]
        padded, scale, dx, dy = self._letterbox(frame)
        blob = cv2.dnn.blobFromImage(
            padded,
            scalefactor=1.0 / 255.0,
            size=(self.input_size, self.input_size),
            swapRB=True,
            crop=False,
        )
        self._cv_net.setInput(blob)
        output = self._cv_net.forward()
        return self._postprocess_yolo_output(output, w, h, scale, dx, dy)

    def _detect_onnxruntime(self, frame: np.ndarray) -> list[Detection]:
        h, w = frame.shape[:2]
        padded, scale, dx, dy = self._letterbox(frame)
        rgb = cv2.cvtColor(padded, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
        chw = np.transpose(rgb, (2, 0, 1))[np.newaxis, ...]
        input_name = self._ort_session.get_inputs()[0].name
        output = self._ort_session.run(None, {input_name: chw})[0]
        return self._postprocess_yolo_output(output, w, h, scale, dx, dy)

    def _detect_ultralytics(self, frame: np.ndarray) -> list[Detection]:
        results = self._yolo_model.predict(
            frame,
            imgsz=self.input_size,
            conf=self.confidence_threshold,
            verbose=False,
        )
        detections: list[Detection] = []
        if not results:
            return detections
        res = results[0]
        h, w = frame.shape[:2]
        for box in res.boxes:
            cls_id = int(box.cls[0])
            conf = float(box.conf[0])
            x1, y1, x2, y2 = box.xyxy[0].tolist()
            label = res.names.get(cls_id, str(cls_id))
            det = Detection(
                label=label,
                confidence=round(conf, 3),
                box=BoundingBox(
                    x1=max(0.0, min(1.0, x1 / max(1, w))),
                    y1=max(0.0, min(1.0, y1 / max(1, h))),
                    x2=max(0.0, min(1.0, x2 / max(1, w))),
                    y2=max(0.0, min(1.0, y2 / max(1, h))),
                ),
            )
            detections.append(self._enrich_spatial(det))
        detections.sort(key=lambda d: (d.distance_m, -d.confidence))
        return detections

    @staticmethod
    def draw_detections(frame: np.ndarray, detections: list[Detection]) -> np.ndarray:
        """Render high-contrast bounding boxes and labels onto a BGR frame."""
        annotated = frame.copy()
        h, w = annotated.shape[:2]
        for det in detections:
            x1 = int(det.box.x1 * w)
            y1 = int(det.box.y1 * h)
            x2 = int(det.box.x2 * w)
            y2 = int(det.box.y2 * h)
            color = (0, 69, 255) if det.distance_band == "near" else (0, 230, 180)
            cv2.rectangle(annotated, (x1, y1), (x2, y2), color, 2)
            text = f"{det.label} {det.distance_m:.1f}m ({int(det.confidence * 100)}%)"
            cv2.rectangle(annotated, (x1, max(0, y1 - 24)), (min(w, x1 + 240), y1), color, -1)
            cv2.putText(
                annotated,
                text,
                (x1 + 4, max(16, y1 - 6)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.52,
                (10, 10, 10),
                2,
                cv2.LINE_AA,
            )
        return annotated
