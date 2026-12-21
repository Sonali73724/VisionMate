"""Central application coordinator connecting camera, AI engines, voice, haptics, and UI."""

from __future__ import annotations

import logging
import threading
import time
from typing import Callable, Optional

import numpy as np

from visionmate.ai import (
    CurrencyRecognizer,
    CurrencyResult,
    Detection,
    FaceAwarenessEngine,
    FaceAwarenessResult,
    NavigationInstruction,
    ObjectDetector,
    ObjectSearchEngine,
    ObstacleAlert,
    ObstacleDetector,
    OCREngine,
    OCRResult,
    SearchGuidance,
)
from visionmate.config import APP_NAME, SAFETY_DISCLAIMER, SettingsManager
from visionmate.core import (
    AudioCuePlayer,
    CameraManager,
    HapticFeedback,
    HapticPattern,
    get_app_data_dir,
)
from visionmate.services.auth_service import AuthService
from visionmate.services.emergency_service import EmergencyService, SOSDispatchResult
from visionmate.services.navigation_service import NavigationService
from visionmate.voice import (
    IntentParser,
    ParsedIntent,
    SpeechPriority,
    SpeechRecognizerService,
    TTSEngine,
    VoiceIntent,
    WakeWordListener,
)

logger = logging.getLogger(__name__)


