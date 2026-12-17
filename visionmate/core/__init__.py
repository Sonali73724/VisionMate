"""Core platform utilities, camera pipeline, haptics, and audio cues."""

from visionmate.core.platform_utils import (
    is_android,
    get_project_root,
    get_app_data_dir,
    get_asset_path,
    request_android_permissions,
)
from visionmate.core.haptics import HapticFeedback, HapticPattern
from visionmate.core.audio_cues import AudioCuePlayer
from visionmate.core.camera_manager import CameraManager

__all__ = [
    "is_android",
    "get_project_root",
    "get_app_data_dir",
    "get_asset_path",
    "request_android_permissions",
    "HapticFeedback",
    "HapticPattern",
    "AudioCuePlayer",
    "CameraManager",
]
