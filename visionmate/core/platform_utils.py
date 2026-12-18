"""Cross-platform helpers for Android vs Desktop paths and runtime permissions."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Callable


def is_android() -> bool:
    """Return True when running inside an Android python-for-android runtime."""
    if "ANDROID_ARGUMENT" in os.environ or "ANDROID_PRIVATE" in os.environ:
        return True
    try:
        from kivy.utils import platform  # type: ignore

        return platform == "android"
    except Exception:
        return False


def get_project_root() -> Path:
    """Return the root directory of the VisionMate package/repo."""
    return Path(__file__).resolve().parent.parent.parent


def get_asset_path(*parts: str) -> Path:
    """Resolve an asset file path relative to the project assets directory."""
    return get_project_root() / "assets" / Path(*parts)


def get_app_data_dir() -> Path:
    """Return a writable directory for user settings, contacts, and logs."""
    if is_android():
        try:
            from android.storage import app_storage_path  # type: ignore

            base = Path(app_storage_path()) / "visionmate_data"
            base.mkdir(parents=True, exist_ok=True)
            return base
        except Exception:
            pass

    env_dir = os.environ.get("VISIONMATE_DATA_DIR")
    if env_dir:
        base = Path(env_dir)
    else:
        base = Path.home() / ".visionmate"
    base.mkdir(parents=True, exist_ok=True)
    return base


def run_on_android_ui_thread(func: Callable[[], object], wait: bool = False, timeout: float = 8.0):
    """Run *func* on Android's main UI Looper thread (with APK PathClassLoader).

    When *wait* is True, blocks the calling worker thread until completion (unless
    already on the main Looper thread, in which case *func* runs directly).
    Returns the result of *func* (or raises any exception raised inside *func* when *wait* is True).
    """
    if not is_android():
        return func()

    try:
        from jnius import autoclass  # type: ignore

        Looper = autoclass("android.os.Looper")
        if Looper.myLooper() == Looper.getMainLooper():
            return func()
    except Exception:
        pass

    import threading
    from android.runnable import run_on_ui_thread  # type: ignore

    if not wait:
        @run_on_ui_thread
        def _fire_and_forget() -> None:
            func()

        _fire_and_forget()
        return None

    done = threading.Event()
    box: dict[str, object] = {}

    @run_on_ui_thread
    def _run_sync() -> None:
        try:
            box["result"] = func()
        except BaseException as exc:
            box["error"] = exc
        finally:
            done.set()

    _run_sync()
    if not done.wait(timeout=timeout):
        raise TimeoutError(f"Android UI thread task timed out after {timeout:.1f}s")
    if "error" in box:
        raise box["error"]  # type: ignore[misc]
    return box.get("result")


def has_android_permission(permission_name: str) -> bool:
    """Return True if *permission_name* (e.g. CALL_PHONE) is granted on Android."""
    if not is_android():
        return True
    try:
        from android.permissions import Permission, check_permission  # type: ignore

        perm = getattr(Permission, permission_name, f"android.permission.{permission_name}")
        return bool(check_permission(perm))
    except Exception:
        return False


def request_android_permissions(callback: Callable[[bool], None] | None = None) -> bool:
    """Request runtime Android permissions for camera, mic, vibration, GPS, SMS, and calls.

    Returns True immediately on non-Android platforms.
    """
    if not is_android():
        if callback:
            callback(True)
        return True

    try:
        from android.permissions import Permission, request_permissions  # type: ignore

        perms = [
            Permission.CAMERA,
            Permission.RECORD_AUDIO,
            Permission.VIBRATE,
            Permission.ACCESS_FINE_LOCATION,
            Permission.ACCESS_COARSE_LOCATION,
            Permission.SEND_SMS,
            Permission.CALL_PHONE,
            Permission.INTERNET,
        ]

        def _on_result(_permissions: list[str], grants: list[bool]) -> None:
            if callback:
                callback(all(grants))

        request_permissions(perms, _on_result)
        return True
    except Exception:
        if callback:
            callback(False)
        return False
