"""Tactile haptic feedback service with Android Vibrator and Plyer support."""

from __future__ import annotations

import logging
import time
from enum import Enum

from visionmate.core.platform_utils import is_android

logger = logging.getLogger(__name__)


class HapticPattern(str, Enum):
    TAP = "tap"
    SUCCESS = "success"
    CAUTION = "caution"
    DANGER = "danger"
    SOS = "sos"


# Duration patterns in milliseconds: [delay, vibrate, pause, vibrate, ...]
_ANDROID_PATTERNS: dict[HapticPattern, list[int]] = {
    HapticPattern.TAP: [0, 35],
    HapticPattern.SUCCESS: [0, 45, 55, 65],
    HapticPattern.CAUTION: [0, 120, 80, 120],
    HapticPattern.DANGER: [0, 220, 70, 220, 70, 260],
    HapticPattern.SOS: [0, 150, 70, 150, 70, 150, 140, 350, 70, 350, 70, 350],
}

_SIMPLE_DURATIONS_S: dict[HapticPattern, float] = {
    HapticPattern.TAP: 0.04,
    HapticPattern.SUCCESS: 0.08,
    HapticPattern.CAUTION: 0.18,
    HapticPattern.DANGER: 0.35,
    HapticPattern.SOS: 0.50,
}


class HapticFeedback:
    """Provides non-blocking tactile vibration alerts with cooldown protection."""

    def __init__(self, enabled: bool = True, min_interval_s: float = 0.4) -> None:
        self.enabled = enabled
        self.min_interval_s = min_interval_s
        self._last_triggered: dict[HapticPattern, float] = {}
        self.history: list[HapticPattern] = []

    def set_enabled(self, enabled: bool) -> None:
        self.enabled = enabled

    def vibrate(self, pattern: HapticPattern = HapticPattern.TAP, force: bool = False) -> bool:
        """Trigger a vibration pattern if enabled and not throttled."""
        if not self.enabled:
            return False

        now = time.monotonic()
        last = self._last_triggered.get(pattern, 0.0)
        if not force and pattern in (HapticPattern.CAUTION, HapticPattern.DANGER):
            if now - last < self.min_interval_s:
                return False

        self._last_triggered[pattern] = now
        self.history.append(pattern)

        if is_android() and self._vibrate_android(pattern):
            return True

        return self._vibrate_plyer(pattern)

    def _vibrate_android(self, pattern: HapticPattern) -> bool:
        try:
            from jnius import autoclass  # type: ignore

            PythonActivity = autoclass("org.kivy.android.PythonActivity")
            Context = autoclass("android.content.Context")
            BuildVersion = autoclass("android.os.Build$VERSION")

            activity = PythonActivity.mActivity
            vibrator = activity.getSystemService(Context.VIBRATOR_SERVICE)
            if vibrator is None or not vibrator.hasVibrator():
                return False

            duration_ms = max(20, int(round(_SIMPLE_DURATIONS_S.get(pattern, 0.05) * 1000)))
            if BuildVersion.SDK_INT >= 26:
                VibrationEffect = autoclass("android.os.VibrationEffect")
                effect = VibrationEffect.createOneShot(duration_ms, VibrationEffect.DEFAULT_AMPLITUDE)
                vibrator.vibrate(effect)
            else:
                vibrator.vibrate(duration_ms)
            return True
        except Exception as exc:
            logger.debug("Android Vibrator unavailable: %s", exc)
            return False

    def _vibrate_plyer(self, pattern: HapticPattern) -> bool:
        import sys

        if sys.platform.startswith("win") and not is_android():
            return False
        try:
            from plyer import vibrator  # type: ignore

            if vibrator.exists():
                vibrator.vibrate(_SIMPLE_DURATIONS_S[pattern])
                return True
        except Exception as exc:
            logger.debug("Plyer vibrator unavailable on current host: %s", exc)
        return False
