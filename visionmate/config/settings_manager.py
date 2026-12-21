"""Persistent application settings manager with thread-safe JSON storage."""

from __future__ import annotations

import json
import threading
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from visionmate.core.platform_utils import is_android


@dataclass
class AppSettings:
    """User-configurable accessibility, voice, AI, and privacy preferences."""

    # Voice & Audio
    speech_rate: float = 1.0  # 0.5 (slow) to 2.0 (fast)
    speech_volume: float = 1.0  # 0.0 to 1.0
    language: str = "en-US"
    auto_speak_screen: bool = True
    wake_word_enabled: bool = True
    wake_word: str = "hey vision"
    verbosity: str = "normal"  # "brief" | "normal" | "detailed"

    # Haptics & Alerts
    vibration_enabled: bool = True
    audio_cues_enabled: bool = True
    obstacle_warning_distance_m: float = 1.8

    # Camera & Performance (battery optimization)
    camera_index: int = 0
    camera_mirror: bool = field(default_factory=lambda: not is_android())
    camera_rotation_deg: int = 0  # 0, 90, 180, or 270
    detection_fps: float = 6.0  # Throttled FPS preserves mobile battery
    battery_saver_mode: bool = False
    detection_confidence: float = 0.45
    offline_only_mode: bool = False

    # UI & Accessibility
    high_contrast_mode: bool = True
    large_text_mode: bool = True
    onboarding_completed: bool = False

    # Currency & Localization
    preferred_currency: str = "USD"

    # Consent & Privacy
    face_recognition_consent: bool = False
    emergency_location_consent: bool = False
    active_user: str = ""
    profile_photo_path: str = ""

    # Runtime metadata
    extra: dict[str, Any] = field(default_factory=dict)

    def normalized(self) -> "AppSettings":
        """Clamp numeric fields to safe bounds."""
        self.speech_rate = max(0.5, min(2.0, float(self.speech_rate)))
        self.speech_volume = max(0.0, min(1.0, float(self.speech_volume)))
        self.obstacle_warning_distance_m = max(0.5, min(5.0, float(self.obstacle_warning_distance_m)))
        self.detection_fps = max(1.0, min(30.0, float(self.detection_fps)))
        self.detection_confidence = max(0.2, min(0.95, float(self.detection_confidence)))
        if self.camera_rotation_deg not in (0, 90, 180, 270):
            self.camera_rotation_deg = 0
        if self.verbosity not in {"brief", "normal", "detailed"}:
            self.verbosity = "normal"
        return self


class SettingsManager:
    """Loads, validates, and persists AppSettings to local storage."""

    def __init__(self, config_path: Path | str) -> None:
        self.config_path = Path(config_path)
        self._lock = threading.RLock()
        self._settings = self._load_or_default()

    @property
    def settings(self) -> AppSettings:
        with self._lock:
            return self._settings

    def _load_or_default(self) -> AppSettings:
        if not self.config_path.exists():
            return AppSettings()
        try:
            raw = json.loads(self.config_path.read_text(encoding="utf-8"))
            valid_fields = {f for f in AppSettings.__dataclass_fields__}
            filtered = {k: v for k, v in raw.items() if k in valid_fields}
            return AppSettings(**filtered).normalized()
        except (OSError, json.JSONDecodeError, TypeError, ValueError):
            return AppSettings()

    def save(self) -> None:
        with self._lock:
            self._settings.normalized()
            self.config_path.parent.mkdir(parents=True, exist_ok=True)
            tmp_path = self.config_path.with_suffix(".tmp")
            tmp_path.write_text(
                json.dumps(asdict(self._settings), indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
            tmp_path.replace(self.config_path)

    def update(self, **kwargs: Any) -> AppSettings:
        with self._lock:
            for key, value in kwargs.items():
                if hasattr(self._settings, key):
                    setattr(self._settings, key, value)
            self._settings.normalized()
            self.save()
            return self._settings

    def reset_defaults(self) -> AppSettings:
        with self._lock:
            self._settings = AppSettings()
            self.save()
            return self._settings
