"""OCR document & label reading engine with OpenCV preprocessing."""

from __future__ import annotations

import logging
import re
import shutil
import threading
from typing import Optional

import cv2
import numpy as np

from visionmate.ai.types import OCRResult
from visionmate.core.platform_utils import is_android, run_on_android_ui_thread

logger = logging.getLogger(__name__)


class OCREngine:
    """Extracts readable text from camera frames using EasyOCR or Tesseract."""

    def __init__(self, languages: tuple[str, ...] = ("en",), preferred_engine: str = "auto") -> None:
        self.languages = languages
        self.preferred_engine = preferred_engine
        self._easyocr_reader = None
        self._easyocr_lock = threading.Lock()
        self._preloading = False
        self._last_mlkit_error: str = ""

    def preload_async(self) -> None:
        """Warm up EasyOCR in background on desktop when Tesseract binary is absent."""
        if is_android() or self._easyocr_reader is not None or self._preloading:
            return
        if shutil.which("tesseract") is not None:
            return
        self._preloading = True

        def _warm() -> None:
            try:
                self._get_or_init_easyocr()
            finally:
                self._preloading = False

        threading.Thread(target=_warm, name="VisionMateOCRWarmup", daemon=True).start()

    def _get_or_init_easyocr(self):
        with self._easyocr_lock:
            if self._easyocr_reader is None:
                import easyocr  # type: ignore

                self._easyocr_reader = easyocr.Reader(list(self.languages), gpu=False, verbose=False)
            return self._easyocr_reader

    @staticmethod
    def preprocess_image(frame: np.ndarray) -> np.ndarray:
        """Enhance contrast, denoise, and sharpen text for medicine labels & pages."""
        if frame is None or frame.size == 0:
            return frame

        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY) if frame.ndim == 3 else frame.copy()

        h, w = gray.shape[:2]
        if max(h, w) < 900:
            scale = 900.0 / max(1, max(h, w))
            gray = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)

        clahe = cv2.createCLAHE(clipLimit=2.2, tileGridSize=(8, 8))
        enhanced = clahe.apply(gray)
        denoised = cv2.bilateralFilter(enhanced, 7, 50, 50)
        binary = cv2.adaptiveThreshold(
            denoised,
            255,
            cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
            cv2.THRESH_BINARY,
            21,
            9,
        )
        return binary

    def read_text(self, frame: np.ndarray, preprocess: bool = True) -> OCRResult:
        """Run OCR on the provided BGR/grayscale image and return structured text."""
        if frame is None or frame.size == 0:
            return OCRResult(
                text="",
                confidence=0.0,
                engine_used="none",
                line_count=0,
                warnings=["No camera image captured."],
            )

        if self.preferred_engine in ("tesseract", "easyocr", "mlkit"):
            engines = [self.preferred_engine]
        elif is_android():
            engines = ["mlkit", "tesseract", "easyocr"]
        elif shutil.which("tesseract") is not None:
            engines = ["tesseract", "easyocr"]
        else:
            # Skip redundant pytesseract failure when tesseract binary isn't installed on desktop
            engines = ["easyocr"]

        warnings: list[str] = []
        for engine in engines:
            if engine == "mlkit":
                res = self._run_android_mlkit(frame)
                if res is not None:
                    return res
                detail = f": {self._last_mlkit_error}" if self._last_mlkit_error else "."
                warnings.append(f"Android ML Kit OCR unavailable{detail}")
            elif engine == "tesseract":
                processed = self.preprocess_image(frame) if preprocess else frame
                res = self._run_tesseract(processed, frame)
                if res is not None:
                    return res
                warnings.append("Tesseract OCR binary or pytesseract unavailable.")
            elif engine == "easyocr":
                res = self._run_easyocr(frame)
                if res is not None:
                    return res
                warnings.append("EasyOCR unavailable.")

        if is_android():
            warnings.append("Ensure Tesseract tessdata or Android ML Kit OCR plugin is bundled.")

        return OCRResult(
            text="",
            confidence=0.0,
            engine_used="unavailable",
            line_count=0,
            warnings=warnings,
        )

    @staticmethod
    def _format_mlkit_error(exc: object) -> str:
        raw = str(exc or "").strip()
        lines = [ln.strip() for ln in raw.splitlines() if ln.strip()]
        if not lines:
            return "unknown ML Kit error"
        head = " | ".join(lines[:2])
        return (head[:157] + "...") if len(head) > 160 else head

    def _run_android_mlkit(self, frame: np.ndarray) -> Optional[OCRResult]:
        """Run Google ML Kit Text Recognition natively on Android via pyjnius on UI thread PathClassLoader."""
        if not is_android():
            return None
        self._last_mlkit_error = ""
        tmp_path = None
        holder: dict[str, object] = {}
        try:
            import os
            import tempfile
            import time
            from jnius import autoclass  # type: ignore

            # Upscale small frames so label/document text is crisp for ML Kit
            img = frame
            h, w = img.shape[:2]
            if max(h, w) < 1200:
                scale = 1200.0 / max(1, max(h, w))
                img = cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)

            fd, tmp_path = tempfile.mkstemp(prefix="vm_ocr_", suffix=".jpg")
            os.close(fd)
            if not cv2.imwrite(tmp_path, img, [int(cv2.IMWRITE_JPEG_QUALITY), 95]):
                self._last_mlkit_error = "cv2.imwrite failed"
                return None

            def _start_mlkit_task() -> None:
                # Resolving third-party Gradle classes (com.google.mlkit.*) requires APK PathClassLoader
                # on Android's UI/main thread rather than a background Python thread's BootClassLoader.
                BitmapFactory = autoclass("android.graphics.BitmapFactory")
                InputImage = autoclass("com.google.mlkit.vision.common.InputImage")
                TextRecognition = autoclass("com.google.mlkit.vision.text.TextRecognition")
                try:
                    TextRecognizerOptions = autoclass(
                        "com.google.mlkit.vision.text.latin.TextRecognizerOptions"
                    )
                    options = TextRecognizerOptions.DEFAULT_OPTIONS
                except Exception:
                    Builder = autoclass(
                        "com.google.mlkit.vision.text.latin.TextRecognizerOptions$Builder"
                    )
                    options = Builder().build()

                bitmap = BitmapFactory.decodeFile(tmp_path)
                if bitmap is None:
                    raise RuntimeError("BitmapFactory.decodeFile returned None")
                holder["bitmap"] = bitmap
                image = InputImage.fromBitmap(bitmap, 0)
                recognizer = TextRecognition.getClient(options)
                holder["recognizer"] = recognizer
                holder["task"] = recognizer.process(image)

            run_on_android_ui_thread(_start_mlkit_task, wait=True, timeout=10.0)
            task = holder.get("task")
            if task is None:
                self._last_mlkit_error = "ML Kit task did not start"
                return None

            def _poll_mlkit_task() -> tuple[bool, bool, str, str]:
                if not task.isComplete():
                    return (False, False, "", "")
                if not task.isSuccessful():
                    exc_obj = task.getException()
                    msg = exc_obj.getMessage() if exc_obj else "task failed"
                    return (True, False, "", str(msg or "task failed"))
                res_obj = task.getResult()
                txt = str(res_obj.getText() or "") if res_obj is not None else ""
                return (True, True, txt, "")

            deadline = time.monotonic() + 8.0
            finished = False
            succeeded = False
            extracted_raw = ""
            task_err = ""
            while time.monotonic() < deadline:
                finished, succeeded, extracted_raw, task_err = run_on_android_ui_thread(
                    _poll_mlkit_task, wait=True, timeout=4.0
                )
                if finished:
                    break
                time.sleep(0.05)

            if not finished:
                self._last_mlkit_error = "ML Kit timed out"
                return None
            if not succeeded:
                self._last_mlkit_error = self._format_mlkit_error(task_err)
                return None

            cleaned = self._clean_text(extracted_raw)
            return OCRResult(
                text=cleaned,
                confidence=0.88 if cleaned else 0.0,
                engine_used="mlkit",
                line_count=len([ln for ln in cleaned.splitlines() if ln.strip()]),
            )
        except Exception as exc:
            self._last_mlkit_error = self._format_mlkit_error(exc)
            logger.debug("Android ML Kit OCR failed: %s", exc)
            return None
        finally:
            bitmap = holder.get("bitmap")
            if bitmap is not None:
                try:
                    run_on_android_ui_thread(lambda: bitmap.recycle(), wait=False)
                except Exception:
                    pass
            if tmp_path:
                try:
                    os.unlink(tmp_path)
                except Exception:
                    pass

    def _run_tesseract(self, processed: np.ndarray, raw_frame: np.ndarray) -> Optional[OCRResult]:
        try:
            import pytesseract  # type: ignore

            data = pytesseract.image_to_data(
                processed,
                output_type=pytesseract.Output.DICT,
                config="--psm 6",
            )
            words = [w.strip() for w in data.get("text", []) if w and w.strip()]
            confs = [float(c) for c in data.get("conf", []) if str(c).lstrip("-").isdigit() and float(c) >= 0]

            if not words:
                text_raw = pytesseract.image_to_string(raw_frame, config="--psm 3")
                cleaned = self._clean_text(text_raw)
                return OCRResult(
                    text=cleaned,
                    confidence=0.70 if cleaned else 0.0,
                    engine_used="tesseract",
                    line_count=len([ln for ln in cleaned.splitlines() if ln.strip()]),
                )

            text = self._clean_text(" ".join(words))
            avg_conf = (sum(confs) / len(confs) / 100.0) if confs else 0.75
            return OCRResult(
                text=text,
                confidence=round(max(0.0, min(1.0, avg_conf)), 3),
                engine_used="tesseract",
                line_count=max(1, len(text.splitlines())) if text else 0,
            )
        except Exception as exc:
            logger.debug("Tesseract OCR failed: %s", exc)
            return None

    def _run_easyocr(self, frame: np.ndarray) -> Optional[OCRResult]:
        try:
            reader = self._get_or_init_easyocr()
            h, w = frame.shape[:2]
            if max(h, w) > 960:
                scale = 960.0 / max(h, w)
                frame = cv2.resize(frame, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)

            results = reader.readtext(frame)
            if not results:
                return OCRResult(text="", confidence=0.0, engine_used="easyocr", line_count=0)

            lines: list[str] = []
            confs: list[float] = []
            for _bbox, txt, conf in results:
                if txt and txt.strip():
                    lines.append(txt.strip())
                    confs.append(float(conf))

            cleaned = self._clean_text("\n".join(lines))
            avg_conf = (sum(confs) / len(confs)) if confs else 0.0
            return OCRResult(
                text=cleaned,
                confidence=round(avg_conf, 3),
                engine_used="easyocr",
                line_count=len(lines),
            )
        except Exception as exc:
            logger.debug("EasyOCR failed: %s", exc)
            return None

    @staticmethod
    def _clean_text(text: str) -> str:
        text = re.sub(r"[ \t]+", " ", text)
        text = re.sub(r"\n{3,}", "\n\n", text)
        return text.strip()
