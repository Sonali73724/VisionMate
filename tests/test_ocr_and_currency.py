"""Tests for OCREngine preprocessing and CurrencyRecognizer confidence gating."""

from __future__ import annotations

import cv2
import numpy as np

from visionmate.ai.currency_recognizer import CurrencyRecognizer
from visionmate.ai.ocr_engine import OCREngine


def test_ocr_preprocess_outputs_binary_image(sample_bgr_frame) -> None:
    processed = OCREngine.preprocess_image(sample_bgr_frame)
    assert processed.ndim == 2
    assert processed.shape[0] >= 480
    assert set(np.unique(processed)).issubset({0, 255})


def test_currency_rejects_dark_and_matches_enrolled_template(tmp_path) -> None:
    rec = CurrencyRecognizer(templates_dir=tmp_path / "templates", confidence_threshold=0.60)

    dark = np.zeros((240, 400, 3), dtype=np.uint8)
    dark_res = rec.recognize(dark, preferred_currency="USD")
    assert not dark_res.is_confident
    assert "dark" in dark_res.spoken_message.lower()

    # Build a distinctive textured banknote image and enroll it
    rng = np.random.default_rng(7)
    note = rng.integers(80, 230, size=(240, 480, 3), dtype=np.uint8)
    cv2.putText(note, "100", (140, 140), cv2.FONT_HERSHEY_SIMPLEX, 3.0, (20, 40, 20), 6)

    assert rec.enroll_template("USD", "100", note)
    res = rec.recognize(note, preferred_currency="USD")
    assert res.is_confident
    assert res.currency_code == "USD"
    assert res.denomination == "100"


def test_currency_extracts_symbol_attached_ocr_and_auto_detects_inr(tmp_path) -> None:
    from types import SimpleNamespace

    class _FakeOCR:
        def read_text(self, _frame, preprocess: bool = False):
            return SimpleNamespace(text="RESERVE BANK OF INDIA ₹500 500", confidence=0.58)

    rec = CurrencyRecognizer(templates_dir=tmp_path / "templates", ocr_engine=_FakeOCR())
    bright_frame = np.full((240, 400, 3), 160, dtype=np.uint8)
    # Even when preferred_currency defaults to USD, "RESERVE BANK OF INDIA ₹500" detects 500 INR
    res = rec.recognize(bright_frame, preferred_currency="USD")
    assert res.is_confident is True
    assert res.currency_code == "INR"
    assert res.denomination == "500"
    assert "500 INR" in res.spoken_message
