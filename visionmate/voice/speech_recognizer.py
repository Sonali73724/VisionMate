"""Voice command recognition service with Android native & desktop fallbacks."""

from __future__ import annotations

import logging
import threading
from typing import Callable, Optional

from visionmate.core.platform_utils import (
    has_android_permission,
    is_android,
    request_android_permissions,
    run_on_android_ui_thread,
)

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
                transcript = self._listen_android(timeout, on_status=on_status)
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
            txt = recognizer.recognize_google(audio, language=self.language)
            if txt and self.language.lower().startswith("hi"):
                from visionmate.voice.intent_parser import IntentParser, VoiceIntent

                if IntentParser().parse(txt).intent == VoiceIntent.UNKNOWN:
                    try:
                        en_txt = recognizer.recognize_google(audio, language="en-IN")
                        if en_txt and IntentParser().parse(en_txt).intent != VoiceIntent.UNKNOWN:
                            return en_txt
                    except Exception:
                        pass
            return txt
        except sr.RequestError:
            try:
                return recognizer.recognize_sphinx(audio)
            except Exception as exc:
                raise RuntimeError("Speech service unreachable (check internet connection)") from exc
        except sr.UnknownValueError:
            if self.language.lower().startswith("hi"):
                try:
                    return recognizer.recognize_google(audio, language="en-IN")
                except Exception:
                    return ""
            return ""

    @staticmethod
    def recognize_android_once(
        language: str = "en-US",
        timeout: float = 5.5,
        offline_only: bool = False,
        cancel_event: Optional[threading.Event] = None,
        on_status: Optional[Callable[[str], None]] = None,
    ) -> tuple[str, Optional[str], Optional[int]]:
        """Run one non-popup turn using native android.speech.SpeechRecognizer on UI thread.

        Returns ``(transcript, fatal_error, error_code)``.
        Silence/timeout returns ``("", None, code)`` so callers can distinguish it cleanly.
        """
        import time
        from jnius import PythonJavaClass, autoclass, java_method  # type: ignore

        if not has_android_permission("RECORD_AUDIO"):
            run_on_android_ui_thread(lambda: request_android_permissions(), wait=False)
            return ("", "Microphone permission required. Please allow microphone access.", 9)

        PythonActivity = autoclass("org.kivy.android.PythonActivity")
        act = PythonActivity.mActivity
        if act is None:
            return ("", "Android activity unavailable", -1)

        SpeechRecognizer = autoclass("android.speech.SpeechRecognizer")
        if not bool(run_on_android_ui_thread(lambda: SpeechRecognizer.isRecognitionAvailable(act), wait=True)):
            return ("", "recognition_service_unavailable", -2)

        RecognizerIntent = autoclass("android.speech.RecognizerIntent")
        Intent = autoclass("android.content.Intent")

        done_event = threading.Event()
        state: dict[str, object] = {
            "text": "",
            "partial": "",
            "error_code": None,
            "sr": None,
            "listener": None,
        }

        def _start_on_ui() -> None:
            class _VMRecognitionListener(PythonJavaClass):
                __javainterfaces__ = ["android/speech/RecognitionListener"]
                __javacontext__ = "app"

                @java_method("(Landroid/os/Bundle;)V")
                def onReadyForSpeech(self, _params) -> None:
                    if on_status:
                        try:
                            on_status("Listening... Speak now.")
                        except Exception:
                            pass

                @java_method("()V")
                def onBeginningOfSpeech(self) -> None:
                    pass

                @java_method("(F)V")
                def onRmsChanged(self, _rmsdB: float) -> None:
                    pass

                @java_method("([B)V")
                def onBufferReceived(self, _buffer) -> None:
                    pass

                @java_method("()V")
                def onEndOfSpeech(self) -> None:
                    if on_status:
                        try:
                            on_status("Recognizing speech...")
                        except Exception:
                            pass

                @java_method("(I)V")
                def onError(self, error: int) -> None:
                    state["error_code"] = int(error)
                    done_event.set()

                @java_method("(Landroid/os/Bundle;)V")
                def onResults(self, results) -> None:
                    try:
                        if results is not None:
                            matches = results.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)
                            if matches and matches.size() > 0:
                                state["text"] = str(matches.get(0) or "").strip()
                    except Exception:
                        pass
                    done_event.set()

                @java_method("(Landroid/os/Bundle;)V")
                def onPartialResults(self, partial_results) -> None:
                    try:
                        if partial_results is not None:
                            matches = partial_results.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)
                            if matches and matches.size() > 0:
                                state["partial"] = str(matches.get(0) or "").strip()
                    except Exception:
                        pass

                @java_method("(ILandroid/os/Bundle;)V")
                def onEvent(self, _event_type: int, _params) -> None:
                    pass

            listener = _VMRecognitionListener()
            sr_inst = SpeechRecognizer.createSpeechRecognizer(act)
            sr_inst.setRecognitionListener(listener)

            intent = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
            intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
            intent.putExtra(RecognizerIntent.EXTRA_CALLING_PACKAGE, str(act.getPackageName()))
            intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE, language)
            intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE_PREFERENCE, language)
            intent.putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, True)
            intent.putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 3)
            if offline_only:
                intent.putExtra(RecognizerIntent.EXTRA_PREFER_OFFLINE, True)

            state["listener"] = listener
            state["sr"] = sr_inst
            state["intent"] = intent
            sr_inst.startListening(intent)

        try:
            run_on_android_ui_thread(_start_on_ui, wait=True, timeout=5.0)
            deadline = time.monotonic() + max(3.5, timeout + 3.0)
            while not done_event.is_set() and time.monotonic() < deadline:
                if cancel_event is not None and cancel_event.is_set():
                    try:
                        sr_inst = state.get("sr")
                        if sr_inst is not None:
                            run_on_android_ui_thread(lambda: sr_inst.cancel(), wait=False)
                    except Exception:
                        pass
                    return ("", None, None)
                done_event.wait(timeout=0.12)

            text = str(state.get("text") or state.get("partial") or "").strip()
            if text:
                return (text, None, None)

            err_code = state.get("error_code")
            if err_code is None:
                return ("", None, 6)
            code = int(err_code)  # type: ignore[arg-type]
            if code in (6, 7):  # ERROR_SPEECH_TIMEOUT / ERROR_NO_MATCH
                return ("", None, code)
            if code == 8:  # ERROR_RECOGNIZER_BUSY
                return ("", "busy", code)
            if code == 9:
                return ("", "Microphone permission required. Please allow microphone access.", code)
            if code in (1, 2):
                return ("", "Speech recognition network unavailable (check connection or offline voice pack).", code)
            if code == 3:
                return ("", "Microphone audio capture error.", code)
            return ("", f"Android speech error ({code})", code)
        finally:
            sr_inst = state.get("sr")
            if sr_inst is not None:
                def _cleanup_sr() -> None:
                    try:
                        sr_inst.cancel()
                    except Exception:
                        pass
                    try:
                        sr_inst.destroy()
                    except Exception:
                        pass

                try:
                    run_on_android_ui_thread(_cleanup_sr, wait=True, timeout=2.0)
                except Exception:
                    pass
            state.clear()

    def _listen_android(
        self,
        timeout: float,
        on_status: Optional[Callable[[str], None]] = None,
    ) -> str:
        """Use native in-process Android SpeechRecognizer first, falling back to RecognizerIntent."""
        text, fatal_error, _code = self.recognize_android_once(
            language=self.language,
            timeout=timeout,
            offline_only=self.offline_only,
            on_status=on_status,
        )
        if text:
            return text
        if fatal_error == "recognition_service_unavailable":
            return self._listen_android_intent(timeout)
        if fatal_error and fatal_error != "busy":
            raise RuntimeError(fatal_error)
        return ""

    def _listen_android_intent(self, timeout: float) -> str:
        """Fallback popup Android RecognizerIntent if in-process SpeechRecognizer is absent."""
        try:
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

            has_handler = bool(
                run_on_android_ui_thread(lambda: intent.resolveActivity(act.getPackageManager()) is not None, wait=True)
            )
            if not has_handler:
                raise RuntimeError(
                    "Google Speech Recognition app/service is not enabled on this phone. Please type a command or use quick buttons."
                )

            done_event = threading.Event()
            captured: list[str] = []
            req_code = 4091

            def _on_activity_result(request_code: int, _result_code: int, data) -> None:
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

            def _launch() -> None:
                activity.bind(on_activity_result=_on_activity_result)
                act.startActivityForResult(intent, req_code)

            run_on_android_ui_thread(_launch, wait=True, timeout=5.0)
            if not done_event.wait(timeout=max(10.0, timeout + 5.0)):
                try:
                    activity.unbind(on_activity_result=_on_activity_result)
                except Exception:
                    pass
            return captured[0] if captured else ""
        except Exception as exc:
            raise RuntimeError(f"Android speech recognition failed: {exc}") from exc