class AssistantCoordinator:
    """Thread-safe service hub powering every screen and voice command in VisionMate."""

    def __init__(
        self,
        data_dir=None,
        headless_tts: bool = False,
        custom_detector: Optional[ObjectDetector] = None,
    ) -> None:
        self.data_dir = data_dir or get_app_data_dir()
        self.settings_mgr = SettingsManager(self.data_dir / "settings.json")
        s = self.settings_mgr.settings

        self.auth = AuthService(self.data_dir / "users.json")
        self.haptics = HapticFeedback(enabled=s.vibration_enabled)
        self.audio_cues = AudioCuePlayer(enabled=s.audio_cues_enabled)
        self.tts = TTSEngine(
            rate=s.speech_rate,
            volume=s.speech_volume,
            language=s.language,
            headless=headless_tts,
        )
        self.speech_recognizer = SpeechRecognizerService(
            language=s.language,
            offline_only=s.offline_only_mode,
        )
        self.wake_word = WakeWordListener(
            wake_word=s.wake_word,
            language=s.language,
            enabled=s.wake_word_enabled,
            offline_only=s.offline_only_mode,
            is_busy_fn=lambda: (
                self.speech_recognizer.is_listening
                or self.tts.is_in_echo_cooldown(0.55)
            ),
        )
        self.voice_assistant_enabled: bool = False
        self.intent_parser = IntentParser()

        self.camera = CameraManager(
            camera_index=s.camera_index,
            capture_fps=4.0 if s.battery_saver_mode else max(8.0, s.detection_fps * 2),
        )
        self.camera.set_orientation(
            mirror_horizontal=s.camera_mirror,
            rotation_deg=s.camera_rotation_deg,
        )
        self.object_detector = custom_detector or ObjectDetector(
            confidence_threshold=s.detection_confidence,
        )
        self.obstacle_detector = ObstacleDetector(
            warning_distance_m=s.obstacle_warning_distance_m,
        )
        self.ocr_engine = OCREngine()
        self.currency_recognizer = CurrencyRecognizer(ocr_engine=self.ocr_engine)
        self.face_awareness = FaceAwarenessEngine(consent_store_dir=self.data_dir / "face_consent")
        self.object_search = ObjectSearchEngine()
        self.emergency = EmergencyService(contacts_path=self.data_dir / "emergency_contacts.json")
        self.navigation = NavigationService(location_provider=self.emergency.get_current_location)

        self._lock = threading.RLock()
        self._last_detections: list[Detection] = []
        self._last_alert: Optional[ObstacleAlert] = None
        self._last_spoken_scene_at: float = 0.0
        self._last_spoken_alert_at: float = 0.0
        self._active_search_target: str = ""
        self._suppress_next_screen_intro: bool = False
        self._action_epoch: int = 0
        self.current_screen: str = "splash"

        # Optional UI callbacks
        self.on_screen_change_requested: Optional[Callable[[str], None]] = None
        self.on_assistant_message: Optional[Callable[[str], None]] = None

    def apply_settings_to_subsystems(self) -> None:
        s = self.settings_mgr.settings
        self.tts.configure(rate=s.speech_rate, volume=s.speech_volume, language=s.language)
        self.haptics.set_enabled(s.vibration_enabled)
        self.audio_cues.set_enabled(s.audio_cues_enabled)
        self.object_detector.set_confidence_threshold(s.detection_confidence)
        self.obstacle_detector.set_thresholds(s.obstacle_warning_distance_m)
        self.speech_recognizer.set_language(s.language)
        self.speech_recognizer.set_offline_only(s.offline_only_mode)
        self.wake_word.configure(
            enabled=s.wake_word_enabled,
            language=s.language,
            offline_only=s.offline_only_mode,
            wake_word=s.wake_word,
        )
        effective_fps = 3.0 if s.battery_saver_mode else s.detection_fps
        self.camera.set_capture_fps(max(3.0, effective_fps * 2))
        self.camera.set_orientation(
            mirror_horizontal=s.camera_mirror,
            rotation_deg=s.camera_rotation_deg,
        )

    def speak(
        self,
        text: str,
        priority: SpeechPriority = SpeechPriority.NORMAL,
        interrupt: bool = False,
        long_reading: bool = False,
    ) -> None:
        self.tts.speak(text, priority=priority, interrupt=interrupt, long_reading=long_reading)
        if self.on_assistant_message:
            try:
                self.on_assistant_message(text)
            except Exception:
                pass

    @property
    def active_search_target(self) -> str:
        return self._active_search_target

    def cancel_active_operations(self, pause_camera: bool = False) -> None:
        """Abort any in-flight scan announcement and stop ongoing module speech."""
        self._action_epoch += 1
        self.tts.stop()
        if pause_camera:
            self.camera.pause()

    def consume_suppress_screen_intro(self) -> bool:
        if self._suppress_next_screen_intro:
            self._suppress_next_screen_intro = False
            return True
        return False

    def _request_screen(self, screen_name: str, suppress_intro: bool = False) -> None:
        if suppress_intro:
            self._suppress_next_screen_intro = True
        if self.on_screen_change_requested:
            self.on_screen_change_requested(screen_name)

    def _get_frame_or_notify(self) -> Optional[np.ndarray]:
        return self.camera.wait_for_fresh_frame(timeout_s=3.0)

    # ------------------------------------------------------------------
    # Real-time Vision & Assistive Actions
    # ------------------------------------------------------------------
    def run_live_frame_analysis(
        self,
        frame: Optional[np.ndarray] = None,
        announce_changes: bool = True,
    ) -> tuple[list[Detection], ObstacleAlert]:
        """Run object + obstacle detection on a frame with cooldown-gated voice alerts."""
        epoch = self._action_epoch
        target_frame = frame if frame is not None else self._get_frame_or_notify()
        if target_frame is None or epoch != self._action_epoch:
            empty_alert = self.obstacle_detector.analyze(np.zeros((10, 10, 3), dtype=np.uint8), [])
            return [], empty_alert

        detections = self.object_detector.detect(target_frame)
        alert = self.obstacle_detector.analyze(target_frame, detections)
        with self._lock:
            self._last_detections = detections
            self._last_alert = alert

        if epoch != self._action_epoch:
            return detections, alert

        now = time.monotonic()
        if alert.risk_level in ("danger", "caution"):
            if alert.should_vibrate:
                pattern = HapticPattern.DANGER if alert.risk_level == "danger" else HapticPattern.CAUTION
                self.haptics.vibrate(pattern)
            if announce_changes and (now - self._last_spoken_alert_at >= 2.8):
                self._last_spoken_alert_at = now
                self.audio_cues.play("danger" if alert.risk_level == "danger" else "warning")
                self.speak(
                    alert.spoken_message,
                    priority=SpeechPriority.CRITICAL if alert.risk_level == "danger" else SpeechPriority.HIGH,
                    interrupt=(alert.risk_level == "danger"),
                )
        elif announce_changes and detections and (now - self._last_spoken_scene_at >= 4.0):
            self._last_spoken_scene_at = now
            self.speak(detections[0].to_speech(), priority=SpeechPriority.NORMAL)

        return detections, alert

    def describe_surroundings(self, frame: Optional[np.ndarray] = None) -> str:
        epoch = self._action_epoch
        target_frame = frame if frame is not None else self._get_frame_or_notify()
        if epoch != self._action_epoch:
            return ""
        if target_frame is None:
            msg = "Camera is not active yet. Starting camera or please allow camera access."
            self.speak(msg, priority=SpeechPriority.HIGH, interrupt=True)
            return msg

        detections, alert = self.run_live_frame_analysis(target_frame, announce_changes=False)
        if epoch != self._action_epoch:
            return ""
        if not detections:
            if alert.risk_level != "safe":
                self.speak(alert.spoken_message, priority=SpeechPriority.HIGH, interrupt=True)
                return alert.spoken_message
            msg = "No specific objects clearly identified in front of you right now."
            self.speak(msg, priority=SpeechPriority.HIGH, interrupt=True)
            return msg

        limit = 2 if self.settings_mgr.settings.verbosity == "brief" else 4
        sentences = [d.to_speech() for d in detections[:limit]]
        if alert.risk_level != "safe":
            sentences.insert(0, alert.spoken_message)

        # If known faces are saved with consent and a person/face is visible, call them by name & reaction
        if (
            self.settings_mgr.settings.face_recognition_consent
            and self.face_awareness.list_enrolled_contacts()
            and any(d.label == "person" for d in detections)
        ):
            labeled = self.face_awareness.label_faces_with_expressions(target_frame, consent_enabled=True)
            for _box, person_name, direction, expr in labeled:
                if person_name:
                    pos = "in front of you" if direction == "center" else f"on your {direction}"
                    sentences.insert(0, f"{person_name} is {pos}. Looks {expr}.")

        summary = " ".join(sentences)
        now = time.monotonic()
        self._last_spoken_scene_at = now
        self._last_spoken_alert_at = now
        if epoch == self._action_epoch:
            self.speak(summary, priority=SpeechPriority.HIGH, interrupt=True)
        return summary

    def check_obstacles(self, frame: Optional[np.ndarray] = None) -> ObstacleAlert:
        epoch = self._action_epoch
        target_frame = frame if frame is not None else self._get_frame_or_notify()
        if target_frame is None:
            alert = ObstacleAlert(
                "safe", "none", "center", 5.0,
                "Camera unavailable.",
                "Camera frame unavailable. Cannot check obstacles.",
                False,
            )
            if epoch == self._action_epoch:
                self.speak(alert.spoken_message, priority=SpeechPriority.HIGH, interrupt=True)
            return alert

        detections = self.object_detector.detect(target_frame)
        alert = self.obstacle_detector.analyze(target_frame, detections)
        if epoch == self._action_epoch:
            if alert.should_vibrate:
                self.haptics.vibrate(HapticPattern.DANGER if alert.risk_level == "danger" else HapticPattern.CAUTION, force=True)
            self._last_spoken_alert_at = time.monotonic()
            self.speak(
                alert.spoken_message,
                priority=SpeechPriority.CRITICAL if alert.risk_level == "danger" else SpeechPriority.HIGH,
                interrupt=True,
            )
        return alert

    def read_text_from_frame(self, frame: Optional[np.ndarray] = None) -> OCRResult:
        epoch = self._action_epoch
        target_frame = frame if frame is not None else self._get_frame_or_notify()
        if epoch != self._action_epoch:
            return OCRResult("", 0.0, "cancelled", 0, [])
        if target_frame is None:
            res = OCRResult("", 0.0, "none", 0, ["Camera frame unavailable."])
            self.speak("Camera frame unavailable. Point the camera at the text and try again.", SpeechPriority.HIGH, True)
            return res

        self.audio_cues.play("tap")
        res = self.ocr_engine.read_text(target_frame)
        if epoch != self._action_epoch:
            return res
        if res.text:
            self.haptics.vibrate(HapticPattern.SUCCESS)
            self.speak(res.text, priority=SpeechPriority.HIGH, interrupt=True, long_reading=True)
        else:
            msg = "No clear text detected. Hold the camera steady about 25 centimeters away with good lighting."
            self.speak(msg, priority=SpeechPriority.HIGH, interrupt=True)
        return res

    def recognize_currency_from_frame(self, frame: Optional[np.ndarray] = None) -> CurrencyResult:
        epoch = self._action_epoch
        target_frame = frame if frame is not None else self._get_frame_or_notify()
        pref = self.settings_mgr.settings.preferred_currency
        if epoch != self._action_epoch:
            return CurrencyResult(pref, "unknown", 0.0, False, "")
        if target_frame is None:
            res = CurrencyResult(pref, "unknown", 0.0, False, "Camera frame unavailable. Please activate the camera first.")
            self.speak(res.spoken_message, SpeechPriority.HIGH, True)
            return res

        res = self.currency_recognizer.recognize(target_frame, preferred_currency=pref)
        if epoch == self._action_epoch:
            self.haptics.vibrate(HapticPattern.SUCCESS if res.is_confident else HapticPattern.CAUTION)
            self.speak(res.spoken_message, priority=SpeechPriority.HIGH, interrupt=True)
        return res

    def analyze_faces_from_frame(self, frame: Optional[np.ndarray] = None) -> FaceAwarenessResult:
        epoch = self._action_epoch
        target_frame = frame if frame is not None else self._get_frame_or_notify()
        consent = self.settings_mgr.settings.face_recognition_consent
        if epoch != self._action_epoch:
            return FaceAwarenessResult(0, 0, [], [], consent, "")
        if target_frame is None:
            res = FaceAwarenessResult(0, 0, [], [], consent, "Camera frame unavailable.")
            self.speak(res.spoken_summary, SpeechPriority.HIGH, True)
            return res

        # If camera just spun up (first 1-2 exposure frames), wait briefly for a clearer settled frame
        if frame is None and self.face_awareness.list_enrolled_contacts() and self.camera._frame_count <= 2:
            time.sleep(0.32)
            settled, _ts = self.camera.get_latest_frame()
            if settled is not None:
                target_frame = settled

        detections = self.object_detector.detect(target_frame)
        res = self.face_awareness.analyze(target_frame, detections, consent_enabled=consent)
        if (
            frame is None
            and res.person_count > 0
            and not res.recognized_names
            and consent
            and self.face_awareness.list_enrolled_contacts()
        ):
            time.sleep(0.25)
            retry_frame, _ts = self.camera.get_latest_frame()
            if retry_frame is not None and epoch == self._action_epoch:
                retry_dets = self.object_detector.detect(retry_frame)
                retry_res = self.face_awareness.analyze(retry_frame, retry_dets, consent_enabled=consent)
                if retry_res.recognized_names:
                    res = retry_res

        if epoch == self._action_epoch:
            self.speak(res.spoken_summary, priority=SpeechPriority.HIGH, interrupt=True)
        return res

    def search_for_object(
        self,
        query: str,
        frame: Optional[np.ndarray] = None,
        speak_result: bool = True,
    ) -> SearchGuidance:
        epoch = self._action_epoch
        self._active_search_target = query
        target_frame = frame if frame is not None else self._get_frame_or_notify()
        if epoch != self._action_epoch:
            return SearchGuidance(query, self.object_search.resolve_target(query), False, None, "")
        if target_frame is None:
            guidance = SearchGuidance(query, self.object_search.resolve_target(query), False, None, "Camera frame unavailable.")
            if speak_result:
                self.speak(guidance.spoken_guidance, SpeechPriority.HIGH, True)
            return guidance

        detections = self.object_detector.detect(target_frame)
        guidance = self.object_search.search(query, detections)
        if epoch != self._action_epoch:
            return guidance
        if guidance.found:
            self.haptics.vibrate(HapticPattern.SUCCESS)
            self.audio_cues.play("detected")
        if speak_result:
            self.speak(guidance.spoken_guidance, priority=SpeechPriority.HIGH, interrupt=True)
        return guidance

    def get_navigation_guidance(self, frame: Optional[np.ndarray] = None) -> NavigationInstruction:
        epoch = self._action_epoch
        target_frame = frame if frame is not None else self._get_frame_or_notify()
        if epoch != self._action_epoch:
            return NavigationInstruction("", "clear", [], None, SAFETY_DISCLAIMER)
        if target_frame is None:
            nav = NavigationInstruction(
                "Camera unavailable. Please start the camera for visual pathway guidance.",
                "blocked",
                [],
                self.emergency.get_current_location(),
                SAFETY_DISCLAIMER,
            )
            self.speak(nav.primary_instruction, SpeechPriority.HIGH, True)
            return nav

        detections = self.object_detector.detect(target_frame)
        nav = self.navigation.analyze_navigation(target_frame, detections)
        if epoch == self._action_epoch:
            self.speak(nav.primary_instruction, priority=SpeechPriority.HIGH, interrupt=True)
        return nav

    # ------------------------------------------------------------------
    # Voice Command Routing
    # ------------------------------------------------------------------
    def handle_voice_command(self, transcript: str, frame: Optional[np.ndarray] = None) -> tuple[ParsedIntent, str]:
        """Parse and execute any natural-language user voice command."""
        parsed = self.intent_parser.parse(transcript)
        intent = parsed.intent

        if intent == VoiceIntent.DESCRIBE_SCENE:
            if frame is None:
                self._request_screen("live_detection", suppress_intro=True)
            return parsed, self.describe_surroundings(frame)

        if intent == VoiceIntent.DETECT_OBSTACLES:
            if frame is None:
                self._request_screen("live_detection", suppress_intro=True)
            alert = self.check_obstacles(frame)
            return parsed, alert.spoken_message

        if intent == VoiceIntent.READ_TEXT:
            if frame is None:
                self._request_screen("ocr", suppress_intro=True)
            res = self.read_text_from_frame(frame)
            return parsed, res.text or "No clear text detected."

        if intent == VoiceIntent.PAUSE_READING:
            self.tts.pause()
            return parsed, "Reading paused."

        if intent == VoiceIntent.RESUME_READING:
            self.tts.resume()
            return parsed, "Resuming reading."

        if intent == VoiceIntent.STOP_VOICE:
            msg = self.stop_voice_commands()
            return parsed, msg

        if intent == VoiceIntent.LOGOUT:
            msg = self.logout()
            return parsed, msg

        if intent == VoiceIntent.GUEST_LOGIN:
            self.settings_mgr.update(onboarding_completed=True, active_user="Guest")
            self._request_screen("home", suppress_intro=False)
            msg = "Signed in with accessible Guest Mode."
            self.speak(msg, priority=SpeechPriority.HIGH, interrupt=True)
            return parsed, msg

        if intent == VoiceIntent.LANGUAGE_SWITCH and parsed.setting_action:
            self.settings_mgr.update(language=parsed.setting_action)
            self.apply_settings_to_subsystems()
            msg = "Language changed to Hindi." if parsed.setting_action == "hi-IN" else "Language changed to English (US)."
            self.speak(msg, priority=SpeechPriority.HIGH, interrupt=True)
            return parsed, msg

        if intent == VoiceIntent.REPEAT_LAST:
            repeated = self.tts.repeat_last()
            return parsed, repeated

        if intent == VoiceIntent.FIND_OBJECT:
            self._active_search_target = parsed.target_object
            if frame is None:
                self._request_screen("object_finder", suppress_intro=True)
            guidance = self.search_for_object(parsed.target_object, frame)
            return parsed, guidance.spoken_guidance

        if intent == VoiceIntent.RECOGNIZE_CURRENCY:
            if frame is None:
                self._request_screen("currency", suppress_intro=True)
            res = self.recognize_currency_from_frame(frame)
            return parsed, res.spoken_message

        if intent == VoiceIntent.FACE_AWARENESS:
            if parsed.setting_action == "context_scan":
                cur = (self.current_screen or "").strip()
                if cur == "ocr":
                    res_ocr = self.read_text_from_frame(frame)
                    return parsed, res_ocr.text or "No clear text detected."
                if cur == "currency":
                    res_cur = self.recognize_currency_from_frame(frame)
                    return parsed, res_cur.spoken_message
                if cur == "live_detection":
                    return parsed, self.describe_surroundings(frame)
                if cur == "navigation":
                    nav = self.get_navigation_guidance(frame)
                    return parsed, nav.primary_instruction
                if cur == "object_finder" and self._active_search_target:
                    guidance = self.search_for_object(self._active_search_target, frame)
                    return parsed, guidance.spoken_guidance
            if frame is None:
                self._request_screen("people", suppress_intro=True)
            res = self.analyze_faces_from_frame(frame)
            return parsed, res.spoken_summary

        if intent == VoiceIntent.NAVIGATE:
            if frame is None:
                self._request_screen("navigation", suppress_intro=True)
            nav = self.get_navigation_guidance(frame)
            return parsed, nav.primary_instruction

        if intent == VoiceIntent.EMERGENCY_SOS:
            self.haptics.vibrate(HapticPattern.SOS, force=True)
            prompt = self.emergency.request_sos()
            self.speak(prompt, priority=SpeechPriority.CRITICAL, interrupt=True)
            if self.on_screen_change_requested:
                self.on_screen_change_requested("emergency")
            return parsed, prompt

        if intent == VoiceIntent.CONFIRM_SOS:
            if not self.emergency.is_pending_authorization:
                msg = "No SOS request is currently pending. Say Emergency SOS first if you need help."
                self.speak(msg, priority=SpeechPriority.HIGH, interrupt=True)
                return parsed, msg
            dispatch: SOSDispatchResult = self.emergency.confirm_and_send_sos(
                user_authorized=True,
                share_location=self.settings_mgr.settings.emergency_location_consent or True,
            )
            self.audio_cues.play("sos")
            self.speak(dispatch.message, priority=SpeechPriority.CRITICAL, interrupt=True)
            return parsed, dispatch.message

        if intent == VoiceIntent.CANCEL_SOS:
            msg = self.emergency.cancel_sos()
            self.speak(msg, priority=SpeechPriority.HIGH, interrupt=True)
            return parsed, msg

        if intent == VoiceIntent.SETTINGS_ADJUST:
            s = self.settings_mgr.settings
            if parsed.setting_action == "speech_faster":
                self.settings_mgr.update(speech_rate=min(2.0, s.speech_rate + 0.2))
                self.apply_settings_to_subsystems()
                msg = "Speaking faster now."
            elif parsed.setting_action == "speech_slower":
                self.settings_mgr.update(speech_rate=max(0.5, s.speech_rate - 0.2))
                self.apply_settings_to_subsystems()
                msg = "Speaking slower now."
            else:
                new_bs = not s.battery_saver_mode
                self.settings_mgr.update(battery_saver_mode=new_bs)
                self.apply_settings_to_subsystems()
                msg = f"Battery saver mode {'enabled' if new_bs else 'disabled'}."
            self.speak(msg, priority=SpeechPriority.HIGH, interrupt=True)
            return parsed, msg

        if intent == VoiceIntent.SWITCH_CAMERA:
            idx = 1 if parsed.setting_action == "front" else (0 if parsed.setting_action == "back" else None)
            msg = self.switch_camera(idx)
            return parsed, msg

        if intent == VoiceIntent.NAVIGATE_SCREEN and parsed.target_screen:
            target = parsed.target_screen
            camera_modules = ("live_detection", "ocr", "object_finder", "navigation", "currency", "people")
            auto_run = target in ("ocr", "currency", "live_detection", "navigation", "people") and (
                frame is not None or self.camera.get_latest_frame()[0] is not None or not self.tts.headless
            )
            if target in camera_modules:
                self.camera.start_async()
            elif target == "home":
                self.camera.pause()
            if target == "home":
                self.cancel_active_operations(pause_camera=True)
                self._request_screen("home", suppress_intro=False)
                msg = "Returning to home screen."
                if self.tts.headless:
                    self.speak(msg, priority=SpeechPriority.HIGH, interrupt=True)
                return parsed, msg

            self._request_screen(target, suppress_intro=auto_run)

            # Open the module AND immediately run its core action when running interactively or frame is available
            if auto_run:
                if target == "ocr":
                    res = self.read_text_from_frame(frame)
                    return parsed, res.text or "No clear text detected."
                if target == "currency":
                    res = self.recognize_currency_from_frame(frame)
                    return parsed, res.spoken_message
                if target == "live_detection":
                    return parsed, self.describe_surroundings(frame)
                if target == "navigation":
                    nav = self.get_navigation_guidance(frame)
                    return parsed, nav.primary_instruction
                if target == "people":
                    res = self.analyze_faces_from_frame(frame)
                    return parsed, res.spoken_summary

            msg = f"Opening {target.replace('_', ' ')} screen."
            self.speak(msg, priority=SpeechPriority.HIGH, interrupt=True)
            return parsed, msg

        if intent == VoiceIntent.HELP:
            msg = (
                f"{APP_NAME} commands: What is in front of me, Read this text, "
                "Find my water bottle, Detect obstacles, Check currency, Who is here, "
                "Navigate, Repeat, or Emergency SOS."
            )
            self.speak(msg, priority=SpeechPriority.HIGH, interrupt=True)
            return parsed, msg

        fallback = (
            f"I heard '{parsed.raw_text}', but I'm not sure how to help with that yet. "
            "Try saying: What is in front of me, Read this text, or Find a chair."
        )
        self.speak(fallback, priority=SpeechPriority.HIGH, interrupt=True)
        return parsed, fallback

    def switch_camera(self, camera_index: int | None = None) -> str:
        """Toggle or select Back (0) / Front (1) camera and announce cleanly."""
        new_idx = self.camera.switch_camera(camera_index)
        self.settings_mgr.update(camera_index=new_idx)
        label = "front camera" if new_idx == 1 else "back camera"
        msg = f"Switched to {label}."
        self.speak(msg, priority=SpeechPriority.HIGH, interrupt=True)
        return msg

    def enable_voice_assistant(self) -> str:
        """Mark Voice Assistant enabled after predefined wake word is spoken."""
        self.voice_assistant_enabled = True
        return "Voice Assistant enabled. You can speak now."

    def stop_voice_commands(self) -> str:
        """Disable active Voice Assistant mode and confirm it is turned off."""
        self.voice_assistant_enabled = False
        self.wake_word.pause()
        self.audio_cues.play("tap")
        msg = "Voice Assistant disabled. Say Hey Vision or Speak to enable again."
        self.speak(msg, priority=SpeechPriority.HIGH, interrupt=True)
        return msg

    def logout(self) -> str:
        """Sign out the active user, pause camera, and return to login screen."""
        self.camera.pause()
        self.emergency.cancel_sos()
        self.settings_mgr.update(active_user="")
        msg = "You have been logged out."
        self.speak(msg, priority=SpeechPriority.HIGH, interrupt=True)
        if self.on_screen_change_requested:
            self.on_screen_change_requested("login")
        return msg

    def shutdown(self) -> None:
        self.wake_word.stop()
        self.camera.stop()
        self.tts.shutdown()
