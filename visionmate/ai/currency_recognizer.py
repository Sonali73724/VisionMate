"""Confidence-aware currency note recognition for USD, INR, EUR, and GBP."""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import cv2
import numpy as np

from visionmate.ai.types import CurrencyResult
from visionmate.core.platform_utils import get_asset_path

logger = logging.getLogger(__name__)


@dataclass
class CurrencyProfile:
    currency_code: str
    denomination: str
    hue_range: tuple[int, int]  # OpenCV HSV Hue [0..179]
    min_saturation: int
    spoken_label: str


DEFAULT_PROFILES: tuple[CurrencyProfile, ...] = (
    # INR Notes (distinctive colors)
    CurrencyProfile("INR", "10", (8, 22), 50, "10 Indian Rupees"),
    CurrencyProfile("INR", "20", (23, 42), 50, "20 Indian Rupees"),
    CurrencyProfile("INR", "50", (82, 104), 55, "50 Indian Rupees"),
    CurrencyProfile("INR", "100", (122, 158), 35, "100 Indian Rupees"),
    CurrencyProfile("INR", "200", (14, 26), 85, "200 Indian Rupees"),
    CurrencyProfile("INR", "500", (35, 78), 15, "500 Indian Rupees"),
    # EUR Notes
    CurrencyProfile("EUR", "5", (85, 110), 20, "5 Euros"),
    CurrencyProfile("EUR", "10", (0, 12), 50, "10 Euros"),
    CurrencyProfile("EUR", "20", (98, 122), 55, "20 Euros"),
    CurrencyProfile("EUR", "50", (12, 24), 70, "50 Euros"),
    CurrencyProfile("EUR", "100", (42, 75), 55, "100 Euros"),
    # USD Notes
    CurrencyProfile("USD", "1", (38, 72), 18, "1 US Dollar"),
    CurrencyProfile("USD", "5", (38, 72), 20, "5 US Dollars"),
    CurrencyProfile("USD", "10", (20, 42), 25, "10 US Dollars"),
    CurrencyProfile("USD", "20", (42, 76), 24, "20 US Dollars"),
    CurrencyProfile("USD", "50", (155, 178), 18, "50 US Dollars"),
    CurrencyProfile("USD", "100", (85, 110), 22, "100 US Dollars"),
)

VALID_DENOMS_BY_CURRENCY: dict[str, tuple[str, ...]] = {
    "INR": ("2000", "500", "200", "100", "50", "20", "10", "5", "2", "1"),
    "USD": ("100", "50", "20", "10", "5", "2", "1"),
    "EUR": ("500", "200", "100", "50", "20", "10", "5"),
    "GBP": ("50", "20", "10", "5"),
}


