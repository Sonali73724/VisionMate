"""Consent-based person and face awareness module."""

from __future__ import annotations

import json
import logging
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

    def __init__(self, consent_store_dir: Optional[Path | str] = None) -> None:
        self.consent_store_dir = Path(consent_store_dir) if consent_store_dir else None
        self._face_cascade = self._load_cascade()
        self._yunet_detector = self._load_yunet()
        self._contacts: dict[str, np.ndarray] = {}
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
            return cv2.FaceDetectorYN.create(str(model_path), "", (320, 320), 0.75, 0.3, 5000)
        except Exception as exc:
            logger.debug("YuNet face detector unavailable: %s", exc)
            return None

    @staticmethod
    def _compute_face_embedding(face_bgr: np.ndarray) -> np.ndarray:
        """Compute a lightweight normalized grayscale + LBP-style histogram vector."""
        gray = cv2.cvtColor(face_bgr, cv2.COLOR_BGR2GRAY) if face_bgr.ndim == 3 else face_bgr
        resized = cv2.resize(gray, (64, 64), interpolation=cv2.INTER_AREA)
        eq = cv2.equalizeHist(resized).astype(np.float32) / 255.0
        vec = eq.flatten()
        norm = float(np.linalg.norm(vec))
        return vec / norm if norm > 1e-6 else vec

    def enroll_contact(self, name: str, face_image: np.ndarray, consent_granted: bool) -> bool:
        """Enroll a known person only when explicit consent is granted."""
        if not consent_granted or not name.strip() or face_image is None or face_image.size == 0:
            return False

        clean_name = name.strip()
        emb = self._compute_face_embedding(face_image)
        self._contacts[clean_name] = emb

        if self.consent_store_dir is not None:
            self.consent_store_dir.mkdir(parents=True, exist_ok=True)
            np.save(str(self.consent_store_dir / f"{clean_name}.npy"), emb)
            meta_file = self.consent_store_dir / "consent_registry.json"
            registry = self._read_registry(meta_file)
            registry[clean_name] = {"consent_granted": True}
            meta_file.write_text(json.dumps(registry, indent=2), encoding="utf-8")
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
            npy_path = self.consent_store_dir / f"{name}.npy"
            if npy_path.exists():
                try:
                    self._contacts[name] = np.load(str(npy_path))
                except Exception:
                    pass

    def analyze(
        self,
        frame: np.ndarray,
        detections: list[Detection],
        consent_enabled: bool = False,
    ) -> FaceAwarenessResult:
        """Count visible people/faces and provide non-sensitive descriptions."""
        person_dets = [d for d in detections if d.label == "person"]
        face_boxes = self._detect_faces(frame)

        person_count = max(len(person_dets), len(face_boxes))
        descriptions: list[str] = []

        if person_dets:
            for idx, p in enumerate(person_dets, start=1):
                pos = "in front of you" if p.direction == "center" else f"on your {p.direction}"
                descriptions.append(f"Person {idx} is {pos}, about {p.distance_m:.1f} meters away.")
        elif face_boxes:
            h, w = frame.shape[:2]
            for idx, (fx, fy, fw, fh) in enumerate(face_boxes, start=1):
                cx = (fx + fw / 2.0) / max(1, w)
                direction = classify_direction(cx)
                pos = "in front of you" if direction == "center" else f"on your {direction}"
                descriptions.append(f"Person {idx} facing toward you {pos}.")

        recognized: list[str] = []
        if consent_enabled and self._contacts and face_boxes:
            for (fx, fy, fw, fh) in face_boxes:
                crop = frame[fy : fy + fh, fx : fx + fw]
                if crop.size == 0:
                    continue
                match_name = self._match_contact(crop)
                if match_name and match_name not in recognized:
                    recognized.append(match_name)

        if person_count == 0:
            summary = "No people detected in front of the camera."
        else:
            noun = "person" if person_count == 1 else "people"
            summary = f"{person_count} {noun} detected. " + " ".join(descriptions[:3])
            if recognized:
                summary += f" Recognized known contact: {', '.join(recognized)}."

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
        if self._yunet_detector is not None and frame.ndim == 3:
            h, w = frame.shape[:2]
            self._yunet_detector.setInputSize((w, h))
            _ok, faces = self._yunet_detector.detect(frame)
            if faces is not None:
                return [(int(f[0]), int(f[1]), int(f[2]), int(f[3])) for f in faces]
        if self._face_cascade is not None:
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY) if frame.ndim == 3 else frame
            faces = self._face_cascade.detectMultiScale(
                gray,
                scaleFactor=1.15,
                minNeighbors=5,
                minSize=(36, 36),
            )
            return [(int(x), int(y), int(w), int(h)) for (x, y, w, h) in faces]
        return []

    def _match_contact(self, face_crop: np.ndarray, threshold: float = 0.88) -> Optional[str]:
        emb = self._compute_face_embedding(face_crop)
        best_name: Optional[str] = None
        best_sim = 0.0
        for name, ref in self._contacts.items():
            sim = float(np.dot(emb, ref))
            if sim > best_sim:
                best_sim = sim
                best_name = name
        return best_name if best_sim >= threshold else None
