"""Main KivyMD mobile application class for VisionMate."""

from __future__ import annotations

import threading

from kivy.clock import Clock
from kivy.core.window import Window
from kivy.uix.screenmanager import NoTransition, ScreenManager
from kivymd.app import MDApp

from visionmate.config.constants import APP_NAME
from visionmate.core.haptics import HapticPattern
from visionmate.core.platform_utils import get_asset_path, is_android, request_android_permissions
from visionmate.services import AssistantCoordinator
from visionmate.ui.screens import (
    CurrencyScanScreen,
    EmergencyScreen,
    HomeDashboardScreen,
    LiveDetectionScreen,
    LoginScreen,
    NavigationScreen,
    ObjectFinderScreen,
    OCRReadingScreen,
    OnboardingScreen,
    PeopleFacesScreen,
    SettingsScreen,
    SplashScreen,
    VoiceAssistantScreen,
)
from visionmate.voice import SpeechPriority, VoiceIntent


class VisionMateApp(MDApp):
    """Root KivyMD application orchestrating 11 accessible screens and voice routing."""

    def __init__(self, coordinator: AssistantCoordinator | None = None, **kwargs) -> None:
        super().__init__(**kwargs)
        self.title = APP_NAME
        icon_path = get_asset_path("icons", "app_icon.png")
        if icon_path.exists():
            self.icon = str(icon_path)
        self.coordinator = coordinator or AssistantCoordinator()
        self.sm: ScreenManager | None = None
        self._voice_session_active = False
        self._silent_turns = 0

    def build(self):
        if is_android():
            self._disable_kivymd_fbo_ripple()
        self.theme_cls.theme_style = "Dark"
        self.theme_cls.primary_palette = "Cyan"

        if not is_android():
            Window.size = (410, 780)
        Window.softinput_mode = "below_target"

        request_android_permissions()
        self.coordinator.audio_cues.ensure_sound_assets()
        self.coordinator.on_screen_change_requested = lambda scr: Clock.schedule_once(
            lambda _dt: self.navigate_to(scr)
        )

        self.sm = ScreenManager(transition=NoTransition())
        self.sm.bind(current=lambda _inst, val: setattr(self.coordinator, "current_screen", str(val)))
        screens = (
            SplashScreen(self.coordinator, self, name="splash"),
            OnboardingScreen(self.coordinator, self, name="onboarding"),
            LoginScreen(self.coordinator, self, name="login"),
            HomeDashboardScreen(self.coordinator, self, name="home"),
            LiveDetectionScreen(self.coordinator, self, name="live_detection"),
            OCRReadingScreen(self.coordinator, self, name="ocr"),
            VoiceAssistantScreen(self.coordinator, self, name="voice_assistant"),
            ObjectFinderScreen(self.coordinator, self, name="object_finder"),
            NavigationScreen(self.coordinator, self, name="navigation"),
            CurrencyScanScreen(self.coordinator, self, name="currency"),
            PeopleFacesScreen(self.coordinator, self, name="people"),
            EmergencyScreen(self.coordinator, self, name="emergency"),
            SettingsScreen(self.coordinator, self, name="settings"),
        )
        for scr in screens:
            self.sm.add_widget(scr)

        self.sm.current = "splash"
        return self.sm

    def on_start(self) -> None:
        # Start hands-free 'Hey Vision' / 'Speak' wake-word listener immediately (no tap needed!)
        if not self.coordinator.tts.headless:
            Clock.schedule_once(lambda _dt: self.coordinator.ocr_engine.preload_async(), 1.0)
            self.coordinator.wake_word.on_wake = self._on_wake_word_detected
            self.coordinator.wake_word.on_command = self._on_active_voice_command
            self.coordinator.wake_word.on_stop = lambda: Clock.schedule_once(
                lambda _dt: self._on_stop_word_detected()
            )
            if self.coordinator.settings_mgr.settings.wake_word_enabled:
                Clock.schedule_once(lambda _dt: self.coordinator.wake_word.start(), 0.4)

    @staticmethod
    def _disable_kivymd_fbo_ripple() -> None:
        """Disable KivyMD 2.0 FBO/shader ripple on Android GLES to prevent touch surface crashes."""
        try:
            from kivymd.uix.behaviors.ripple_behavior import M3CommonRipple

            def _noop_fbo(self, *_args, **_kwargs) -> None:
                self.fbo = None
                self.ripple_effect = False

            M3CommonRipple.init_fbos = _noop_fbo
            M3CommonRipple.call_ripple_animation_methods = lambda self, *a, **kw: None
            M3CommonRipple.lay_canvas_instructions = lambda self, *a, **kw: None
            M3CommonRipple.start_ripple = lambda self, *a, **kw: None
            M3CommonRipple.finish_ripple = lambda self, *a, **kw: None
            M3CommonRipple._update_uniforms = lambda self, *a, **kw: None
            M3CommonRipple.anim_complete = lambda self, *a, **kw: None
        except Exception:
            pass

    def on_pause(self) -> bool:
        self.coordinator.camera.pause()
        self.coordinator.wake_word.pause(wait_release_s=0.4)
        return True

    def on_resume(self) -> None:
        self.coordinator.apply_settings_to_subsystems()
        if self.sm is not None and self.sm.current in (
            "live_detection",
            "ocr",
            "object_finder",
            "navigation",
            "currency",
            "people",
        ):
            self.coordinator.camera.resume()
        if not self._voice_session_active and self.coordinator.settings_mgr.settings.wake_word_enabled:
            self.coordinator.wake_word.resume()

    def _on_stop_word_detected(self) -> None:
        self._voice_session_active = False
        self.coordinator.wake_word.set_active_mode(False)
        msg = self.coordinator.stop_voice_commands()
        self._notify_current_screen_status(msg)
        threading.Thread(target=self._resume_wake_after_tts, daemon=True).start()

    def _resume_wake_after_tts(self) -> None:
        self.coordinator.tts.wait_until_idle(timeout_s=4.0)
        if not self._voice_session_active and self.coordinator.settings_mgr.settings.wake_word_enabled:
            self.coordinator.wake_word.set_active_mode(False)
            self.coordinator.wake_word.resume()

    def _on_active_voice_command(self, text: str) -> None:
        """Execute a spoken command inside Active Voice Mode off the WakeWord thread."""
        if not self._voice_session_active:
            return
        self.coordinator.wake_word.pause()

        def _run_cmd() -> None:
            Clock.schedule_once(lambda _dt: self._notify_current_screen_status(f"Heard: {text}"))
            parsed, reply = self.coordinator.handle_voice_command(text)
            Clock.schedule_once(lambda _dt: self._notify_current_screen_status(reply))
            if parsed.intent == VoiceIntent.STOP_VOICE:
                self._voice_session_active = False
                self.coordinator.wake_word.set_active_mode(False)
                self._resume_wake_after_tts()
            else:
                self.coordinator.tts.wait_until_idle(timeout_s=8.0)
                if self._voice_session_active and self.coordinator.wake_word.is_running:
                    self.coordinator.wake_word.set_active_mode(True)
                    self.coordinator.wake_word.resume()

        threading.Thread(target=_run_cmd, daemon=True).start()

    def _on_wake_word_detected(self, trailing_command: str) -> None:
        """Triggered automatically without any tap when predefined wake word is spoken."""
        if self._voice_session_active:
            return
        self._voice_session_active = True
        self.coordinator.enable_voice_assistant()
        self._silent_turns = 0

        def _enter_active_mode() -> None:
            self.coordinator.wake_word.pause(wait_release_s=0.8)
            # Pre-open camera immediately when wake word ("Hey Vision" / "Speak") is spoken
            self.coordinator.camera.start_async()
            self.coordinator.haptics.vibrate(HapticPattern.SUCCESS)
            Clock.schedule_once(
                lambda _dt: self._notify_current_screen_status(
                    f"Voice Assistant ENABLED -> {trailing_command}"
                    if trailing_command
                    else "Voice Assistant ENABLED — Camera ready, you can speak now (say 'Stop' to disable)."
                )
            )
            self.coordinator.tts.speak_and_wait(
                "Voice Assistant enabled. You can speak now.",
                priority=SpeechPriority.HIGH,
                interrupt=True,
                timeout_s=2.8,
            )
            self.coordinator.audio_cues.play("ready")

            if trailing_command:
                parsed, reply = self.coordinator.handle_voice_command(trailing_command)
                Clock.schedule_once(lambda _dt: self._notify_current_screen_status(reply))
                if parsed.intent == VoiceIntent.STOP_VOICE:
                    self._voice_session_active = False
                    self.coordinator.wake_word.set_active_mode(False)
                    self._resume_wake_after_tts()
                    return
                self.coordinator.tts.wait_until_idle(timeout_s=8.0)

            if self._voice_session_active:
                self.coordinator.wake_word.set_active_mode(True)
                self.coordinator.wake_word.resume()

        threading.Thread(target=_enter_active_mode, daemon=True).start()

    def navigate_to(self, screen_name: str) -> None:
        if self.sm is None or not self.sm.has_screen(screen_name):
            return
        if self.sm.current != screen_name:
            self.sm.current = screen_name
        elif screen_name == "home":
            home_scr = self.sm.get_screen("home")
            if getattr(home_scr, "_view_sm", None) is not None and home_scr._view_sm.current == "landing":
                home_scr._show_dashboard()

    def _notify_current_screen_status(self, message: str) -> None:
        if self.sm is None:
            return
        scr = self.sm.current_screen
        if hasattr(scr, "set_status_message"):
            scr.set_status_message(message)

    def trigger_voice_listening(self, from_wake_word: bool = False) -> None:
        """Enable Voice Assistant with spoken approval and capture voice commands off UI thread."""
        if self.coordinator.speech_recognizer.is_listening:
            self._notify_current_screen_status("Voice Assistant ENABLED — Listening now.")
            return

        self._voice_session_active = True
        self.coordinator.enable_voice_assistant()
        self._silent_turns = 0
        self.coordinator.haptics.vibrate(HapticPattern.SUCCESS)
        self._notify_current_screen_status("Voice Assistant ENABLED — You can speak now (say 'Stop' to disable).")

        def _approve_and_start() -> None:
            use_stream = self.coordinator.wake_word.is_running
            self.coordinator.wake_word.pause(wait_release_s=1.0)
            self.coordinator.tts.speak_and_wait(
                "Voice Assistant enabled. You can speak now.",
                priority=SpeechPriority.HIGH,
                interrupt=True,
                timeout_s=2.8,
            )
            self.coordinator.audio_cues.play("ready")
            if use_stream:
                self.coordinator.wake_word.set_active_mode(True)
                self.coordinator.wake_word.resume()
            else:
                self._listen_next_active_command()

        threading.Thread(target=_approve_and_start, daemon=True).start()

    def _listen_next_active_command(self) -> None:
        """Continuous hands-free command capture while active voice mode is ON until user says 'Stop'."""
        if not self._voice_session_active:
            self._resume_wake_after_tts()
            return

        def _on_status(status: str) -> None:
            Clock.schedule_once(lambda _dt: self._notify_current_screen_status(status))

        def _on_text(text: str) -> None:
            self._silent_turns = 0
            Clock.schedule_once(lambda _dt: self._notify_current_screen_status(f"Heard: {text}"))

            def _exec() -> None:
                parsed, reply = self.coordinator.handle_voice_command(text)
                Clock.schedule_once(lambda _dt: self._notify_current_screen_status(reply))
                if parsed.intent == VoiceIntent.STOP_VOICE:
                    self._voice_session_active = False
                    self._resume_wake_after_tts()
                elif self._voice_session_active:
                    self.coordinator.tts.wait_until_idle(timeout_s=6.0)
                    if self._voice_session_active:
                        self.coordinator.audio_cues.play("tap")
                        self._listen_next_active_command()

            threading.Thread(target=_exec, daemon=True).start()

        def _on_err(err: str) -> None:
            self._silent_turns += 1
            if not self._voice_session_active or self._silent_turns >= 3:
                self._voice_session_active = False
                Clock.schedule_once(
                    lambda _dt: self._notify_current_screen_status("Voice standby. Say 'Speak' when ready.")
                )
                self._resume_wake_after_tts()
                return

            Clock.schedule_once(lambda _dt: self._notify_current_screen_status("Listening... Say a command or 'Stop'."))
            self._listen_next_active_command()

        started = self.coordinator.speech_recognizer.listen_async(
            on_result=_on_text,
            on_error=_on_err,
            on_status=_on_status,
            timeout=5.0,
            phrase_time_limit=6.0,
        )
        if not started:
            self._voice_session_active = False
            self._resume_wake_after_tts()

    def on_stop(self) -> None:
        self.coordinator.shutdown()