class CurrencyRecognizer:
    """Identifies banknotes using enrolled ORB templates, OCR numerals/keywords, and HSV color."""

    def __init__(
        self,
        templates_dir: Optional[Path | str] = None,
        confidence_threshold: float = 0.60,
        ocr_engine=None,
    ) -> None:
        self.templates_dir = Path(templates_dir) if templates_dir else get_asset_path("currency_templates")
        self.confidence_threshold = confidence_threshold
        self.ocr_engine = ocr_engine
        self._orb = cv2.ORB_create(nfeatures=500)
        self._bf = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True)
        self._templates: list[tuple[str, str, np.ndarray]] = []
        self._load_templates()

    def _load_templates(self) -> None:
        self._templates.clear()
        if not self.templates_dir.exists():
            return
        meta_path = self.templates_dir / "index.json"
        if not meta_path.exists():
            return
        try:
            items = json.loads(meta_path.read_text(encoding="utf-8"))
            for entry in items:
                img_path = self.templates_dir / entry["file"]
                if not img_path.exists():
                    continue
                img = cv2.imread(str(img_path), cv2.IMREAD_GRAYSCALE)
                if img is None:
                    continue
                _kp, des = self._orb.detectAndCompute(img, None)
                if des is not None:
                    self._templates.append((entry["currency"], entry["denomination"], des))
        except Exception as exc:
            logger.debug("Could not load currency templates: %s", exc)

    def enroll_template(self, currency_code: str, denomination: str, frame: np.ndarray) -> bool:
        """Save a reference banknote template locally for accurate offline ORB matching."""
        if frame is None or frame.size == 0:
            return False
        self.templates_dir.mkdir(parents=True, exist_ok=True)
        filename = f"{currency_code.upper()}_{denomination}.png"
        cv2.imwrite(str(self.templates_dir / filename), frame)

        meta_path = self.templates_dir / "index.json"
        entries: list[dict[str, str]] = []
        if meta_path.exists():
            try:
                entries = json.loads(meta_path.read_text(encoding="utf-8"))
            except Exception:
                entries = []
        entries = [e for e in entries if e.get("file") != filename]
        entries.append(
            {
                "currency": currency_code.upper(),
                "denomination": str(denomination),
                "file": filename,
            }
        )
        meta_path.write_text(json.dumps(entries, indent=2), encoding="utf-8")
        self._load_templates()
        return True

    def recognize(self, frame: np.ndarray, preferred_currency: str = "USD") -> CurrencyResult:
        """Recognize currency note denomination and ask for rescan if confidence is low."""
        if frame is None or frame.size == 0:
            return CurrencyResult(
                currency_code=preferred_currency,
                denomination="unknown",
                confidence=0.0,
                is_confident=False,
                spoken_message="No camera image captured. Hold the note steady and scan again.",
            )

        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY) if frame.ndim == 3 else frame
        blur_score = float(cv2.Laplacian(gray, cv2.CV_64F).var())
        brightness = float(np.mean(gray))
        if brightness < 25.0:
            return CurrencyResult(
                currency_code=preferred_currency,
                denomination="unknown",
                confidence=0.15,
                is_confident=False,
                spoken_message="Lighting is too dark to verify currency. Move to brighter light and scan again.",
            )

        # 1. Try ORB keypoint matching against enrolled templates
        orb_result = self._match_orb_templates(gray)
        if orb_result is not None and orb_result.confidence >= self.confidence_threshold:
            return orb_result

        # 2. Try OCR numeral + currency keyword detection (raw + contrast-enhanced crop)
        ocr_code, ocr_denom, ocr_conf, has_currency_kw = self._extract_ocr_denomination(frame, preferred_currency)
        active_code = ocr_code or preferred_currency

        # 3. Dominant HSV color profile verification
        color_denom, color_conf = self._match_color_profile(frame, active_code)

        if ocr_denom and color_denom == ocr_denom:
            combined_conf = min(0.96, 0.56 + 0.25 * ocr_conf + 0.20 * color_conf)
            return CurrencyResult(
                currency_code=active_code,
                denomination=ocr_denom,
                confidence=round(combined_conf, 3),
                is_confident=True,
                spoken_message=f"Detected {ocr_denom} {active_code} note with {int(combined_conf * 100)} percent confidence.",
            )

        if ocr_denom and (has_currency_kw or ocr_conf >= 0.45):
            boosted = min(0.95, ocr_conf + (0.15 if has_currency_kw else 0.12))
            if boosted >= self.confidence_threshold:
                return CurrencyResult(
                    currency_code=active_code,
                    denomination=ocr_denom,
                    confidence=round(boosted, 3),
                    is_confident=True,
                    spoken_message=f"Detected {ocr_denom} {active_code} note.",
                )

        best_denom = orb_result.denomination if orb_result else (ocr_denom or color_denom or "unknown")
        best_conf = max(
            orb_result.confidence if orb_result else 0.0,
            ocr_conf if ocr_denom else 0.0,
            color_conf * 0.80,
        )
        if blur_score < 15.0:
            best_conf *= 0.75

        is_confident = best_conf >= self.confidence_threshold and best_denom != "unknown"
        if is_confident:
            msg = f"Detected {best_denom} {active_code} note."
        else:
            msg = (
                "I am not certain about this currency note. "
                "Please hold the note flat in good lighting and scan again."
            )

        return CurrencyResult(
            currency_code=active_code,
            denomination=best_denom,
            confidence=round(float(best_conf), 3),
            is_confident=is_confident,
            spoken_message=msg,
        )

    def _match_orb_templates(self, gray: np.ndarray) -> Optional[CurrencyResult]:
        if not self._templates:
            return None
        _kp, des = self._orb.detectAndCompute(gray, None)
        if des is None or len(des) < 8:
            return None

        best_score = 0.0
        best_match: tuple[str, str] | None = None
        for code, denom, t_des in self._templates:
            matches = self._bf.match(t_des, des)
            good = [m for m in matches if m.distance < 48]
            score = len(good) / max(20.0, float(min(len(t_des), len(des))))
            if score > best_score:
                best_score = score
                best_match = (code, denom)

        if best_match is None:
            return None
        conf = min(0.98, best_score * 1.4)
        code, denom = best_match
        return CurrencyResult(
            currency_code=code,
            denomination=denom,
            confidence=round(conf, 3),
            is_confident=conf >= self.confidence_threshold,
            spoken_message=(
                f"Detected {denom} {code} note."
                if conf >= self.confidence_threshold
                else "Currency match uncertain. Please hold the note steady and scan again."
            ),
        )

    def _extract_ocr_denomination(
        self,
        frame: np.ndarray,
        preferred_currency: str,
    ) -> tuple[str | None, str | None, float, bool]:
        if self.ocr_engine is None:
            return None, None, 0.0, False

        candidates = [frame]
        # Add CLAHE contrast-boosted crop for banknotes with low-contrast ink
        if frame.ndim == 3:
            lab = cv2.cvtColor(frame, cv2.COLOR_BGR2LAB)
            l_ch, a_ch, b_ch = cv2.split(lab)
            l_eq = cv2.createCLAHE(clipLimit=2.5, tileGridSize=(8, 8)).apply(l_ch)
            enhanced = cv2.cvtColor(cv2.merge((l_eq, a_ch, b_ch)), cv2.COLOR_LAB2BGR)
            candidates.append(enhanced)

        best_code: str | None = None
        best_denom: str | None = None
        best_conf = 0.0
        has_kw = False

        for img in candidates:
            res = self.ocr_engine.read_text(img, preprocess=False)
            if not res.text:
                continue
            detected_code, kw_hit = self._detect_currency_code_from_text(res.text)
            has_kw = has_kw or kw_hit
            check_code = detected_code or preferred_currency
            denom = self._find_denomination_in_text(res.text, check_code)
            if denom:
                best_code = detected_code or best_code
                best_denom = denom
                best_conf = max(best_conf, float(res.confidence))
                if kw_hit or best_conf >= 0.50:
                    break

        return best_code, best_denom, best_conf, has_kw

    @staticmethod
    def _detect_currency_code_from_text(text: str) -> tuple[str | None, bool]:
        low = text.lower()
        if any(k in low for k in ("reserve bank", "india", "rupee", "rupees", "₹", "inr", "bhartiya")):
            return "INR", True
        if any(k in low for k in ("federal reserve", "united states", "dollar", "dollars", "$", "usd")):
            return "USD", True
        if any(k in low for k in ("euro", "ecb", "€", "eur")):
            return "EUR", True
        if any(k in low for k in ("bank of england", "pound", "sterling", "£", "gbp")):
            return "GBP", True
        return None, False

    @staticmethod
    def _find_denomination_in_text(text: str, currency_code: str) -> str | None:
        valid_denoms = VALID_DENOMS_BY_CURRENCY.get(
            currency_code.upper(),
            ("2000", "500", "200", "100", "50", "20", "10", "5", "2", "1"),
        )
        # Extract numeric runs even when attached to symbols like "₹500", "$20", "Rs.100", "500/-"
        numbers = re.findall(r"\d+", text)
        counts: dict[str, int] = {}
        for num in numbers:
            if num in valid_denoms:
                counts[num] = counts.get(num, 0) + 1
        if not counts:
            return None
        # Prefer denomination seen most often (e.g. printed in corners), tie-break by larger face value
        return max(counts.keys(), key=lambda d: (counts[d], int(d)))

    def _match_color_profile(self, frame: np.ndarray, currency_code: str) -> tuple[str | None, float]:
        if frame.ndim != 3:
            return None, 0.0
        h, w = frame.shape[:2]
        crop = frame[int(h * 0.2) : int(h * 0.8), int(w * 0.2) : int(w * 0.8)]
        hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)

        # Focus on saturated banknote pixels so neutral desk/wall backgrounds don't skew hue
        sat_mask = hsv[:, :, 1] >= 25
        if np.any(sat_mask):
            mean_h = float(np.median(hsv[:, :, 0][sat_mask]))
            mean_s = float(np.median(hsv[:, :, 1][sat_mask]))
        else:
            mean_h = float(np.median(hsv[:, :, 0]))
            mean_s = float(np.median(hsv[:, :, 1]))

        candidates = [p for p in DEFAULT_PROFILES if p.currency_code == currency_code.upper()]
        if not candidates:
            return None, 0.0

        best_denom: str | None = None
        best_score = 0.0
        for prof in candidates:
            h_lo, h_hi = prof.hue_range
            if h_lo <= mean_h <= h_hi and mean_s >= prof.min_saturation:
                center = (h_lo + h_hi) / 2.0
                span = max(1.0, (h_hi - h_lo) / 2.0)
                hue_fit = max(0.0, 1.0 - abs(mean_h - center) / (span * 1.3))
                score = 0.50 + 0.35 * hue_fit
                if score > best_score:
                    best_score = score
                    best_denom = prof.denomination

        return best_denom, round(best_score, 3)
