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
        self._android_gl_tex_id: Optional[int] = None
        self._thread: Optional[threading.Thread] = None
        self._running = False
        self._starting = False
        self._paused = False
        self._lock = threading.Lock()
        self._init_lock = threading.Lock()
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

    def get_camera_count(self) -> int:
        """Return number of cameras available on the device (at least 1)."""
        if is_android():
            try:
                from jnius import autoclass  # type: ignore

                Camera = autoclass("android.hardware.Camera")
                return max(1, int(Camera.getNumberOfCameras()))
            except Exception:
                return 2
        return 2

    def switch_camera(self, camera_index: int | None = None) -> int:
        """Switch between Back (0) and Front (1) cameras safely without blocking UI."""
        count = max(2, self.get_camera_count())
        new_idx = (0 if self.camera_index != 0 else 1) if camera_index is None else int(camera_index) % count
        if new_idx == self.camera_index and self._running:
            return self.camera_index

        was_running = self._running
        was_paused = self._paused
        self.stop()
        with self._lock:
            self._latest_frame = None
            self._latest_timestamp = 0.0
        self.camera_index = new_idx
        self._error_message = ""
        if was_running and not was_paused:
            self.start_async()
        return self.camera_index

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
        """Open camera device (Android CoreCamera or OpenCV) without holding frame lock during GL init."""
        with self._init_lock:
            if self._running:
                self._paused = False
                return True
            self._error_message = ""

            if is_android():
                return self._start_android_camera()

            cap = self._open_capture(self.camera_index)
            if cap is None or not cap.isOpened():
                self._error_message = (
                    f"Unable to open camera device {self.camera_index}. "
                    "Check camera permissions or hardware availability."
                )
                logger.warning(self._error_message)
                return False

            with self._lock:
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
        """Open Android camera safely via Kivy's CoreCamera (GL_TEXTURE_EXTERNAL_OES + double buffer)."""
        try:
            try:
                from android.permissions import Permission, check_permission  # type: ignore

                if not check_permission(Permission.CAMERA):
                    from kivy.clock import Clock  # type: ignore
                    from visionmate.core.platform_utils import request_android_permissions

                    self._error_message = "Camera permission is required. Please allow camera access."
                    Clock.schedule_once(lambda _dt: request_android_permissions(), 0)
                    return False
            except Exception:
                pass

            from kivy.clock import Clock  # type: ignore
            from kivy.core.camera import Camera as CoreCamera  # type: ignore

            done = threading.Event()
            cam_holder: dict[str, object] = {}

            def _init_on_gl_thread(_dt: float) -> None:
                try:
                    for res in ((self.target_width, self.target_height), (1280, 720), (320, 240)):
                        try:
                            core_cam = CoreCamera(index=self.camera_index, resolution=res, stopped=False)
                            cam_holder["cam"] = core_cam
                            cam_holder["res"] = res
                            break
                        except Exception as inner_exc:
                            cam_holder["err"] = str(inner_exc)
                except Exception as exc:
                    cam_holder["err"] = str(exc)
                finally:
                    done.set()

            if threading.current_thread() is threading.main_thread():
                _init_on_gl_thread(0.0)
            else:
                Clock.schedule_once(_init_on_gl_thread, 0)
                done.wait(timeout=6.0)
            if "cam" not in cam_holder:
                err_detail = cam_holder.get("err", "timed out initializing Android camera")
                self._error_message = f"Unable to start Android camera: {err_detail}"
                logger.warning(self._error_message)
                return False

            with self._lock:
                self._android_cam = cam_holder["cam"]
                self._running = True
                self._paused = False
                self._frame_event.clear()
            pw, ph = cam_holder["res"]  # type: ignore[misc]
            cw_deg, is_front = self._query_android_sensor_info(self.camera_index)
            self._thread = threading.Thread(
                target=self._android_capture_loop,
                args=(int(pw), int(ph), int(self.camera_index), int(cw_deg), bool(is_front)),
                name="VisionMateAndroidCamThread",
                daemon=True,
            )
            self._thread.start()
            return True
        except Exception as exc:
            self._error_message = f"Unable to start Android camera: {exc}"
            logger.debug("Android native camera unavailable (%s).", exc)
            return False

    @staticmethod
    def _query_android_sensor_info(cam_idx: int) -> tuple[int, bool]:
        """Return (cw_deg, is_front) from Android CameraInfo + Display rotation."""
        fallback_front = int(cam_idx) == 1
        fallback_cw = 270 if fallback_front else 90
        try:
            from jnius import autoclass  # type: ignore

            Camera = autoclass("android.hardware.Camera")
            CameraInfo = autoclass("android.hardware.Camera$CameraInfo")
            info = CameraInfo()
            Camera.getCameraInfo(int(cam_idx), info)
            disp_deg = 0
            try:
                PythonActivity = autoclass("org.kivy.android.PythonActivity")
                Surface = autoclass("android.view.Surface")
                act = PythonActivity.mActivity
                if act is not None:
                    rot = int(act.getWindowManager().getDefaultDisplay().getRotation())
                    disp_deg = {
                        int(Surface.ROTATION_0): 0,
                        int(Surface.ROTATION_90): 90,
                        int(Surface.ROTATION_180): 180,
                        int(Surface.ROTATION_270): 270,
                    }.get(rot, 0)
            except Exception:
                disp_deg = 0
            is_front = int(info.facing) == int(CameraInfo.CAMERA_FACING_FRONT)
            if is_front:
                cw_deg = (int(info.orientation) + disp_deg) % 360
            else:
                cw_deg = (int(info.orientation) - disp_deg + 360) % 360
            return (cw_deg if cw_deg in (0, 90, 180, 270) else fallback_cw), is_front
        except Exception:
            return fallback_cw, fallback_front

    def _android_capture_loop(
        self,
        pw: int,
        ph: int,
        cam_idx: int = 0,
        cw_deg: int | None = None,
        is_front: bool | None = None,
    ) -> None:
        if is_front is None:
            is_front = cam_idx == 1
        if cw_deg not in (0, 90, 180, 270):
            cw_deg = 270 if is_front else 90
        while self._running:
            if self._paused or self._android_cam is None:
                time.sleep(0.05)
                continue

            loop_start = time.monotonic()
            try:
                buf = self._android_cam.grab_frame()
                if buf:
                    if isinstance(buf, (bytes, bytearray, memoryview)):
                        nv21_raw = np.frombuffer(buf, dtype=np.uint8)
                    elif hasattr(buf, "tostring"):
                        nv21_raw = np.frombuffer(buf.tostring(), dtype=np.uint8)
                    else:
                        nv21_raw = np.asarray(buf, dtype=np.int8).view(np.uint8)

                    expected = pw * ph * 3 // 2
                    if nv21_raw.size >= expected:
                        nv21 = nv21_raw[:expected].reshape((ph + ph // 2, pw))
                        bgr = cv2.cvtColor(nv21, cv2.COLOR_YUV2BGR_NV21)
                        # Rotate raw sensor NV21 clockwise to natural upright orientation,
                        # and mirror front-facing selfie stream horizontally like standard Android preview.
                        if cw_deg == 90:
                            bgr = cv2.rotate(bgr, cv2.ROTATE_90_CLOCKWISE)
                        elif cw_deg == 180:
                            bgr = cv2.rotate(bgr, cv2.ROTATE_180)
                        elif cw_deg == 270:
                            bgr = cv2.rotate(bgr, cv2.ROTATE_90_COUNTERCLOCKWISE)
                        if is_front:
                            bgr = cv2.flip(bgr, 1)
                        oriented = self._orient_frame(bgr)
                        with self._lock:
                            self._latest_frame = oriented
                            self._latest_timestamp = time.time()
                            self._frame_count += 1
                            self._frame_event.set()
            except Exception as frame_exc:
                logger.debug("Android grab_frame error: %s", frame_exc)
                time.sleep(0.05)

            interval = 1.0 / self.capture_fps
            elapsed = time.monotonic() - loop_start
            if elapsed < interval:
                time.sleep(interval - elapsed)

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
                cam_ref = self._android_cam
                self._android_cam = None
                self._android_preview_cb = None
                self._android_surface_tex = None
                self._android_gl_tex_id = None
                done = threading.Event()

                def _release(_dt: float = 0.0) -> None:
                    try:
                        cam_ref.stop()
                        if hasattr(cam_ref, "_release_camera"):
                            cam_ref._release_camera()
                    except Exception:
                        pass
                    finally:
                        done.set()

                try:
                    from kivy.clock import Clock  # type: ignore

                    if threading.current_thread() is threading.main_thread():
                        _release()
                    else:
                        Clock.schedule_once(_release, 0)
                        done.wait(timeout=1.5)
                except Exception:
                    _release()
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
