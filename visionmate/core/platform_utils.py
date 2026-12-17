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


def request_android_permissions(callback: Callable[[bool], None] | None = None) -> bool:
    """Request runtime Android permissions for camera, mic, vibration, GPS, and SMS.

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
