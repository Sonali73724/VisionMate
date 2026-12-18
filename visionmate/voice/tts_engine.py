"""Priority-aware Text-to-Speech engine with instant interrupt, pause, resume, and repeat."""

from __future__ import annotations

import logging
import queue
import re
import sys
import threading
import time
from dataclasses import dataclass, field
from enum import IntEnum
from typing import Callable, Optional

from visionmate.core.platform_utils import is_android
from visionmate.voice.speech_localizer import localize_for_speech

logger = logging.getLogger(__name__)
# Prevent comtypes from flooding logs during SAPI5 speech synthesis
logging.getLogger("comtypes").setLevel(logging.WARNING)


class SpeechPriority(IntEnum):
    CRITICAL = 1
    HIGH = 2
    NORMAL = 3


@dataclass(order=True)
class _SpeechTask:
    priority: int
    seq: int
    chunks: list[str] = field(compare=False)
    is_long_reading: bool = field(default=False, compare=False)
    done_event: Optional[threading.Event] = field(default=None, compare=False)


class TTSEngine:
    """Thread-safe TTS engine supporting Android TTS, Windows SAPI5 async, and pyttsx3."""

    def __init__(
        self,
        rate: float = 1.0,
        volume: float = 1.0,
        language: str = "en-US",
        headless: bool = False,
        on_utterance: Optional[Callable[[str], None]] = None,
    ) -> None:
        self.rate = max(0.5, min(2.0, float(rate)))
        self.volume = max(0.0, min(1.0, float(volume)))
        self.language = language
        self.headless = headless
        self.on_utterance = on_utterance

        self._queue: queue.PriorityQueue[_SpeechTask] = queue.PriorityQueue()
        self._seq_counter = 0
        self._lock = threading.RLock()
        self._running = True
        self._paused = False
        self._is_speaking = False
        self._last_spoken_at = 0.0
        self._last_finished_at = 0.0
        self._idle_event = threading.Event()
        self._idle_event.set()
        self._interrupt_flag = threading.Event()
        self._pause_event = threading.Event()
        self._pause_event.set()

        self._last_utterance: str = ""
        self._active_chunks: list[str] = []
        self._active_chunk_idx: int = 0
        self.spoken_history: list[str] = []

        self._android_tts = None
        self._android_tts_ready = threading.Event()
        self._android_tts_init_ok = False
        self._android_init_listener = None
        self._android_init_runnable = None
        self.android_tts_status: str = "not-initialized"
        self._sapi_voice = None
        self._mci_alias: str | None = None
        self._mp3_cache: dict[tuple[str, str], str] = {}
        self._worker = threading.Thread(
            target=self._worker_loop,
            name="VisionMateTTSThread",
            daemon=True,
        )
        self._worker.start()

    @property
    def last_utterance(self) -> str:
        with self._lock:
            return self._last_utterance

    @property
    def is_paused(self) -> bool:
        return self._paused

    @property
    def is_speaking(self) -> bool:
        return self._is_speaking

    def is_in_echo_cooldown(self, cooldown_s: float = 0.5) -> bool:
        """Return True during speech or shortly after TTS finishes to avoid speaker-mic echo."""
        if self._is_speaking:
            return True
        return (time.monotonic() - self._last_finished_at) < cooldown_s

    def wait_until_idle(self, timeout_s: float = 5.0) -> bool:
        """Wait until current speech queue finishes speaking."""
        return self._idle_event.wait(timeout=timeout_s)

    def configure(self, rate: float | None = None, volume: float | None = None, language: str | None = None) -> None:
        with self._lock:
            if rate is not None:
                self.rate = max(0.5, min(2.0, float(rate)))
            if volume is not None:
                self.volume = max(0.0, min(1.0, float(volume)))
            if language is not None:
                self.language = language

    def speak(
        self,
        text: str,
        priority: SpeechPriority = SpeechPriority.NORMAL,
        interrupt: bool = False,
        long_reading: bool = False,
        done_event: Optional[threading.Event] = None,
        allow_duplicate: bool = False,
    ) -> None:
        """Queue text for speech output; optionally interrupt lower-priority speech immediately."""
        cleaned = (text or "").strip()
        if not cleaned:
            if done_event:
                done_event.set()
            return

        with self._lock:
            now = time.monotonic()
            if (
                not allow_duplicate
                and cleaned == self._last_utterance
                and (now - self._last_spoken_at) < 1.2
            ):
                if done_event:
                    done_event.set()
                return

            self._last_utterance = cleaned
            self._last_spoken_at = now
            self._seq_counter += 1
            seq = self._seq_counter
            self._idle_event.clear()

            if interrupt or priority == SpeechPriority.CRITICAL:
                self._clear_pending_queue()
                self._interrupt_flag.set()
                self._paused = False
                self._pause_event.set()
                self._stop_hardware_audio()

            chunks = self._split_into_chunks(cleaned) if long_reading else [cleaned]
            if long_reading:
                self._active_chunks = chunks
                self._active_chunk_idx = 0

            self._queue.put(
                _SpeechTask(
                    priority=int(priority),
                    seq=seq,
                    chunks=chunks,
                    is_long_reading=long_reading,
                    done_event=done_event,
                )
            )

    def speak_and_wait(
        self,
        text: str,
        priority: SpeechPriority = SpeechPriority.HIGH,
        interrupt: bool = True,
        timeout_s: float = 2.5,
    ) -> bool:
        """Speak short prompt and block caller thread until finished (e.g. before opening mic)."""
        done = threading.Event()
        self.speak(text, priority=priority, interrupt=interrupt, done_event=done)
        return done.wait(timeout=timeout_s)

    def pause(self) -> bool:
        self._paused = True
        self._pause_event.clear()
        self._stop_hardware_audio()
        return True

    def resume(self) -> bool:
        if not self._paused:
            return False
        self._paused = False
        self._pause_event.set()
        return True

    def repeat_last(self) -> str:
        last = self.last_utterance
        if not last:
            msg = "There is no previous instruction to repeat."
            self.speak(msg, priority=SpeechPriority.HIGH, interrupt=True, allow_duplicate=True)
            return msg
        self.speak(
            last,
            priority=SpeechPriority.HIGH,
            interrupt=True,
            long_reading=len(last) > 180,
            allow_duplicate=True,
        )
        return last

    def stop(self) -> None:
        self._clear_pending_queue()
        self._interrupt_flag.set()
        self._paused = False
        self._pause_event.set()
        self._is_speaking = False
        self._idle_event.set()
        self._stop_hardware_audio()

    def shutdown(self) -> None:
        self._running = False
        self.stop()
        self._queue.put(_SpeechTask(priority=0, seq=99999999, chunks=[]))
        if self._worker.is_alive():
            self._worker.join(timeout=1.5)

    def _clear_pending_queue(self) -> None:
        while not self._queue.empty():
            try:
                dropped = self._queue.get_nowait()
                if dropped.done_event:
                    dropped.done_event.set()
            except queue.Empty:
                break

    @staticmethod
    def _split_into_chunks(text: str) -> list[str]:
        parts = re.split(r"(?<=[.!?])\s+|\n+", text)
        return [p.strip() for p in parts if p and p.strip()]

    def _worker_loop(self) -> None:
        pyttsx_engine = None
        if not self.headless:
            if is_android():
                self._init_android_tts()
            elif sys.platform.startswith("win"):
                self._init_windows_sapi()
            if self._sapi_voice is None and self._android_tts is None:
                pyttsx_engine = self._init_pyttsx3()

        while self._running:
            try:
                task = self._queue.get(timeout=0.05)
            except queue.Empty:
                if self._is_speaking:
                    self._is_speaking = False
                    self._last_finished_at = time.monotonic()
                    self._idle_event.set()
                continue

            if not self._running or not task.chunks:
                continue

            self._interrupt_flag.clear()
            self._is_speaking = True
            self._idle_event.clear()
            try:
                for idx, chunk in enumerate(task.chunks):
                    if not self._running or self._interrupt_flag.is_set():
                        break
                    self._pause_event.wait()
                    if not self._running or self._interrupt_flag.is_set():
                        break

                    localized = localize_for_speech(chunk, self.language)

                    with self._lock:
                        if task.is_long_reading:
                            self._active_chunk_idx = idx
                        self.spoken_history.append(localized)

                    if self.on_utterance:
                        try:
                            self.on_utterance(localized)
                        except Exception:
                            pass

                    if self.headless:
                        continue

                    if is_android() and self._android_tts is not None:
                        self._speak_android(localized)
                    elif sys.platform.startswith("win") and self._should_use_gtts():
                        if not self._speak_windows_gtts(localized):
                            if self._sapi_voice is not None:
                                self._speak_windows_sapi(localized)
                            elif pyttsx_engine is not None:
                                self._speak_pyttsx3(pyttsx_engine, localized)
                    elif self._sapi_voice is not None:
                        self._speak_windows_sapi(localized)
                    elif pyttsx_engine is not None:
                        self._speak_pyttsx3(pyttsx_engine, localized)
            finally:
                if self._queue.empty():
                    self._is_speaking = False
                    self._last_finished_at = time.monotonic()
                    self._idle_event.set()
                if task.done_event:
                    task.done_event.set()

    def _should_use_gtts(self) -> bool:
        """Use gTTS on Windows when non-English (e.g., Hindi 'hi-IN') lacks a local SAPI5 voice."""
        prefix = (self.language or "en").split("-")[0].lower()
        if prefix == "en":
            return False
        return not self._has_sapi_voice_for_prefix(prefix)

    def _has_sapi_voice_for_prefix(self, lang_prefix: str) -> bool:
        if self._sapi_voice is None:
            return False
        try:
            voices = self._sapi_voice.GetVoices()
            for i in range(voices.Count):
                desc = voices.Item(i).GetDescription().lower()
                if lang_prefix == "hi" and ("hindi" in desc or "hemant" in desc or "kalpana" in desc):
                    return True
            return False
        except Exception:
            return False

    def _speak_windows_gtts(self, text: str) -> bool:
        """Synthesize natural Hindi audio via gTTS and play via Windows MCI with interrupt support."""
        try:
            import ctypes
            import hashlib
            import tempfile
            from pathlib import Path
            from gtts import gTTS  # type: ignore

            lang_code = (self.language or "hi").split("-")[0].lower()
            cache_key = (lang_code, text)
            mp3_path = self._mp3_cache.get(cache_key)
            if not mp3_path or not Path(mp3_path).exists():
                cache_dir = Path(tempfile.gettempdir()) / "visionmate_tts_cache"
                cache_dir.mkdir(parents=True, exist_ok=True)
                digest = hashlib.sha1(f"{lang_code}:{text}".encode("utf-8")).hexdigest()[:16]
                target = cache_dir / f"{lang_code}_{digest}.mp3"
                if not target.exists():
                    gTTS(text=text, lang=lang_code).save(str(target))
                mp3_path = str(target)
                self._mp3_cache[cache_key] = mp3_path

            mci = ctypes.windll.winmm.mciSendStringW
            alias = f"vm_tts_{int(time.monotonic() * 1000)}"
            self._close_mci()
            rc_open = mci(f'open "{mp3_path}" type mpegvideo alias {alias}', None, 0, 0)
            if rc_open != 0:
                return False
            self._mci_alias = alias

            vol_mci = max(0, min(1000, int(round(self.volume * 1000))))
            mci(f"setaudio {alias} volume to {vol_mci}", None, 0, 0)
            speed_mci = max(500, min(2000, int(round(self.rate * 1000))))
            mci(f"set {alias} speed {speed_mci}", None, 0, 0)
            if mci(f"play {alias}", None, 0, 0) != 0:
                self._close_mci()
                return False

            buf = ctypes.create_unicode_buffer(64)
            while self._running and not self._interrupt_flag.is_set() and not self._paused:
                mci(f"status {alias} mode", buf, 64, 0)
                if buf.value.strip().lower() != "playing":
                    break
                time.sleep(0.025)

            self._close_mci()
            return True
        except Exception as exc:
            logger.debug("Windows gTTS Hindi playback failed: %s", exc)
            self._close_mci()
            return False

    def _close_mci(self) -> None:
        alias = self._mci_alias
        if not alias:
            return
        self._mci_alias = None
        try:
            import ctypes

            mci = ctypes.windll.winmm.mciSendStringW
            mci(f"stop {alias}", None, 0, 0)
            mci(f"close {alias}", None, 0, 0)
        except Exception:
            pass

    def _init_windows_sapi(self) -> None:
        try:
            import comtypes  # type: ignore
            import comtypes.client  # type: ignore

            comtypes.CoInitialize()
            self._sapi_voice = comtypes.client.CreateObject("SAPI.SpVoice")
        except Exception as exc:
            logger.debug("Windows SAPI5 init failed: %s", exc)
            self._sapi_voice = None

    def _speak_windows_sapi(self, text: str) -> None:
        """Speak asynchronously using SAPI5 so interrupt/pause reacts in <50ms."""
        try:
            self._select_sapi_voice_for_language()
            # SAPI Rate is [-10..10], 0 = normal (1.0x)
            sapi_rate = max(-10, min(10, int(round((self.rate - 1.0) * 6))))
            self._sapi_voice.Rate = sapi_rate
            self._sapi_voice.Volume = int(round(self.volume * 100))
            # 1 = SVSFlagsAsync, 2 = SVSFPurgeBeforeSpeak
            self._sapi_voice.Speak(text, 3)
            while self._running and not self._interrupt_flag.is_set() and not self._paused:
                # RunningState: 1 = SRSEDone, 2 = SRSEIsSpeaking
                if self._sapi_voice.Status.RunningState == 1:
                    break
                time.sleep(0.04)
            if self._interrupt_flag.is_set() or self._paused:
                self._sapi_voice.Speak("", 3)
        except Exception as exc:
            logger.debug("Windows SAPI5 speak error: %s", exc)

    def _select_sapi_voice_for_language(self) -> None:
        if self._sapi_voice is None:
            return
        try:
            lang_prefix = self.language.split("-")[0].lower()
            voices = self._sapi_voice.GetVoices()
            for i in range(voices.Count):
                v = voices.Item(i)
                desc = v.GetDescription().lower()
                if (lang_prefix == "hi" and ("hindi" in desc or "hemant" in desc or "kalpana" in desc)) or (
                    lang_prefix == "en" and ("english" in desc or "zira" in desc or "david" in desc or "heera" in desc or "ravi" in desc)
                ):
                    self._sapi_voice.Voice = v
                    return
        except Exception:
            pass

    def _init_pyttsx3(self):
        try:
            import pyttsx3  # type: ignore

            return pyttsx3.init()
        except Exception as exc:
            logger.debug("pyttsx3 initialization failed: %s", exc)
            return None

    def _speak_pyttsx3(self, engine, text: str) -> None:
        try:
            engine.setProperty("rate", int(175 * self.rate))
            engine.setProperty("volume", self.volume)
            engine.say(text)
            engine.runAndWait()
        except Exception as exc:
            logger.debug("pyttsx3 speak error: %s", exc)

    def _init_android_tts(self) -> None:
        try:
            from jnius import PythonJavaClass, autoclass, java_method  # type: ignore

            PythonActivity = autoclass("org.kivy.android.PythonActivity")
            TextToSpeech = autoclass("android.speech.tts.TextToSpeech")
            activity = PythonActivity.mActivity
            if activity is None:
                self.android_tts_status = "no-activity"
                logger.warning("Android activity is None during TTS init.")
                return

            engine_ref = self

            class _TTSInitListener(PythonJavaClass):
                __javainterfaces__ = ["android/speech/tts/TextToSpeech$OnInitListener"]
                __javacontext__ = "app"

                @java_method("(I)V")
                def onInit(self, status):
                    engine_ref._android_tts_init_ok = (int(status) == 0)
                    engine_ref.android_tts_status = f"onInit={status}"
                    engine_ref._android_tts_ready.set()

            class _TTSCreateRunnable(PythonJavaClass):
                __javainterfaces__ = ["java/lang/Runnable"]
                __javacontext__ = "app"

                @java_method("()V")
                def run(self):
                    try:
                        engine_ref._android_tts = TextToSpeech(activity, engine_ref._android_init_listener)
                    except Exception as exc:
                        engine_ref.android_tts_status = f"create-err:{exc}"
                        logger.warning("Android TTS UI-thread create failed: %s", exc)
                        engine_ref._android_tts_ready.set()

            self._android_tts_ready.clear()
            self._android_tts_init_ok = False
            self._android_init_listener = _TTSInitListener()
            self._android_init_runnable = _TTSCreateRunnable()
            activity.runOnUiThread(self._android_init_runnable)
            if not self._android_tts_ready.wait(timeout=2.5) or self._android_tts is None:
                try:
                    self._android_tts = TextToSpeech(activity, None)
                    self.android_tts_status = "direct-init"
                except Exception as exc:
                    self.android_tts_status = f"direct-err:{exc}"
        except Exception as exc:
            self.android_tts_status = f"init-exc:{exc}"
            logger.debug("Android TTS init failed: %s", exc)
            self._android_tts = None

    def _speak_android(self, text: str) -> None:
        try:
            from jnius import autoclass  # type: ignore

            if self._android_tts is None:
                self._init_android_tts()
            if self._android_tts is None:
                try:
                    from plyer import tts as plyer_tts  # type: ignore

                    plyer_tts.speak(text)
                    self.android_tts_status = "plyer-fallback"
                except Exception as pexc:
                    self.android_tts_status = f"unavailable:{pexc}"
                return

            TextToSpeech = autoclass("android.speech.tts.TextToSpeech")
            Locale = autoclass("java.util.Locale")
            Bundle = autoclass("android.os.Bundle")

            # Use Media audio stream so normal phone media volume controls speech (not TalkBack stream)
            try:
                AudioAttributesBuilder = autoclass("android.media.AudioAttributes$Builder")
                AudioAttributes = autoclass("android.media.AudioAttributes")
                attrs = (
                    AudioAttributesBuilder()
                    .setUsage(AudioAttributes.USAGE_MEDIA)
                    .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH)
                    .build()
                )
                self._android_tts.setAudioAttributes(attrs)
            except Exception:
                pass

            parts = (self.language or "en-US").replace("_", "-").split("-")
            lang_code = parts[0].lower()
            country = parts[1].upper() if len(parts) > 1 else ("IN" if lang_code == "hi" else "US")
            target_locale = Locale(lang_code, country)
            lang_res = int(self._android_tts.setLanguage(target_locale))
            if lang_res < 0:
                if lang_code == "hi":
                    lang_res = int(self._android_tts.setLanguage(Locale("hi")))
                if lang_res < 0:
                    self._android_tts.setLanguage(Locale.US)

            params = Bundle()
            params.putFloat("volume", float(self.volume))
            params.putInt("streamType", 3)  # AudioManager.STREAM_MUSIC
            self._android_tts.setSpeechRate(float(self.rate))
            queue_mode = TextToSpeech.QUEUE_FLUSH if self._interrupt_flag.is_set() else TextToSpeech.QUEUE_ADD
            utt_id = f"vm_utt_{int(time.monotonic() * 1000)}"

            # Retry briefly if TTS engine service is still finishing async bind
            rc = int(self._android_tts.speak(text, queue_mode, params, utt_id))
            retries = 0
            while rc == -1 and retries < 25 and self._running and not self._interrupt_flag.is_set():
                time.sleep(0.1)
                retries += 1
                rc = int(self._android_tts.speak(text, queue_mode, params, utt_id))

            if rc == -1:
                # Try legacy 3-arg speak or plyer fallback
                rc = int(self._android_tts.speak(text, queue_mode, None))
            if rc == -1:
                self.android_tts_status = f"speak-err(rc={rc})"
                try:
                    from plyer import tts as plyer_tts  # type: ignore

                    plyer_tts.speak(text)
                    self.android_tts_status = "plyer-fallback"
                except Exception:
                    pass
                return

            self.android_tts_status = "OK"

            # Brief wait for Android TTS service to transition into isSpeaking()
            start_wait = time.monotonic()
            while (time.monotonic() - start_wait) < 0.35:
                if self._interrupt_flag.is_set() or not self._running:
                    return
                if self._android_tts.isSpeaking():
                    break
                time.sleep(0.03)

            speak_deadline = time.monotonic() + 25.0
            while (
                self._running
                and not self._interrupt_flag.is_set()
                and not self._paused
                and time.monotonic() < speak_deadline
            ):
                if not self._android_tts.isSpeaking():
                    break
                time.sleep(0.05)
        except Exception as exc:
            self.android_tts_status = f"speak-exc:{exc}"
            logger.debug("Android TTS speak failed: %s", exc)

    def _stop_hardware_audio(self) -> None:
        # Note: Windows MCI aliases are thread-affine and stopped on _worker_loop via _interrupt_flag
        if is_android() and self._android_tts is not None:
            try:
                self._android_tts.stop()
            except Exception:
                pass
        elif self._sapi_voice is not None:
            try:
                self._sapi_voice.Speak("", 3)
            except Exception:
                pass
