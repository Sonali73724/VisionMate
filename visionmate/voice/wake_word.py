"""Hands-free continuous predefined wake-word (enable), active command, and stop-word listener."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import logging
import re
import threading
import time
from typing import Callable, Iterable, Optional

from visionmate.config.constants import PREDEFINED_WAKE_WORDS
from visionmate.core.platform_utils import is_android

logger = logging.getLogger(__name__)


def extract_wake_command(
    transcript: str,
    wake_word: str | Iterable[str] = PREDEFINED_WAKE_WORDS,
) -> tuple[bool, str]:
    """Detect predefined enable wake words (English or Hindi) using boundary-safe matching."""
    cleaned = re.sub(r"\s+", " ", (transcript or "").strip())
    if not cleaned:
        return False, ""

    candidates = (wake_word,) if isinstance(wake_word, str) else tuple(wake_word)
    ordered = sorted({c.lower().strip() for c in candidates if c and c.strip()}, key=len, reverse=True)
    for phrase in ordered:
        pattern = re.compile(rf"(?<!\w){re.escape(phrase)}(?!\w)", re.I)
        match = pattern.search(cleaned)
        if match:
            trailing = cleaned[match.end() :].strip(" ,.!?।")
            changed = True
            while changed and trailing:
                changed = False
                for extra in ordered:
                    extra_pat = re.compile(rf"^{re.escape(extra)}(?!\w)[ ,.!?।]*", re.I)
                    if extra_pat.match(trailing):
                        trailing = extra_pat.sub("", trailing, count=1).strip(" ,.!?।")
                        changed = True
            return True, trailing
    return False, ""


def extract_stop_command(transcript: str) -> bool:
    """Detect English or Hindi deactivation cues ('stop', 'disable', 'रोको', 'बंद करो')."""
    low = re.sub(r"\s+", " ", (transcript or "").strip().lower()).strip(" ,.!?।")
    if not low or low in ("stop reading", "stop sos"):
        return False
    return bool(
        re.search(r"\b(stop|disable)\b", low)
        or any(h in low for h in ("band karo", "स्टॉप", "रोको", "रुको", "बंद करो", "रुक जाओ"))
    )


class WakeWordListener:
    """Keeps one microphone stream open across Standby ('Speak') and Active Command mode.

    Using a single calibrated microphone stream avoids the ~1.1s Windows PyAudio
    reopen lag and prevents missing the first words of commands like 'Find my chair'.
    """

    def __init__(
        self,
        wake_word: str | Iterable[str] = PREDEFINED_WAKE_WORDS,
        language: str = "en-US",
        enabled: bool = True,
        offline_only: bool = False,
        on_wake: Optional[Callable[[str], None]] = None,
        on_command: Optional[Callable[[str], None]] = None,
        on_stop: Optional[Callable[[], None]] = None,
        is_busy_fn: Optional[Callable[[], bool]] = None,
    ) -> None:
        self.wake_words: tuple[str, ...] = self._normalize_words(wake_word)
        self.language = language
        self.enabled = enabled
        self.offline_only = offline_only
        self.on_wake = on_wake
        self.on_command = on_command
        self.on_stop = on_stop
        self.is_busy_fn = is_busy_fn

        self._running = False
        self._paused = False
        self._active_mode = False
        self._thread: Optional[threading.Thread] = None
        self._mic_released_event = threading.Event()
        self._mic_released_event.set()
        self._executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="WakeSTT")

    @staticmethod
    def _normalize_words(wake_word: str | Iterable[str]) -> tuple[str, ...]:
        items = [wake_word] if isinstance(wake_word, str) else list(wake_word)
        merged = {w.lower().strip() for w in items if w and w.strip()}
        for default_w in PREDEFINED_WAKE_WORDS:
            merged.add(default_w)
        return tuple(sorted(merged, key=len, reverse=True))

    @property
    def is_running(self) -> bool:
        return self._running

    @property
    def is_paused(self) -> bool:
        return self._paused

    @property
    def is_active_mode(self) -> bool:
        return self._active_mode

    def set_active_mode(self, active: bool) -> None:
        self._active_mode = bool(active)

    def configure(
        self,
        enabled: bool | None = None,
        language: str | None = None,
        offline_only: bool | None = None,
        wake_word: str | Iterable[str] | None = None,
    ) -> None:
        if wake_word is not None:
            self.wake_words = self._normalize_words(wake_word)
        if enabled is not None:
            self.enabled = enabled
            if enabled and not self._running:
                self.start()
            elif not enabled and self._running:
                self.stop()
        if language is not None:
            self.language = language
        if offline_only is not None:
            self.offline_only = offline_only

    def pause(self, wait_release_s: float = 0.0) -> None:
        self._paused = True
        if wait_release_s > 0:
            self._mic_released_event.wait(timeout=wait_release_s)

    def resume(self) -> None:
        self._paused = False

    def start(self) -> bool:
        if not self.enabled or self._running:
            return False
        if is_android():
            return False

        self._running = True
        self._paused = False
        self._thread = threading.Thread(
            target=self._listen_loop,
            name="VisionMateWakeWordThread",
            daemon=True,
        )
        self._thread.start()
        return True

    def stop(self) -> None:
        self._running = False
        self._paused = True
        self._active_mode = False
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=2.0)
        self._thread = None

    def process_transcript(self, transcript: str) -> bool:
        """Process recognized text according to Standby vs Active Command mode."""
        if extract_stop_command(transcript):
            self._active_mode = False
            self._paused = True
            if self.on_stop:
                self.on_stop()
            return True

        if self._active_mode and self.on_command:
            self.on_command(transcript)
            return True

        triggered, trailing = extract_wake_command(transcript, self.wake_words)
        if triggered and self.on_wake:
            self.on_wake(trailing)
        return triggered

    def _listen_loop(self) -> None:
        try:
            import speech_recognition as sr  # type: ignore
        except Exception:
            self._running = False
            return

        recognizer = sr.Recognizer()
        recognizer.dynamic_energy_threshold = True
        recognizer.pause_threshold = 0.55
        recognizer.non_speaking_duration = 0.30
        recognizer.operation_timeout = 5.0

        while self._running and self.enabled:
            if self._paused or (self.is_busy_fn and self.is_busy_fn()):
                self._mic_released_event.set()
                time.sleep(0.12)
                continue

            try:
                self._mic_released_event.clear()
                with sr.Microphone() as source:
                    recognizer.adjust_for_ambient_noise(source, duration=0.3)
                    recognizer.energy_threshold = max(100.0, min(420.0, recognizer.energy_threshold))

                    while self._running and self.enabled and not self._paused:
                        if self.is_busy_fn and self.is_busy_fn():
                            time.sleep(0.08)
                            continue
                        try:
                            phrase_limit = 6.5 if self._active_mode else 3.2
                            timeout = 1.2 if self._active_mode else 0.9
                            audio = recognizer.listen(source, timeout=timeout, phrase_time_limit=phrase_limit)
                        except sr.WaitTimeoutError:
                            continue

                        if self._paused or not self._running:
                            break
                        if self.is_busy_fn and self.is_busy_fn():
                            continue

                        if self._active_mode:
                            # Wait briefly if TTS started speaking during capture, then transcribe cleanly
                            if self.is_busy_fn and self.is_busy_fn():
                                continue
                            transcript = self._transcribe_chunk(recognizer, audio, sr)
                            if transcript and not (self.is_busy_fn and self.is_busy_fn()):
                                logger.info("Active voice heard: %s", transcript)
                                self.process_transcript(transcript)
                        else:
                            self._executor.submit(self._recognize_and_dispatch, recognizer, audio, sr)
            except Exception as exc:
                logger.debug("WakeWord mic stream error: %s", exc)
                time.sleep(1.0)
            finally:
                self._mic_released_event.set()

    def _recognize_and_dispatch(self, recognizer, audio, sr) -> None:
        if self._paused or not self._running or (self.is_busy_fn and self.is_busy_fn()):
            return
        transcript = self._transcribe_chunk(recognizer, audio, sr)
        if self._paused or not self._running or (self.is_busy_fn and self.is_busy_fn()):
            return
        if transcript:
            logger.info("WakeWord heard: %s", transcript)
            self.process_transcript(transcript)

    def _transcribe_chunk(self, recognizer, audio, sr) -> str:
        if self.offline_only:
            try:
                return recognizer.recognize_sphinx(audio)
            except Exception:
                return ""
        try:
            return recognizer.recognize_google(audio, language=self.language)
        except sr.RequestError:
            try:
                return recognizer.recognize_sphinx(audio)
            except Exception:
                return ""
        except Exception:
            return ""
