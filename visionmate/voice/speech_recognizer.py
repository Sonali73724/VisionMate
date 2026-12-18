"""Voice command recognition service with Android native & desktop fallbacks."""

from __future__ import annotations

import logging
import threading
from typing import Callable, Optional

from visionmate.core.platform_utils import is_android

logger = logging.getLogger(__name__)


class SpeechRecognizerService:
    """Captures microphone speech cleanly on a worker thread without blocking UI."""

    def __init__(self, language: str = "en-US", offline_only: bool = False) -> None:
        self.language = language
        self.offline_only = offline_only
        self._listening = False
        self._lock = threading.Lock()

    @property
    def is_listening(self) -> bool:
        return self._listening

    def set_language(self, language: str) -> None:
        self.language = language

    def set_offline_only(self, offline_only: bool) -> None:
        self.offline_only = offline_only

    def listen_async(
        self,
        on_result: Callable[[str], None],
        on_error: Callable[[str], None],
        on_status: Optional[Callable[[str], None]] = None,
        timeout: float = 4.5,
        phrase_time_limit: float = 6.0,
    ) -> bool:
        """Start asynchronous single-turn voice capture."""
        with self._lock:
            if self._listening:
                return False
            self._listening = True

        threading.Thread(
            target=self._listen_worker,
            args=(on_result, on_error, on_status, timeout, phrase_time_limit),
            name="VisionMateVoiceListenThread",
            daemon=True,
        ).start()
        return True

    def _listen_worker(
        self,
        on_result: Callable[[str], None],
        on_error: Callable[[str], None],
        on_status: Optional[Callable[[str], None]],
        timeout: float,
        phrase_time_limit: float,
    ) -> None:
        try:
            if on_status:
                on_status("Listening... Speak your command now.")
            if is_android():
                transcript = self._listen_android(timeout)
            else:
                transcript = self._listen_desktop(timeout, phrase_time_limit, on_status)

            if transcript:
                on_result(transcript)
            else:
                on_error("I didn't catch that. Please tap Speak Command and speak clearly.")
        except Exception as exc:
            logger.debug("Voice capture error: %s", exc)
            on_error(f"Voice input error: {exc}. You can also use quick buttons or type a command.")
        finally:
            with self._lock:
                self._listening = False

    def _listen_desktop(
        self,
        timeout: float,
        phrase_time_limit: float,
        on_status: Optional[Callable[[str], None]] = None,
    ) -> str:
        import speech_recognition as sr  # type: ignore

        recognizer = sr.Recognizer()
        recognizer.dynamic_energy_threshold = True
        recognizer.operation_timeout = 6.0

        with sr.Microphone() as source:
            recognizer.adjust_for_ambient_noise(source, duration=0.2)
            try:
                audio = recognizer.listen(source, timeout=timeout, phrase_time_limit=phrase_time_limit)
            except sr.WaitTimeoutError:
                return ""

        if on_status:
            on_status("Recognizing speech...")

        if self.offline_only:
            try:
                return recognizer.recognize_sphinx(audio)
            except Exception as exc:
                raise RuntimeError("Offline speech model unavailable on this device") from exc

        try:
            return recognizer.recognize_google(audio, language=self.language)
        except sr.RequestError:
            try:
                return recognizer.recognize_sphinx(audio)
            except Exception as exc:
                raise RuntimeError("Speech service unreachable (check internet connection)") from exc
        except sr.UnknownValueError:
            return ""

    def _listen_android(self, timeout: float) -> str:
        """Invoke Android SpeechRecognizer intent via pyjnius when available."""
        try:
            try:
                from android.permissions import Permission, check_permission  # type: ignore

                if not check_permission(Permission.RECORD_AUDIO):
                    from kivy.clock import Clock  # type: ignore
                    from visionmate.core.platform_utils import request_android_permissions

                    Clock.schedule_once(lambda _dt: request_android_permissions(), 0)
                    raise RuntimeError("Microphone permission required. Please allow microphone access.")
            except RuntimeError:
                raise
            except Exception:
                pass

            from android import activity  # type: ignore
            from jnius import autoclass  # type: ignore

            RecognizerIntent = autoclass("android.speech.RecognizerIntent")
            Intent = autoclass("android.content.Intent")
            PythonActivity = autoclass("org.kivy.android.PythonActivity")
            act = PythonActivity.mActivity
            if act is None:
                raise RuntimeError("Android activity unavailable")

            intent = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
            intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
            intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE, self.language)
            intent.putExtra(RecognizerIntent.EXTRA_PROMPT, "Speak your VisionMate command")

            if intent.resolveActivity(act.getPackageManager()) is None:
                raise RuntimeError(
                    "Google Speech Recognition app/service is not enabled on this phone. Please type a command or use quick buttons."
                )

            done_event = threading.Event()
            captured: list[str] = []
            req_code = 4091

            def _on_activity_result(request_code: int, result_code: int, data) -> None:
                if request_code != req_code:
                    return
                try:
                    if data is not None:
                        matches = data.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS)
                        if matches and matches.size() > 0:
                            captured.append(str(matches.get(0)))
                finally:
                    try:
                        activity.unbind(on_activity_result=_on_activity_result)
                    except Exception:
                        pass
                    done_event.set()

            activity.bind(on_activity_result=_on_activity_result)
            act.startActivityForResult(intent, req_code)
            if not done_event.wait(timeout=max(10.0, timeout + 5.0)):
                try:
                    activity.unbind(on_activity_result=_on_activity_result)
                except Exception:
                    pass
            return captured[0] if captured else ""
        except Exception as exc:
            raise RuntimeError(f"Android speech recognition failed: {exc}") from exc
