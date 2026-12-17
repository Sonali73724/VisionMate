"""Threaded, low-latency, battery-aware camera capture manager."""

from __future__ import annotations

import logging
import sys
import threading
import time
from typing import Callable, Optional

import cv2
import numpy as np

from visionmate.core.platform_utils import is_android

logger = logging.getLogger(__name__)


class CameraManager:
    """Manages camera lifecycle in a daemon thread without blocking the UI thread.

    Uses single-slot latest-frame semantics so AI inference always inspects the
    freshest camera view instead of accumulating stale frames.
    """

    def __init__(
        self,
        camera_index: int = 0,
        target_width: int = 640,
        target_height: int = 480,
        capture_fps: float = 15.0,
    ) -> None:
        self.camera_index = camera_index
        self.target_width = target_width
        self.target_height = target_height
        self.capture_fps = max(1.0, float(capture_fps))
        self.mirror_horizontal: bool = False
        self.rotation_deg: int = 0

        self._cap: Optional[cv2.VideoCapture] = None
        self._android_cam = None
        self._android_preview_cb = None
        self._android_surface_tex = None
        self._thread: Optional[threading.Thread] = None
        self._running = False
        self._starting = False
        self._paused = False
        self._lock = threading.Lock()
        self._frame_event = threading.Event()
        self._latest_frame: Optional[np.ndarray] = None
        self._latest_timestamp: float = 0.0
        self._frame_count: int = 0
        self._error_message: str = ""

    @property
    def is_running(self) -> bool:
        return self._running

    @property
    def is_paused(self) -> bool:
        return self._paused

    @property
    def error_message(self) -> str:
        return self._error_message

    @property
    def frame_count(self) -> int:
        return self._frame_count

    def set_capture_fps(self, fps: float) -> None:
        """Dynamically adjust capture rate (e.g., for battery saver mode)."""
        self.capture_fps = max(1.0, min(30.0, float(fps)))

    def set_orientation(self, mirror_horizontal: bool = False, rotation_deg: int = 0) -> None:
        """Configure live frame mirroring and rotation so camera matches natural upright view."""
        self.mirror_horizontal = bool(mirror_horizontal)
        self.rotation_deg = rotation_deg if rotation_deg in (0, 90, 180, 270) else 0

    def _orient_frame(self, frame: np.ndarray) -> np.ndarray:
        if self.rotation_deg == 90:
            frame = cv2.rotate(frame, cv2.ROTATE_90_CLOCKWISE)
        elif self.rotation_deg == 180:
            frame = cv2.rotate(frame, cv2.ROTATE_180)
        elif self.rotation_deg == 270:
            frame = cv2.rotate(frame, cv2.ROTATE_90_COUNTERCLOCKWISE)
        if self.mirror_horizontal:
            frame = cv2.flip(frame, 1)
        return frame

    def start_async(self, on_ready: Optional[Callable[[bool], None]] = None) -> None:
        """Start camera capture on a background thread so the UI never freezes."""
        if self._running:
            self._paused = False
            if on_ready:
                on_ready(True)
            return
        if self._starting:
            return
        self._starting = True

        def _worker() -> None:
            try:
                ok = self.start()
                if on_ready:
                    on_ready(ok)
            finally:
                self._starting = False

        threading.Thread(target=_worker, name="VisionMateCameraInit", daemon=True).start()

    def start(self) -> bool:
        """Open camera device (Android Camera API or OpenCV) and start capture."""
        with self._lock:
            if self._running:
                self._paused = False
                return True
            self._error_message = ""

            if is_android() and self._start_android_camera():
                self._running = True
                self._paused = False
                return True

            cap = self._open_capture(self.camera_index)
            if cap is None or not cap.isOpened():
                self._error_message = (
                    f"Unable to open camera device {self.camera_index}. "
                    "Check camera permissions or hardware availability."
                )
                logger.warning(self._error_message)
                return False

            self._cap = cap
            self._running = True
            self._paused = False
            self._frame_event.clear()
            self._thread = threading.Thread(
                target=self._capture_loop,
                name="VisionMateCameraThread",
                daemon=True,
            )
            self._thread.start()
            return True

    def _start_android_camera(self) -> bool:
        """Open Android hardware.Camera with NV21 PreviewCallback via pyjnius."""
        try:
            from jnius import PythonJavaClass, autoclass, java_method  # type: ignore

            Camera = autoclass("android.hardware.Camera")
            SurfaceTexture = autoclass("android.graphics.SurfaceTexture")
            cam = Camera.open(self.camera_index)
            params = cam.getParameters()
            params.setPreviewSize(self.target_width, self.target_height)
            try:
                params.setFocusMode(params.FOCUS_MODE_CONTINUOUS_VIDEO)
            except Exception:
                pass
            cam.setParameters(params)
            preview_size = cam.getParameters().getPreviewSize()
            pw, ph = int(preview_size.width), int(preview_size.height)

            manager_ref = self

            class _PreviewCallback(PythonJavaClass):
                __javainterfaces__ = ["android/hardware/Camera$PreviewCallback"]
                __javacontext__ = "app"

                @java_method("([BLandroid/hardware/Camera;)V")
                def onPreviewFrame(self, data, _camera):
                    if not manager_ref._running or manager_ref._paused or data is None:
                        return
                    try:
                        nv21 = np.frombuffer(bytes(data), dtype=np.uint8).reshape((ph * 3 // 2, pw))
                        bgr = cv2.cvtColor(nv21, cv2.COLOR_YUV2BGR_NV21)
                        # Portrait Android rear camera frames are naturally 90° clockwise rotated
                        bgr = cv2.rotate(bgr, cv2.ROTATE_90_CLOCKWISE)
                        oriented = manager_ref._orient_frame(bgr)
                        with manager_ref._lock:
                            manager_ref._latest_frame = oriented
                            manager_ref._latest_timestamp = time.time()
                            manager_ref._frame_count += 1
                            manager_ref._frame_event.set()
                    except Exception:
                        pass

            surface_tex = SurfaceTexture(10)
            cb = _PreviewCallback()
            cam.setPreviewTexture(surface_tex)
            cam.setPreviewCallback(cb)
            cam.startPreview()

            self._android_cam = cam
            self._android_surface_tex = surface_tex
            self._android_preview_cb = cb
            return True
        except Exception as exc:
            logger.debug("Android native camera unavailable (%s); trying OpenCV.", exc)
            return False

    def _open_capture(self, index: int) -> Optional[cv2.VideoCapture]:
        try:
            cap = None
            if sys.platform.startswith("win") and hasattr(cv2, "CAP_DSHOW"):
                cap = cv2.VideoCapture(index, cv2.CAP_DSHOW)
            if cap is None or not cap.isOpened():
                cap = cv2.VideoCapture(index)
            if cap is not None and cap.isOpened():
                cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.target_width)
                cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.target_height)
                cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
            return cap
        except Exception as exc:
            logger.exception("Failed opening VideoCapture(%s): %s", index, exc)
            return None

    def _capture_loop(self) -> None:
        while self._running:
            if self._paused or self._cap is None:
                time.sleep(0.05)
                continue

            loop_start = time.monotonic()
            ok, frame = self._cap.read()
            if ok and frame is not None:
                oriented = self._orient_frame(frame)
                with self._lock:
                    self._latest_frame = oriented
                    self._latest_timestamp = time.time()
                    self._frame_count += 1
                    self._frame_event.set()
            else:
                time.sleep(0.03)

            interval = 1.0 / self.capture_fps
            elapsed = time.monotonic() - loop_start
            if elapsed < interval:
                time.sleep(interval - elapsed)

    def pause(self) -> None:
        """Temporarily pause frame reads to save battery while keeping stream warm."""
        self._paused = True

    def resume(self) -> None:
        self._paused = False

    def stop(self) -> None:
        """Stop capture thread and release camera hardware cleanly."""
        self._running = False
        thread = self._thread
        if thread is not None and thread.is_alive():
            thread.join(timeout=1.5)
        self._thread = None
        with self._lock:
            if self._android_cam is not None:
                try:
                    self._android_cam.setPreviewCallback(None)
                    self._android_cam.stopPreview()
                    self._android_cam.release()
                except Exception:
                    pass
                self._android_cam = None
                self._android_preview_cb = None
                self._android_surface_tex = None
            if self._cap is not None:
                try:
                    self._cap.release()
                except Exception:
                    pass
                self._cap = None

    def push_external_frame(self, frame: np.ndarray) -> None:
        """Inject a frame from camera4kivy, gallery image, or unit test."""
        if frame is None or not isinstance(frame, np.ndarray):
            return
        with self._lock:
            self._latest_frame = frame.copy()
            self._latest_timestamp = time.time()
            self._frame_count += 1
            self._frame_event.set()

    def get_latest_frame(self, copy: bool = True) -> tuple[Optional[np.ndarray], float]:
        """Return (BGR frame, unix_timestamp) or (None, 0.0) if unavailable."""
        with self._lock:
            if self._latest_frame is None:
                return None, 0.0
            frame = self._latest_frame.copy() if copy else self._latest_frame
            return frame, self._latest_timestamp

    def wait_for_frame(self, timeout_s: float = 2.5) -> Optional[np.ndarray]:
        """Start camera if needed and wait up to `timeout_s` on a worker thread for a frame."""
        frame, _ts = self.get_latest_frame()
        if frame is not None and not self._paused:
            return frame
        return self.wait_for_fresh_frame(timeout_s=timeout_s)

    def wait_for_fresh_frame(self, timeout_s: float = 3.0, warmup_frames: int = 2) -> Optional[np.ndarray]:
        """Ensure camera is ON and capture a fresh newly exposed frame."""
        was_running = self._running
        if not self._running:
            if not self.start():
                return None
        elif self._paused:
            self.resume()

        start_count = self._frame_count
        target_count = start_count + (warmup_frames if not was_running else 1)
        deadline = time.monotonic() + timeout_s

        while time.monotonic() < deadline:
            if self._frame_count >= target_count:
                frame, _ts = self.get_latest_frame()
                if frame is not None:
                    return frame
            self._frame_event.clear()
            remaining = max(0.05, deadline - time.monotonic())
            self._frame_event.wait(timeout=min(0.25, remaining))

        frame, _ts = self.get_latest_frame()
        return frame
