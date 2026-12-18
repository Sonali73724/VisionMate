"""Non-blocking offline audio cues (chimes and danger beeps) for instant feedback."""

from __future__ import annotations

import logging
import sys
import wave
from pathlib import Path

import numpy as np

from visionmate.core.platform_utils import get_asset_path

logger = logging.getLogger(__name__)


class AudioCuePlayer:
    """Plays short synthesized WAV cues safely without blocking UI or TTS."""

    CUE_SPECS: dict[str, tuple[float, float, int]] = {
        "tap": (660.0, 0.05, 1),
        "ready": (880.0, 0.10, 2),
        "detected": (740.0, 0.08, 1),
        "warning": (980.0, 0.12, 2),
        "danger": (1180.0, 0.15, 3),
        "sos": (1320.0, 0.20, 3),
    }

    def __init__(self, enabled: bool = True, sounds_dir: Path | None = None) -> None:
        self.enabled = enabled
        self.sounds_dir = sounds_dir or get_asset_path("sounds")
        self._loaded_sounds: dict[str, object] = {}
        self.played_history: list[str] = []

    def set_enabled(self, enabled: bool) -> None:
        self.enabled = enabled

    def ensure_sound_assets(self) -> None:
        """Generate crisp offline WAV cues if they do not exist yet."""
        if all((self.sounds_dir / f"{name}.wav").exists() for name in self.CUE_SPECS):
            return
        try:
            self.sounds_dir.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            logger.debug("Unable to create sounds directory %s: %s", self.sounds_dir, exc)
            return
        sample_rate = 22050
        for name, (freq, dur, repeats) in self.CUE_SPECS.items():
            wav_path = self.sounds_dir / f"{name}.wav"
            if wav_path.exists():
                continue
            tone_len = int(sample_rate * dur)
            t = np.linspace(0, dur, tone_len, endpoint=False)
            envelope = np.sin(np.pi * t / dur)
            tone = (0.35 * envelope * np.sin(2.0 * np.pi * freq * t) * 32767).astype(np.int16)
            gap = np.zeros(int(sample_rate * 0.045), dtype=np.int16)
            chunks: list[np.ndarray] = []
            for idx in range(repeats):
                chunks.append(tone)
                if idx < repeats - 1:
                    chunks.append(gap)
            pcm = np.concatenate(chunks)
            with wave.open(str(wav_path), "wb") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(sample_rate)
                wf.writeframes(pcm.tobytes())

    def play(self, cue_name: str) -> bool:
        """Play a named audio cue asynchronously and thread-safely."""
        if not self.enabled or cue_name not in self.CUE_SPECS:
            return False

        self.played_history.append(cue_name)
        wav_path = self.sounds_dir / f"{cue_name}.wav"
        if not wav_path.exists():
            try:
                self.ensure_sound_assets()
            except OSError:
                return False

        path_str = str(wav_path)
        if sys.platform.startswith("win"):
            try:
                import winsound  # type: ignore

                winsound.PlaySound(path_str, winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
                return True
            except Exception as exc:
                logger.debug("winsound failed: %s", exc)
                return False

        try:
            from kivy.clock import Clock  # type: ignore

            Clock.schedule_once(lambda _dt: self._play_kivy_main(path_str, cue_name))
            return True
        except Exception as exc:
            logger.debug("Clock schedule failed: %s", exc)
            return False

    def _play_kivy_main(self, path: str, cue_name: str) -> None:
        try:
            from kivy.core.audio import SoundLoader  # type: ignore

            sound = self._loaded_sounds.get(cue_name)
            if sound is None:
                sound = SoundLoader.load(path)
                if sound is not None:
                    self._loaded_sounds[cue_name] = sound
            if sound is not None:
                sound.play()
        except Exception as exc:
            logger.debug("Kivy SoundLoader unavailable: %s", exc)
