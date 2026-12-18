"""Screen 11: Accessibility, Language, Performance, Privacy, Currency, and Logout Settings."""

from __future__ import annotations

from kivy.clock import Clock
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.scrollview import ScrollView
from kivymd.uix.card import MDCard
from kivymd.uix.label import MDLabel
from kivymd.uix.selectioncontrol import MDSwitch
from kivymd.uix.slider import MDSlider

from visionmate.config.constants import SUPPORTED_CURRENCIES, SUPPORTED_LANGUAGES
from visionmate.core.haptics import HapticPattern
from visionmate.ui import theme
from visionmate.ui.widgets import VisionMateBaseScreen, make_button
from visionmate.voice import SpeechPriority


class SettingsScreen(VisionMateBaseScreen):
    screen_title = "Settings"
    spoken_intro = "Settings screen. Adjust speech speed, language, volume, vibration, privacy, or logout."

    def __init__(self, coordinator, app_ref, **kwargs) -> None:
        super().__init__(coordinator, app_ref, **kwargs)
        self._rate_lbl: MDLabel | None = None
        self._vol_lbl: MDLabel | None = None
        self._lang_lbl: MDLabel | None = None
        self._wake_lbl: MDLabel | None = None
        self._currency_lbl: MDLabel | None = None
        self._cam_lens_lbl: MDLabel | None = None
        self._account_lbl: MDLabel | None = None
        self._diag_lbl: MDLabel | None = None
        self._diag_clock = None
        self._rate_slider: MDSlider | None = None
        self._vol_slider: MDSlider | None = None
        self._switches: dict[str, MDSwitch] = {}

    def build_ui(self) -> None:
        s = self.coordinator.settings_mgr.settings
        root = BoxLayout(orientation="vertical", padding=dp(14), spacing=dp(10))
        root.add_widget(self.build_header("Accessibility & Settings"))

        scroll = ScrollView(do_scroll_x=False)
        col = BoxLayout(orientation="vertical", spacing=dp(12), size_hint_y=None)
        col.bind(minimum_height=col.setter("height"))

        # Diagnostics card (auto-sizing height so status never overlaps the button)
        diag_btn = make_button(
            text="Test Voice & Show Status",
            icon="volume-high",
            on_release=lambda *_: self._run_diagnostics(),
            bg_color=theme.ACCENT_CYAN,
            text_color=theme.TEXT_DARK,
            height_dp=46,
        )
        self._diag_lbl = MDLabel(
            text="TTS: checking... | Camera: ready",
            theme_text_color="Custom",
            text_color=theme.TEXT_SECONDARY,
            font_style="Body",
            role="small",
            size_hint_y=None,
        )
        self._diag_lbl.bind(texture_size=lambda inst, val: setattr(inst, "height", max(dp(28), val[1] + dp(6))))
        diag_card = MDCard(
            style="filled",
            theme_bg_color="Custom",
            md_bg_color=theme.BG_SURFACE,
            radius=theme.CARD_RADIUS,
            padding=dp(12),
            orientation="vertical",
            spacing=dp(10),
            size_hint_y=None,
            height=dp(110),
        )
        diag_card.bind(minimum_height=diag_card.setter("height"))
        diag_card.add_widget(self._diag_lbl)
        diag_card.add_widget(diag_btn)
        col.add_widget(diag_card)

        self._rate_lbl = MDLabel(
            text=f"Voice Speed: {s.speech_rate:.1f}x",
            theme_text_color="Custom",
            text_color=theme.TEXT_PRIMARY,
            bold=True,
            size_hint_y=None,
            height=dp(28),
        )
        self._rate_slider = MDSlider(min=0.5, max=2.0, value=s.speech_rate, step=0.1, size_hint_y=None, height=dp(44))
        self._rate_slider.bind(value=self._on_rate_change)
        col.add_widget(self._wrap_card([self._rate_lbl, self._rate_slider], height=96))

        # Speech Volume
        self._vol_lbl = MDLabel(
            text=f"Voice Volume: {int(s.speech_volume * 100)}%",
            theme_text_color="Custom",
            text_color=theme.TEXT_PRIMARY,
            bold=True,
            size_hint_y=None,
            height=dp(28),
        )
        self._vol_slider = MDSlider(min=0.1, max=1.0, value=s.speech_volume, step=0.1, size_hint_y=None, height=dp(44))
        self._vol_slider.bind(value=self._on_vol_change)
        col.add_widget(self._wrap_card([self._vol_lbl, self._vol_slider], height=96))

        # Language Selection (English & Hindi)
        self._lang_lbl = MDLabel(
            text=f"Language: {self._language_display_name(s.language)}",
            theme_text_color="Custom",
            text_color=theme.ACCENT_CYAN,
            bold=True,
            size_hint_y=None,
            height=dp(28),
        )
        lang_short_labels = {"en-US": "Eng (US)", "en-IN": "Eng (IN)", "hi-IN": "Hindi"}
        lang_row = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(48), spacing=dp(6))
        for label, code in SUPPORTED_LANGUAGES:
            short_txt = lang_short_labels.get(code, label)
            lang_row.add_widget(
                make_button(
                    text=short_txt,
                    on_release=lambda _b, l=label, c=code: self._set_language(l, c),
                    bg_color=theme.BG_SURFACE_ALT,
                    text_color=theme.TEXT_PRIMARY,
                    height_dp=42,
                    font_size_sp=12,
                    size_hint_x=1.0 / len(SUPPORTED_LANGUAGES),
                )
            )
        col.add_widget(self._wrap_card([self._lang_lbl, lang_row], height=104))

        # Predefined Wake Word Selector (Enable / Disable Voice Assistant)
        self._wake_lbl = MDLabel(
            text=f"Wake Word: '{s.wake_word.title()}' | 'Stop' to Disable",
            theme_text_color="Custom",
            text_color=theme.ACCENT_AMBER,
            bold=True,
            size_hint_y=None,
            height=dp(28),
        )
        wake_row = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(48), spacing=dp(6))
        for w_label, w_val in (("Hey Vision", "hey vision"), ("VisionMate", "visionmate"), ("Speak", "speak")):
            wake_row.add_widget(
                make_button(
                    text=w_label,
                    on_release=lambda _b, l=w_label, v=w_val: self._set_wake_word(l, v),
                    bg_color=theme.BG_SURFACE_ALT,
                    text_color=theme.TEXT_PRIMARY,
                    height_dp=42,
                    font_size_sp=12,
                    size_hint_x=1.0 / 3.0,
                )
            )
        col.add_widget(self._wrap_card([self._wake_lbl, wake_row], height=104))

        # Toggles
        toggles = [
            ("vibration_enabled", "Vibration Alerts", s.vibration_enabled),
            ("audio_cues_enabled", "Audio Chimes & Beeps", s.audio_cues_enabled),
            ("auto_speak_screen", "Auto-Announce Screens", s.auto_speak_screen),
            ("wake_word_enabled", "Hands-Free 'Speak' Wake Word", s.wake_word_enabled),
            ("battery_saver_mode", "Battery Saver Mode", s.battery_saver_mode),
            ("camera_mirror", "Mirror Camera Preview", s.camera_mirror),
            ("offline_only_mode", "Offline-Only Mode", s.offline_only_mode),
            ("face_recognition_consent", "Face Contact Consent", s.face_recognition_consent),
        ]
        for key, label, initial in toggles:
            row = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(52), spacing=dp(10))
            row.add_widget(
                MDLabel(
                    text=label,
                    theme_text_color="Custom",
                    text_color=theme.TEXT_PRIMARY,
                    bold=True,
                )
            )
            sw = MDSwitch()
            sw.active = initial
            sw.bind(active=lambda _inst, val, k=key, lbl=label: self._on_toggle(k, lbl, val))
            self._switches[key] = sw
            row.add_widget(sw)
            col.add_widget(self._wrap_card([row], height=74))

        # Preferred Currency selector
        self._currency_lbl = MDLabel(
            text=f"Preferred Currency: {s.preferred_currency}",
            theme_text_color="Custom",
            text_color=theme.ACCENT_CYAN,
            bold=True,
            size_hint_y=None,
            height=dp(28),
        )
        cur_row = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(48), spacing=dp(8))
        for code in SUPPORTED_CURRENCIES:
            cur_row.add_widget(
                make_button(
                    text=code,
                    on_release=lambda _b, c=code: self._set_currency(c),
                    bg_color=theme.BG_SURFACE_ALT,
                    text_color=theme.TEXT_PRIMARY,
                    height_dp=44,
                    size_hint_x=0.25,
                )
            )
        col.add_widget(self._wrap_card([self._currency_lbl, cur_row], height=104))

        # Camera Lens selector (Back vs Front)
        self._cam_lens_lbl = MDLabel(
            text=f"Camera Lens: {'Front (Selfie)' if s.camera_index == 1 else 'Back (Rear)'}",
            theme_text_color="Custom",
            text_color=theme.ACCENT_CYAN,
            bold=True,
            size_hint_y=None,
            height=dp(28),
        )
        cam_lens_row = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(48), spacing=dp(8))
        cam_lens_row.add_widget(
            make_button(
                text="Back Camera",
                icon="camera-rear",
                on_release=lambda *_: self._set_camera_lens(0),
                bg_color=theme.BG_SURFACE_ALT,
                text_color=theme.TEXT_PRIMARY,
                height_dp=44,
                font_size_sp=13,
                size_hint_x=0.5,
            )
        )
        cam_lens_row.add_widget(
            make_button(
                text="Front Camera",
                icon="camera-front",
                on_release=lambda *_: self._set_camera_lens(1),
                bg_color=theme.BG_SURFACE_ALT,
                text_color=theme.TEXT_PRIMARY,
                height_dp=44,
                font_size_sp=13,
                size_hint_x=0.5,
            )
        )
        col.add_widget(self._wrap_card([self._cam_lens_lbl, cam_lens_row], height=104))

        # Camera Angle / Rotation Selector
        self._rot_lbl = MDLabel(
            text=f"Camera Rotation: {s.camera_rotation_deg} deg",
            theme_text_color="Custom",
            text_color=theme.ACCENT_CYAN,
            bold=True,
            size_hint_y=None,
            height=dp(28),
        )
        rot_row = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(48), spacing=dp(8))
        for deg in (0, 90, 180, 270):
            rot_row.add_widget(
                make_button(
                    text=f"{deg}°",
                    on_release=lambda _b, d=deg: self._set_rotation(d),
                    bg_color=theme.BG_SURFACE_ALT,
                    text_color=theme.TEXT_PRIMARY,
                    height_dp=44,
                    size_hint_x=0.25,
                )
            )
        col.add_widget(self._wrap_card([self._rot_lbl, rot_row], height=104))

        # Privacy & Reset actions
        col.add_widget(
            make_button(
                text="Revoke & Erase All Face Data",
                icon="shield-remove",
                on_release=lambda *_: self._erase_faces(),
                bg_color=theme.STATUS_DANGER,
                text_color=theme.TEXT_PRIMARY,
                height_dp=52,
            )
        )
        col.add_widget(
            make_button(
                text="Reset Settings to Defaults",
                icon="restore",
                on_release=lambda *_: self._reset_all(),
                bg_color=theme.BG_SURFACE_ALT,
                text_color=theme.TEXT_PRIMARY,
                height_dp=52,
            )
        )

        # Account & Logout Card
        self._account_lbl = MDLabel(
            text=f"Signed in as: {s.active_user or 'Guest'}",
            theme_text_color="Custom",
            text_color=theme.TEXT_SECONDARY,
            bold=True,
            size_hint_y=None,
            height=dp(28),
        )
        logout_btn = make_button(
            text="Logout",
            icon="logout",
            on_release=lambda *_: self._logout(),
            bg_color=theme.ACCENT_AMBER,
            text_color=theme.TEXT_DARK,
            height_dp=54,
        )
        col.add_widget(self._wrap_card([self._account_lbl, logout_btn], height=110))

        scroll.add_widget(col)
        root.add_widget(scroll)
        self.add_widget(root)

    def on_enter(self, *_args) -> None:
        s = self.coordinator.settings_mgr.settings
        if self._account_lbl:
            self._account_lbl.text = f"Signed in as: {s.active_user or 'Guest'}"
        if self._lang_lbl:
            self._lang_lbl.text = f"Language: {self._language_display_name(s.language)}"
        super().on_enter(*_args)

    @staticmethod
    def _language_display_name(code: str) -> str:
        for label, c in SUPPORTED_LANGUAGES:
            if c == code:
                return label
        return code

    @staticmethod
    def _wrap_card(children: list, height: float) -> MDCard:
        card = MDCard(
            style="filled",
            theme_bg_color="Custom",
            md_bg_color=theme.BG_SURFACE,
            radius=theme.CARD_RADIUS,
            padding=dp(12),
            orientation="vertical",
            spacing=dp(6),
            size_hint_y=None,
            height=dp(height),
        )
        for c in children:
            card.add_widget(c)
        return card

    def _on_rate_change(self, _inst, value: float) -> None:
        val = round(float(value), 1)
        if self._rate_lbl:
            self._rate_lbl.text = f"Voice Speed: {val:.1f}x"
        self.coordinator.settings_mgr.update(speech_rate=val)
        self.coordinator.apply_settings_to_subsystems()

    def _on_vol_change(self, _inst, value: float) -> None:
        val = round(float(value), 1)
        if self._vol_lbl:
            self._vol_lbl.text = f"Voice Volume: {int(val * 100)}%"
        self.coordinator.settings_mgr.update(speech_volume=val)
        self.coordinator.apply_settings_to_subsystems()

    def _on_toggle(self, key: str, label: str, active: bool) -> None:
        self.coordinator.settings_mgr.update(**{key: bool(active)})
        self.coordinator.apply_settings_to_subsystems()
        self.coordinator.speak(f"{label} {'enabled' if active else 'disabled'}.")

    def _set_language(self, label: str, code: str) -> None:
        self.coordinator.haptics.vibrate(HapticPattern.TAP)
        self.coordinator.settings_mgr.update(language=code)
        self.coordinator.apply_settings_to_subsystems()
        if self._lang_lbl:
            self._lang_lbl.text = f"Language: {label}"
        self.coordinator.speak(f"Language changed to {label}.", priority=SpeechPriority.HIGH, interrupt=True)

    def _set_wake_word(self, label: str, value: str) -> None:
        self.coordinator.haptics.vibrate(HapticPattern.TAP)
        self.coordinator.settings_mgr.update(wake_word=value)
        self.coordinator.apply_settings_to_subsystems()
        if self._wake_lbl:
            self._wake_lbl.text = f"Wake Word: '{label}' (Enable) • 'Stop' (Disable)"
        self.coordinator.speak(
            f"Wake word set to {label}. Say {label} to enable Voice Assistant, or Stop to disable.",
            priority=SpeechPriority.HIGH,
            interrupt=True,
        )

    def _set_currency(self, code: str) -> None:
        self.coordinator.settings_mgr.update(preferred_currency=code)
        if self._currency_lbl:
            self._currency_lbl.text = f"Preferred Currency: {code}"
        self.coordinator.speak(f"Preferred currency set to {code}.")

    def _set_camera_lens(self, index: int) -> None:
        self.coordinator.haptics.vibrate(HapticPattern.TAP)
        self.coordinator.switch_camera(index)
        if self._cam_lens_lbl:
            self._cam_lens_lbl.text = f"Camera Lens: {'Front (Selfie)' if index == 1 else 'Back (Rear)'}"

    def _set_rotation(self, deg: int) -> None:
        self.coordinator.haptics.vibrate(HapticPattern.TAP)
        self.coordinator.settings_mgr.update(camera_rotation_deg=deg)
        self.coordinator.apply_settings_to_subsystems()
        if hasattr(self, "_rot_lbl") and self._rot_lbl:
            self._rot_lbl.text = f"Camera Rotation: {deg} deg"
        self.coordinator.speak(f"Camera rotation set to {deg} degrees.")

    def _erase_faces(self) -> None:
        self.coordinator.face_awareness.revoke_all_consent()
        self.coordinator.settings_mgr.update(face_recognition_consent=False)
        if "face_recognition_consent" in self._switches:
            self._switches["face_recognition_consent"].active = False
        self.coordinator.speak("All stored face data erased and face recognition consent revoked.", SpeechPriority.HIGH, True)

    def _reset_all(self) -> None:
        s = self.coordinator.settings_mgr.reset_defaults()
        self.coordinator.apply_settings_to_subsystems()
        if self._rate_slider:
            self._rate_slider.value = s.speech_rate
        if self._vol_slider:
            self._vol_slider.value = s.speech_volume
        if self._lang_lbl:
            self._lang_lbl.text = f"Language: {self._language_display_name(s.language)}"
        if self._currency_lbl:
            self._currency_lbl.text = f"Preferred Currency: {s.preferred_currency}"
        self.coordinator.speak("Settings reset to defaults.", SpeechPriority.HIGH, True)

    def on_enter(self, *_args) -> None:
        super().on_enter(*_args)
        self._refresh_diag_label()
        if self._diag_clock is None:
            self._diag_clock = Clock.schedule_interval(lambda _dt: self._refresh_diag_label(), 1.2)

    def on_leave(self, *_args) -> None:
        if self._diag_clock is not None:
            self._diag_clock.cancel()
            self._diag_clock = None

    def _refresh_diag_label(self) -> None:
        tts_st = getattr(self.coordinator.tts, "android_tts_status", "desktop")
        cam_err = self.coordinator.camera.error_message or "OK"
        log_tail = ""
        try:
            log_file = self.coordinator.data_dir / "visionmate_runtime.log"
            if log_file.exists():
                lines = [ln.strip() for ln in log_file.read_text(encoding="utf-8", errors="ignore").splitlines() if ln.strip()]
                if lines:
                    log_tail = f" | Log: {lines[-1][:60]}"
        except Exception:
            pass
        if self._diag_lbl:
            self._diag_lbl.text = f"TTS: {tts_st} | Cam: {cam_err}{log_tail}"

    def _run_diagnostics(self) -> None:
        self.coordinator.haptics.vibrate(HapticPattern.TAP)
        self.coordinator.speak(
            "VisionMate voice test. Speech output is working.",
            priority=SpeechPriority.HIGH,
            interrupt=True,
        )
        self._refresh_diag_label()

    def _logout(self) -> None:
        self.coordinator.haptics.vibrate(HapticPattern.TAP)
        self.coordinator.logout()
        self.app_ref.navigate_to("login")
