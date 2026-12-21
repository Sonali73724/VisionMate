"""Consent-based multi-face detection, enrollment, and known-contact naming engine."""

from __future__ import annotations

import json
import logging
import re
import threading
from pathlib import Path
from typing import Optional

import cv2
import numpy as np

from visionmate.ai.object_detector import classify_direction
from visionmate.ai.types import Detection, FaceAwarenessResult

logger = logging.getLogger(__name__)


class FaceAwarenessEngine:
    """Detects human presence, estimates count, and supports consent-only contact lookup.

    Privacy rule: Known-contact identification NEVER runs unless `consent_enabled`
    is explicitly True and the user has enrolled that person with consent.
    """

    _MAX_SAMPLES_PER_CONTACT = 6

    def __init__(self, consent_store_dir: Optional[Path | str] = None) -> None:
        self.consent_store_dir = Path(consent_store_dir) if consent_store_dir else None
        self._detect_lock = threading.Lock()
        self._face_cascade = self._load_cascade()
        self._yunet_detector = self._load_yunet()
        self._contacts: dict[str, list[np.ndarray]] = {}
        if self.consent_store_dir is not None:
            self._load_contacts()

    @staticmethod
    def _load_cascade():
        try:
            if not hasattr(cv2, "CascadeClassifier") or not hasattr(cv2, "data"):
                return None
            cascade_path = Path(cv2.data.haarcascades) / "haarcascade_frontalface_default.xml"
            clf = cv2.CascadeClassifier(str(cascade_path))
            return clf if not clf.empty() else None
        except Exception as exc:
            logger.debug("Haar face cascade unavailable: %s", exc)
            return None

    @staticmethod
    def _load_yunet():
        try:
            if not hasattr(cv2, "FaceDetectorYN"):
                return None
            from visionmate.core.platform_utils import get_asset_path

            model_path = get_asset_path("models", "face_detection_yunet.onnx")
            if not model_path.exists():
                return None
            return cv2.FaceDetectorYN.create(str(model_path), "", (320, 320), 0.55, 0.3, 5000)
        except Exception as exc:
            logger.debug("YuNet face detector unavailable: %s", exc)
            return None

    @staticmethod
    def _safe_filename(name: str) -> str:
        slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", name.strip()).strip("_")
        return slug or "contact"

    @staticmethod
    def _compute_face_embedding(face_bgr: np.ndarray) -> np.ndarray:
        """Compute illumination-normalized appearance + spatial gradient orientation vector."""
        gray = cv2.cvtColor(face_bgr, cv2.COLOR_BGR2GRAY) if face_bgr.ndim == 3 else face_bgr
        resized = cv2.resize(gray, (64, 64), interpolation=cv2.INTER_AREA)
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(4, 4))
        norm_img = cv2.GaussianBlur(clahe.apply(resized), (3, 3), 0)

        # Part A: zero-centered 16x16 intensity structure
        grid16 = cv2.resize(norm_img, (16, 16), interpolation=cv2.INTER_AREA).astype(np.float32).flatten()
        grid16 = grid16 - float(grid16.mean())
        g_norm = float(np.linalg.norm(grid16))
        if g_norm > 1e-6:
            grid16 = grid16 / g_norm

        # Part B: 4x4 cell x 8-bin gradient orientation histogram (captures eyes/nose/mouth shape)
        gx = cv2.Sobel(norm_img, cv2.CV_32F, 1, 0, ksize=3)
        gy = cv2.Sobel(norm_img, cv2.CV_32F, 0, 1, ksize=3)
        mag, ang = cv2.cartToPolar(gx, gy, angleInDegrees=True)
        bins = (np.floor((ang % 180.0) / 22.5).astype(np.int32)) % 8

        hog_cells: list[np.ndarray] = []
        cell_h, cell_w = 16, 16
        for r in range(4):
            for c in range(4):
                m_cell = mag[r * cell_h : (r + 1) * cell_h, c * cell_w : (c + 1) * cell_w]
                b_cell = bins[r * cell_h : (r + 1) * cell_h, c * cell_w : (c + 1) * cell_w]
                hist = np.bincount(b_cell.ravel(), weights=m_cell.ravel(), minlength=8).astype(np.float32)
                hog_cells.append(hist)
        hog_vec = np.concatenate(hog_cells)
        h_norm = float(np.linalg.norm(hog_vec))
        if h_norm > 1e-6:
            hog_vec = hog_vec / h_norm

        combined = np.concatenate([0.45 * grid16, 0.55 * hog_vec]).astype(np.float32)
        c_norm = float(np.linalg.norm(combined))
        return combined / c_norm if c_norm > 1e-6 else combined

    def _save_registry(self) -> None:
        if self.consent_store_dir is None:
            return
        self.consent_store_dir.mkdir(parents=True, exist_ok=True)
        meta_file = self.consent_store_dir / "consent_registry.json"
        registry = {}
        for name, samples in self._contacts.items():
            file_stem = self._safe_filename(name)
            np.save(str(self.consent_store_dir / f"{file_stem}.npy"), np.vstack(samples))
            registry[name] = {"consent_granted": True, "file": f"{file_stem}.npy", "samples": len(samples)}
        meta_file.write_text(json.dumps(registry, indent=2), encoding="utf-8")

    def enroll_contact(self, name: str, face_image: np.ndarray, consent_granted: bool) -> bool:
        """Enroll a known person (face crop or centered camera frame) when explicit consent is granted."""
        if not consent_granted or not name.strip() or face_image is None or face_image.size == 0:
            return False

        clean_name = name.strip()
        crop = face_image
        h, w = face_image.shape[:2]
        if min(h, w) > 120:
            boxes = self._detect_faces(face_image)
            if boxes:
                fx, fy, fw, fh = max(boxes, key=lambda b: b[2] * b[3])
                extracted = face_image[fy : fy + fh, fx : fx + fw]
                if extracted.size > 0:
                    crop = extracted

        emb = self._compute_face_embedding(crop)
        samples = self._contacts.setdefault(clean_name, [])
        # Avoid duplicate identical captures while allowing multi-angle updates
        if not any(float(np.dot(emb, existing)) > 0.992 for existing in samples):
            samples.append(emb)
            if len(samples) > self._MAX_SAMPLES_PER_CONTACT:
                samples.pop(0)

        self._save_registry()
        return True

    def _extract_person_head_boxes(
        self,
        frame: np.ndarray,
        detections: Optional[list[Detection]] = None,
    ) -> list[tuple[int, int, int, int]]:
        """Fallback head-region boxes when YOLO sees a person but YuNet misses an extreme angle."""
        if not detections or frame is None or frame.size == 0:
            return []
        h, w = frame.shape[:2]
        out: list[tuple[int, int, int, int]] = []
        for det in detections:
            if det.label != "person":
                continue
            x1 = max(0, int(det.bbox.x1 * w))
            y1 = max(0, int(det.bbox.y1 * h))
            x2 = min(w, int(det.bbox.x2 * w))
            y2 = min(h, int(det.bbox.y2 * h))
            pw, ph = x2 - x1, y2 - y1
            if pw < 24 or ph < 24:
                continue
            # First try zoomed YuNet inside the upper half of the person box
            upper_y2 = min(h, y1 + max(40, int(ph * 0.50)))
            upper_roi = frame[y1:upper_y2, x1:x2]
            if upper_roi.size > 0:
                sub_faces = self._detect_faces(upper_roi)
                if sub_faces:
                    for sfx, sfy, sfw, sfh in sub_faces:
                        out.append((x1 + sfx, y1 + sfy, sfw, sfh))
                    continue
            # Fallback to inner head crop from person box
            hx = max(0, x1 + int(pw * 0.22))
            hy = max(0, y1 + int(ph * 0.04))
            hw = max(24, min(w - hx, int(pw * 0.56)))
            hh = max(24, min(h - hy, int(ph * 0.34)))
            out.append((hx, hy, hw, hh))
        return out

    def enroll_from_camera_frame(
        self,
        names_input: str,
        frame: np.ndarray,
        consent_granted: bool,
        detections: Optional[list[Detection]] = None,
    ) -> tuple[bool, list[str], str]:
        """Detect visible face(s) in a camera frame and save one or multiple known contacts.

        Supports comma-separated names (e.g. 'Riya, Amit') mapped left-to-right across
        visible faces, or a single name saved for the closest/largest detected face.
        """
        if not consent_granted:
            return False, [], "Consent is required before saving any person's face."
        if frame is None or frame.size == 0:
            return False, [], "Camera frame unavailable. Wait a moment and try again."

        names = [part.strip() for part in (names_input or "").split(",") if part.strip()]
        if not names:
            return False, [], "Please enter at least one name first."

        boxes = sorted(self._detect_faces(frame), key=lambda b: b[0])
        if not boxes and detections:
            boxes = sorted(self._extract_person_head_boxes(frame, detections), key=lambda b: b[0])
        if not boxes:
            return (
                False,
                [],
                "No face detected clearly. Ask the person to face the camera in good light and try again.",
            )

        saved_names: list[str] = []
        if len(names) == 1:
            fx, fy, fw, fh = max(boxes, key=lambda b: b[2] * b[3])
            crop = frame[fy : fy + fh, fx : fx + fw]
            if crop.size > 0 and self.enroll_contact(names[0], crop, consent_granted=True):
                saved_names.append(names[0])
        else:
            for idx, clean_name in enumerate(names[: len(boxes)]):
                fx, fy, fw, fh = boxes[idx]
                crop = frame[fy : fy + fh, fx : fx + fw]
                if crop.size > 0 and self.enroll_contact(clean_name, crop, consent_granted=True):
                    saved_names.append(clean_name)

        if not saved_names:
            return False, [], "Could not extract face crop. Hold steady and try again."

        total = len(self._contacts)
        joined = ", ".join(saved_names)
        if len(names) > len(boxes):
            msg = (
                f"Saved {joined} ({len(saved_names)} detected face(s)). "
                f"Total saved contacts: {total}."
            )
        else:
            msg = f"Saved {joined}. When detected again, I will call them by name. Total saved: {total}."
        return True, saved_names, msg

    def delete_contact(self, name: str) -> bool:
        """Remove a single saved contact face profile."""
        clean = name.strip()
        if clean not in self._contacts:
            return False
        del self._contacts[clean]
        if self.consent_store_dir is not None and self.consent_store_dir.exists():
            npy_path = self.consent_store_dir / f"{self._safe_filename(clean)}.npy"
            npy_path.unlink(missing_ok=True)
            self._save_registry()
        return True

    def revoke_all_consent(self) -> None:
        """Immediately erase all enrolled face embeddings."""
        self._contacts.clear()
        if self.consent_store_dir is not None and self.consent_store_dir.exists():
            for file in self.consent_store_dir.glob("*.npy"):
                file.unlink(missing_ok=True)
            meta_file = self.consent_store_dir / "consent_registry.json"
            if meta_file.exists():
                meta_file.write_text("{}", encoding="utf-8")

    def list_enrolled_contacts(self) -> list[str]:
        return sorted(self._contacts.keys())

    @staticmethod
    def _read_registry(meta_file: Path) -> dict:
        if not meta_file.exists():
            return {}
        try:
            return json.loads(meta_file.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def _load_contacts(self) -> None:
        if self.consent_store_dir is None or not self.consent_store_dir.exists():
            return
        meta_file = self.consent_store_dir / "consent_registry.json"
        registry = self._read_registry(meta_file)
        for name, info in registry.items():
            if not info.get("consent_granted"):
                continue
            rel_file = info.get("file") or f"{name}.npy"
            npy_path = self.consent_store_dir / rel_file
            if not npy_path.exists():
                npy_path = self.consent_store_dir / f"{name}.npy"
            if npy_path.exists():
                try:
                    arr = np.load(str(npy_path))
                    if arr.ndim == 1:
                        # Legacy single-vector grayscale embedding from older builds
                        if arr.size == 384:
                            self._contacts[name] = [arr.astype(np.float32)]
                    elif arr.ndim == 2 and arr.shape[1] == 384:
                        self._contacts[name] = [row.astype(np.float32) for row in arr]
                except Exception:
                    pass

    def label_faces_in_frame(
        self,
        frame: np.ndarray,
        consent_enabled: bool = True,
    ) -> list[tuple[tuple[int, int, int, int], Optional[str], str]]:
        """Return [(bbox, matched_name_or_None, direction), ...] for live preview & naming."""
        boxes = sorted(self._detect_faces(frame), key=lambda b: b[0])
        if not boxes:
            return []
        _h, w = frame.shape[:2]
        labeled: list[tuple[tuple[int, int, int, int], Optional[str], str]] = []
        for fx, fy, fw, fh in boxes:
            cx = (fx + fw / 2.0) / max(1, w)
            direction = classify_direction(cx)
            matched_name: Optional[str] = None
            if consent_enabled and self._contacts:
                crop = frame[fy : fy + fh, fx : fx + fw]
                if crop.size > 0:
                    matched_name = self._match_contact(crop)
            labeled.append(((fx, fy, fw, fh), matched_name, direction))
        return labeled

    @staticmethod
    def draw_face_annotations(
        frame: np.ndarray,
        labeled_faces: list[tuple[tuple[int, int, int, int], Optional[str], str]],
    ) -> np.ndarray:
        """Overlay crisp bounding boxes and known names onto preview frames."""
        out = frame.copy()
        for (fx, fy, fw, fh), name, _direction in labeled_faces:
            color = (34, 197, 94) if name else (247, 85, 168)  # BGR: Safe Green or Neon Violet
            label = name if name else "Face (Unsaved)"
            cv2.rectangle(out, (fx, fy), (fx + fw, fy + fh), color, 2)
            y_txt = max(22, fy - 8)
            cv2.rectangle(out, (fx, y_txt - 20), (fx + max(110, len(label) * 11 + 12), y_txt + 4), color, -1)
            cv2.putText(out, label, (fx + 5, y_txt - 3), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (12, 12, 20), 2)
        return out

    def analyze(
        self,
        frame: np.ndarray,
        detections: list[Detection],
        consent_enabled: bool = False,
    ) -> FaceAwarenessResult:
        """Count visible people/faces, match known contacts by name, and describe locations."""
        person_dets = [d for d in detections if d.label == "person"]
        labeled_faces = self.label_faces_in_frame(frame, consent_enabled=consent_enabled)
        if not labeled_faces and person_dets and consent_enabled and self._contacts:
            fallback_boxes = self._extract_person_head_boxes(frame, person_dets)
            if fallback_boxes:
                _fh, fw = frame.shape[:2]
                for fx, fy, bw, bh in fallback_boxes:
                    crop = frame[fy : fy + bh, fx : fx + bw]
                    match_name = self._match_contact(crop) if crop.size > 0 else None
                    direction = classify_direction((fx + bw / 2.0) / max(1, fw))
                    labeled_faces.append(((fx, fy, bw, bh), match_name, direction))
        face_boxes = [box for box, _name, _dir in labeled_faces]

        person_count = max(len(person_dets), len(face_boxes))
        recognized: list[str] = []
        named_phrases: list[str] = []
        for _box, match_name, direction in labeled_faces:
            if match_name and match_name not in recognized:
                recognized.append(match_name)
                pos = "in front of you" if direction == "center" else f"on your {direction}"
                named_phrases.append(f"{match_name} is {pos}.")

        descriptions: list[str] = []
        if person_dets:
            for idx, p in enumerate(person_dets, start=1):
                pos = "in front of you" if p.direction == "center" else f"on your {p.direction}"
                descriptions.append(f"Person {idx} is {pos}, about {p.distance_m:.1f} meters away.")
        elif labeled_faces:
            for idx, (_box, _name, direction) in enumerate(labeled_faces, start=1):
                pos = "in front of you" if direction == "center" else f"on your {direction}"
                descriptions.append(f"Person {idx} facing toward you {pos}.")

        if person_count == 0:
            summary = "No people detected in front of the camera."
        elif recognized:
            noun = "person" if person_count == 1 else "people"
            summary = " ".join(named_phrases) + f" {person_count} {noun} detected."
            if len(recognized) < person_count:
                summary += f" Recognized known contact: {', '.join(recognized)}."
        else:
            noun = "person" if person_count == 1 else "people"
            summary = f"{person_count} {noun} detected. " + " ".join(descriptions[:3])

        return FaceAwarenessResult(
            person_count=person_count,
            face_count=len(face_boxes),
            recognized_names=recognized,
            descriptions=descriptions,
            consent_enabled=consent_enabled,
            spoken_summary=summary.strip(),
        )

    def _detect_faces(self, frame: np.ndarray) -> list[tuple[int, int, int, int]]:
        if frame is None or frame.size == 0:
            return []
        h, w = frame.shape[:2]
        if self._yunet_detector is not None and frame.ndim == 3:
            # Resize large camera frames to <= 640px for fast, reliable YuNet detection
            scale = 1.0
            det_img = frame
            if max(h, w) > 640:
                scale = 640.0 / max(h, w)
                det_img = cv2.resize(frame, (max(1, int(w * scale)), max(1, int(h * scale))), interpolation=cv2.INTER_AREA)
            dh, dw = det_img.shape[:2]
            with self._detect_lock:
                self._yunet_detector.setInputSize((dw, dh))
                _ok, faces = self._yunet_detector.detect(det_img)
            if faces is not None and len(faces) > 0:
                inv = 1.0 / scale
                clipped: list[tuple[int, int, int, int]] = []
                for f in faces:
                    fx = max(0, int(f[0] * inv))
                    fy = max(0, int(f[1] * inv))
                    fw = max(1, min(w - fx, int(f[2] * inv)))
                    fh = max(1, min(h - fy, int(f[3] * inv)))
                    clipped.append((fx, fy, fw, fh))
                return clipped
        if self._face_cascade is not None:
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY) if frame.ndim == 3 else frame
            faces = self._face_cascade.detectMultiScale(
                gray,
                scaleFactor=1.12,
                minNeighbors=4,
                minSize=(32, 32),
            )
            return [(int(x), int(y), int(w_box), int(h_box)) for (x, y, w_box, h_box) in faces]
        return []

    def _match_contact(self, face_crop: np.ndarray, threshold: float = 0.64) -> Optional[str]:
        emb = self._compute_face_embedding(face_crop)
        emb_flip = self._compute_face_embedding(cv2.flip(face_crop, 1))
        scores: list[tuple[float, str]] = []
        for name, samples in self._contacts.items():
            best_for_name = max(
                max(float(np.dot(emb, ref)), float(np.dot(emb_flip, ref)))
                for ref in samples
                if ref.shape == emb.shape
            )
            scores.append((best_for_name, name))
        if not scores:
            return None
        scores.sort(key=lambda item: item[0], reverse=True)
        best_sim, best_name = scores[0]
        if best_sim < threshold:
            return None
        if len(scores) > 1 and (best_sim - scores[1][0]) < 0.025 and best_sim < 0.80:
            return None
        return best_name
