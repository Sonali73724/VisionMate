"""Screen 11: Settings screen styled cleanly to match the animated midnight-violet Profile theme."""

from __future__ import annotations

from kivy.clock import Clock
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.scrollview import ScrollView
from kivymd.uix.button import MDIconButton
from kivymd.uix.card import MDCard
from kivymd.uix.label import MDIcon, MDLabel
from kivymd.uix.selectioncontrol import MDSwitch
from kivymd.uix.slider import MDSlider

from visionmate.config.constants import SUPPORTED_CURRENCIES, SUPPORTED_LANGUAGES
from visionmate.core.haptics import HapticPattern
from visionmate.ui import theme
from visionmate.ui.widgets import AnimatedNeonWaveOverlay, VisionMateBaseScreen, make_button
from visionmate.voice import SpeechPriority


class SettingsScreen(VisionMateBaseScreen):
    screen_title = "Settings"
    spoken_intro = "Settings screen. Adjust speech speed, language, volume, camera, and privacy."

    def __init__(self, coordinator, app_ref, **kwargs) -> None:
        super().__init__(coordinator, app_ref, **kwargs)
        self._rate_lbl: MDLabel | None = None
        self._vol_lbl: MDLabel | None = None
        self._lang_lbl: MDLabel | None = None
        self._wake_lbl: MDLabel | None = None
        self._currency_lbl: MDLabel | None = None
        self._cam_lens_lbl: MDLabel | None = None
        self._rot_lbl: MDLabel | None = None
        self._account_lbl: MDLabel | None = None
        self._diag_lbl: MDLabel | None = None
        self._diag_clock = None
        self._rate_slider: MDSlider | None = None
        self._vol_slider: MDSlider | None = None
        self._hero_wave: AnimatedNeonWaveOverlay | None = None
        self._switches: dict[str, MDSwitch] = {}
        self._lang_btns: dict[str, object] = {}
        self._wake_btns: dict[str, object] = {}
        self._currency_btns: dict[str, object] = {}
        self._lens_btns: dict[int, object] = {}
        self._rot_btns: dict[int, object] = {}

    @staticmethod
    def _glass_card(children: list, height: float | None = None, spacing: float = 8) -> MDCard:
        card = MDCard(
            style="filled",
            theme_bg_color="Custom",
            md_bg_color=(0.08, 0.07, 0.18, 0.95),
            line_color=(0.24, 0.18, 0.42, 0.90),
            line_width=1.0,
            radius=[dp(16)],
            orientation="vertical",
            padding=(dp(14), dp(12)),
            spacing=dp(spacing),
            size_hint_y=None,
            height=dp(height or 120),
        )
        if height is None:
            card.bind(minimum_height=card.setter("height"))
        for c in children:
            card.add_widget(c)
        return card

    @staticmethod
    def _section_header(icon_name: str, title: str) -> BoxLayout:
        row = BoxLayout(orientation="horizontal", spacing=dp(8), size_hint_y=None, height=dp(26))
        row.add_widget(
            MDIcon(
                icon=icon_name,
                theme_icon_color="Custom",
                icon_color=(0.75, 0.52, 1.0, 1.0),
                font_size=dp(20),
                pos_hint={"center_y": 0.5},
            )
        )
        row.add_widget(
            MDLabel(
                text=title,
                theme_text_color="Custom",
                text_color=(0.75, 0.52, 1.0, 1.0),
                bold=True,
                font_style="Title",
                role="medium",
                pos_hint={"center_y": 0.5},
            )
        )
        return row

    @staticmethod
    def _style_chip_group(btn_map: dict, active_key) -> None:
        for key, btn in btn_map.items():
            active = key == active_key
            btn.md_bg_color = theme.ACCENT_VIOLET if active else (0.12, 0.09, 0.26, 1.0)
            btn.line_color = theme.ACCENT_VIOLET_GLOW if active else (0.28, 0.20, 0.50, 0.85)
            btn.line_width = 1.2 if active else 0.8
            lbl = getattr(btn, "_vm_text_label", None)
            ico = getattr(btn, "_vm_icon_widget", None)
            fg = (1.0, 1.0, 1.0, 1.0) if active else theme.TEXT_SECONDARY
            if lbl is not None:
                lbl.text_color = fg
            if ico is not None:
                ico.icon_color = fg

    def build_ui(self) -> None:
        s = self.coordinator.settings_mgr.settings
        root = BoxLayout(orientation="vertical")

        scroll = ScrollView(do_scroll_x=False, size_hint_y=1)
        col = BoxLayout(
            orientation="vertical",
            padding=(dp(16), dp(12), dp(16), dp(16)),
            spacing=dp(12),
            size_hint_y=None,
        )
        col.bind(minimum_height=col.setter("height"))

        # Top brand row matching Profile view (Back + VisionMate + Mic)
        top_row = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(44), spacing=dp(8))
        back_btn = MDIconButton(
            icon="arrow-left",
            style="tonal",
            theme_bg_color="Custom",
            md_bg_color=(0.11, 0.08, 0.22, 1.0),
            theme_icon_color="Custom",
            icon_color=theme.TEXT_PRIMARY,
            size_hint=(None, None),
            size=(dp(40), dp(40)),
        )
        back_btn.bind(on_release=lambda *_: self.go_to("home"))
        top_row.add_widget(back_btn)
        top_row.add_widget(
            MDIcon(
                icon="eye-outline",
                theme_icon_color="Custom",
                icon_color=(0.66, 0.35, 0.98, 1.0),
                font_size=dp(26),
                pos_hint={"center_y": 0.5},
            )
        )
        top_row.add_widget(
            MDLabel(
                text="[color=#FFFFFF]Vision[/color][color=#A855F7]Mate[/color]",
                markup=True,
                bold=True,
                font_style="Title",
                role="large",
                pos_hint={"center_y": 0.5},
            )
        )
        mic_btn = MDIconButton(
            icon="microphone",
            style="filled",
            theme_bg_color="Custom",
            md_bg_color=theme.ACCENT_AMBER,
            theme_icon_color="Custom",
            icon_color=theme.TEXT_DARK,
            size_hint=(None, None),
            size=(dp(40), dp(40)),
        )
        mic_btn.bind(on_release=lambda *_: self.trigger_quick_voice())
        top_row.add_widget(mic_btn)
        col.add_widget(top_row)

        col.add_widget(
            MDLabel(
                text="Accessibility & Settings",
                theme_text_color="Custom",
                text_color=theme.TEXT_PRIMARY,
                bold=True,
                font_style="Headline",
                role="small",
                size_hint_y=None,
                height=dp(30),
            )
        )
        col.add_widget(
            MDLabel(
                text="Customize voice output, language, camera & privacy",
                theme_text_color="Custom",
                text_color=theme.TEXT_SECONDARY,
                font_style="Body",
                role="small",
                size_hint_y=None,
                height=dp(18),
            )
        )

        # Purple-tinted Hero Voice & Diagnostics Card (matches Profile Hero card)
        diag_hero = MDCard(
            style="filled",
            theme_bg_color="Custom",
            md_bg_color=(0.12, 0.06, 0.25, 0.96),
            line_color=(0.56, 0.30, 0.94, 0.90),
            line_width=1.4,
            radius=[dp(18)],
            size_hint_y=None,
            height=dp(142),
        )
        hero_float = FloatLayout(size_hint=(1, 1))
        self._hero_wave = AnimatedNeonWaveOverlay(
            wave_y_ratio=0.32,
            size_hint=(1, None),
            height=dp(28),
            pos_hint={"x": 0, "y": 0},
        )
        hero_float.add_widget(self._hero_wave)
        hero_inner = BoxLayout(
            orientation="vertical",
            padding=(dp(14), dp(12), dp(14), dp(34)),
            spacing=dp(10),
            size_hint=(1, 1),
            pos_hint={"x": 0, "y": 0},
        )
        self._diag_lbl = MDLabel(
            text="TTS: ready | Camera: ready",
            theme_text_color="Custom",
            text_color=theme.TEXT_SECONDARY,
            font_style="Body",
            role="small",
            shorten=True,
            size_hint_y=None,
            height=dp(26),
        )
        hero_inner.add_widget(self._diag_lbl)
        diag_btn = make_button(
            text="Test Voice & Show Status",
            icon="volume-high",
            on_release=lambda *_: self._run_diagnostics(),
            bg_color=theme.ACCENT_VIOLET,
            text_color=(1.0, 1.0, 1.0, 1.0),
            height_dp=46,
        )
        diag_btn.radius = [dp(22)]
        diag_btn.line_color = theme.ACCENT_VIOLET_GLOW
        diag_btn.line_width = 1.4
        hero_inner.add_widget(diag_btn)
        hero_float.add_widget(hero_inner)
        diag_hero.add_widget(hero_float)
        col.add_widget(diag_hero)

        # Voice, Language & Wake-Word Glass Card
        self._rate_lbl = MDLabel(
            text=f"Voice Speed: {s.speech_rate:.1f}x",
            theme_text_color="Custom",
            text_color=theme.TEXT_PRIMARY,
            bold=True,
            size_hint_y=None,
            height=dp(22),
        )
        self._rate_slider = MDSlider(min=0.5, max=2.0, value=s.speech_rate, step=0.1, size_hint_y=None, height=dp(38))
        self._rate_slider.bind(value=self._on_rate_change)

        self._vol_lbl = MDLabel(
            text=f"Voice Volume: {int(s.speech_volume * 100)}%",
            theme_text_color="Custom",
            text_color=theme.TEXT_PRIMARY,
            bold=True,
            size_hint_y=None,
            height=dp(22),
        )
        self._vol_slider = MDSlider(min=0.1, max=1.0, value=s.speech_volume, step=0.1, size_hint_y=None, height=dp(38))
        self._vol_slider.bind(value=self._on_vol_change)

        self._lang_lbl = MDLabel(
            text=f"Language: {self._language_display_name(s.language)}",
            theme_text_color="Custom",
            text_color=theme.ACCENT_CYAN,
            bold=True,
            size_hint_y=None,
            height=dp(24),
        )
        lang_short_labels = {"en-US": "Eng (US)", "en-IN": "Eng (IN)", "hi-IN": "Hindi"}
        lang_row = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(44), spacing=dp(6))
        self._lang_btns.clear()
        for label, code in SUPPORTED_LANGUAGES:
            short_txt = lang_short_labels.get(code, label)
            btn = make_button(
                text=short_txt,
                on_release=lambda _b, l=label, c=code: self._set_language(l, c),
                bg_color=(0.12, 0.09, 0.26, 1.0),
                text_color=theme.TEXT_PRIMARY,
                height_dp=40,
                font_size_sp=12,
                size_hint_x=1.0 / len(SUPPORTED_LANGUAGES),
            )
            btn.radius = [dp(12)]
            self._lang_btns[code] = btn
            lang_row.add_widget(btn)

        self._wake_lbl = MDLabel(
            text=f"Wake Word: '{s.wake_word.title()}'  |  'Stop'",
            theme_text_color="Custom",
            text_color=theme.ACCENT_AMBER,
            bold=True,
            halign="left",
            valign="top",
            size_hint=(1, None),
            height=dp(26),
        )
        self._wake_lbl.bind(width=lambda inst, w: setattr(inst, "text_size", (max(dp(40), w), None)))
        self._wake_lbl.bind(texture_size=lambda inst, ts: setattr(inst, "height", max(dp(24), ts[1] + dp(4))))
        wake_row = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(44), spacing=dp(6))
        self._wake_btns.clear()
        for w_label, w_val in (("Hey Vision", "hey vision"), ("VisionMate", "visionmate"), ("Speak", "speak")):
            btn = make_button(
                text=w_label,
                on_release=lambda _b, l=w_label, v=w_val: self._set_wake_word(l, v),
                bg_color=(0.12, 0.09, 0.26, 1.0),
                text_color=theme.TEXT_PRIMARY,
                height_dp=40,
                font_size_sp=12,
                size_hint_x=1.0 / 3.0,
            )
            btn.radius = [dp(12)]
            self._wake_btns[w_val] = btn
            wake_row.add_widget(btn)

        col.add_widget(
            self._glass_card(
                [
                    self._section_header("tune-variant", "Voice & Language"),
                    self._rate_lbl,
                    self._rate_slider,
                    self._vol_lbl,
                    self._vol_slider,
                    self._lang_lbl,
                    lang_row,
                    self._wake_lbl,
                    wake_row,
                ],
                height=None,
                spacing=8,
            )
        )

        # Accessibility Toggles Glass Card (matching Profile's Accessibility Settings card)
        toggles = [
            ("vibrate", "vibration_enabled", "Vibration Alerts", "Haptic alerts for obstacles & SOS", s.vibration_enabled),
            ("music-note", "audio_cues_enabled", "Audio Chimes & Beeps", "Confirm sounds on voice actions", s.audio_cues_enabled),
            ("volume-high", "auto_speak_screen", "Auto-Announce Screens", "Speak page intros automatically", s.auto_speak_screen),
            ("microphone", "wake_word_enabled", "Hands-Free Wake Word", "Listen for 'Speak' or 'Hey Vision'", s.wake_word_enabled),
            ("battery-heart-variant", "battery_saver_mode", "Battery Saver Mode", "Lower FPS to extend battery", s.battery_saver_mode),
            ("flip-horizontal", "camera_mirror", "Mirror Camera Preview", "Flip preview horizontally", s.camera_mirror),
            ("cloud-off-outline", "offline_only_mode", "Offline-Only Mode", "Prefer local on-device AI", s.offline_only_mode),
            ("face-recognition", "face_recognition_consent", "Face Contact Consent", "Call saved people by name", s.face_recognition_consent),
        ]
        toggle_children: list = [self._section_header("cog", "Accessibility & Features")]
        for ic, key, label, sub, initial in toggles:
            row = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(56), spacing=dp(10))
            row.add_widget(
                MDIcon(
                    icon=ic,
                    theme_icon_color="Custom",
                    icon_color=theme.TEXT_SECONDARY,
                    font_size=dp(20),
                    size_hint=(None, None),
                    size=(dp(24), dp(24)),
                    pos_hint={"center_y": 0.5},
                )
            )
            txt = BoxLayout(orientation="vertical", spacing=dp(3), size_hint_y=None, pos_hint={"center_y": 0.5})
            txt.bind(minimum_height=txt.setter("height"))
            t_lbl = MDLabel(
                text=label,
                theme_text_color="Custom",
                text_color=theme.TEXT_PRIMARY,
                bold=True,
                font_style="Body",
                role="medium",
                halign="left",
                valign="top",
                size_hint=(1, None),
                height=dp(22),
            )
            t_lbl.bind(width=lambda inst, w: setattr(inst, "text_size", (max(dp(40), w), None)))
            t_lbl.bind(texture_size=lambda inst, ts: setattr(inst, "height", max(dp(22), ts[1] + dp(2))))
            txt.add_widget(t_lbl)
            s_lbl = MDLabel(
                text=sub,
                theme_text_color="Custom",
                text_color=theme.TEXT_SECONDARY,
                font_style="Body",
                role="small",
                halign="left",
                valign="top",
                size_hint=(1, None),
                height=dp(20),
            )
            s_lbl.bind(width=lambda inst, w: setattr(inst, "text_size", (max(dp(40), w), None)))
            s_lbl.bind(texture_size=lambda inst, ts: setattr(inst, "height", max(dp(18), ts[1] + dp(2))))
            txt.add_widget(s_lbl)
            txt.bind(height=lambda _inst, h, r=row: setattr(r, "height", max(dp(56), h + dp(10))))
            row.add_widget(txt)
            sw = MDSwitch(pos_hint={"center_y": 0.5})
            sw.active = initial
            sw.bind(active=lambda _inst, val, k=key, lbl=label: self._on_toggle(k, lbl, val))
            self._switches[key] = sw
            row.add_widget(sw)
            toggle_children.append(row)

        col.add_widget(self._glass_card(toggle_children, height=None, spacing=10))

        # Camera & Currency Glass Card
        self._currency_lbl = MDLabel(
            text=f"Preferred Currency: {s.preferred_currency}",
            theme_text_color="Custom",
            text_color=theme.ACCENT_CYAN,
            bold=True,
            size_hint_y=None,
            height=dp(24),
        )
        cur_row = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(44), spacing=dp(6))
        self._currency_btns.clear()
        for code in SUPPORTED_CURRENCIES:
            btn = make_button(
                text=code,
                on_release=lambda _b, c=code: self._set_currency(c),
                bg_color=(0.12, 0.09, 0.26, 1.0),
                text_color=theme.TEXT_PRIMARY,
                height_dp=40,
                size_hint_x=0.25,
            )
            btn.radius = [dp(12)]
            self._currency_btns[code] = btn
            cur_row.add_widget(btn)

        self._cam_lens_lbl = MDLabel(
            text=f"Camera Lens: {'Front (Selfie)' if s.camera_index == 1 else 'Back (Rear)'}",
            theme_text_color="Custom",
            text_color=theme.ACCENT_CYAN,
            bold=True,
            size_hint_y=None,
            height=dp(24),
        )
        cam_lens_row = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(44), spacing=dp(8))
        self._lens_btns.clear()
        for idx, l_txt, l_ico in ((0, "Back Camera", "camera-rear"), (1, "Front Camera", "camera-front")):
            btn = make_button(
                text=l_txt,
                icon=l_ico,
                on_release=lambda _b, i=idx: self._set_camera_lens(i),
                bg_color=(0.12, 0.09, 0.26, 1.0),
                text_color=theme.TEXT_PRIMARY,
                height_dp=40,
                font_size_sp=13,
                size_hint_x=0.5,
            )
            btn.radius = [dp(12)]
            self._lens_btns[idx] = btn
            cam_lens_row.add_widget(btn)

        self._rot_lbl = MDLabel(
            text=f"Camera Rotation: {s.camera_rotation_deg} deg",
            theme_text_color="Custom",
            text_color=theme.ACCENT_CYAN,
            bold=True,
            size_hint_y=None,
            height=dp(24),
        )
        rot_row = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(44), spacing=dp(6))
        self._rot_btns.clear()
        for deg in (0, 90, 180, 270):
            btn = make_button(
                text=f"{deg}°",
                on_release=lambda _b, d=deg: self._set_rotation(d),
                bg_color=(0.12, 0.09, 0.26, 1.0),
                text_color=theme.TEXT_PRIMARY,
                height_dp=40,
                size_hint_x=0.25,
            )
            btn.radius = [dp(12)]
            self._rot_btns[deg] = btn
            rot_row.add_widget(btn)

        col.add_widget(
            self._glass_card(
                [
                    self._section_header("camera-control", "Camera & Currency"),
                    self._currency_lbl,
                    cur_row,
                    self._cam_lens_lbl,
                    cam_lens_row,
                    self._rot_lbl,
                    rot_row,
                ],
                height=None,
                spacing=8,
            )
        )

        # Privacy & Data Actions Glass Card
        self._account_lbl = MDLabel(
            text=f"Signed in as: {s.active_user or 'Guest'}",
            theme_text_color="Custom",
            text_color=theme.TEXT_SECONDARY,
            bold=True,
            size_hint_y=None,
            height=dp(24),
        )
        erase_btn = make_button(
            text="Revoke & Erase All Face Data",
            icon="shield-remove",
            on_release=lambda *_: self._erase_faces(),
            bg_color=(0.24, 0.06, 0.10, 0.96),
            text_color=(1.0, 0.78, 0.78, 1.0),
            height_dp=46,
        )
        erase_btn.line_color = theme.STATUS_DANGER
        erase_btn.line_width = 1.0
        erase_btn.radius = [dp(14)]

        reset_btn = make_button(
            text="Reset Settings to Defaults",
            icon="restore",
            on_release=lambda *_: self._reset_all(),
            bg_color=(0.12, 0.09, 0.26, 1.0),
            text_color=theme.TEXT_PRIMARY,
            height_dp=46,
        )
        reset_btn.line_color = (0.34, 0.24, 0.62, 0.9)
        reset_btn.line_width = 1.0
        reset_btn.radius = [dp(14)]

        col.add_widget(
            self._glass_card(
                [
                    self._section_header("shield-check-outline", "Account & Privacy"),
                    self._account_lbl,
                    erase_btn,
                    reset_btn,
                ],
                height=None,
                spacing=8,
            )
        )

        # Sign Out button matching Profile screen's red outline card
        sign_out_btn = MDCard(
            style="filled",
            theme_bg_color="Custom",
            md_bg_color=(0.20, 0.06, 0.09, 0.95),
            line_color=theme.STATUS_DANGER,
            line_width=1.2,
            radius=[dp(14)],
            orientation="horizontal",
            padding=(dp(16), dp(10)),
            spacing=dp(10),
            size_hint_y=None,
            height=dp(50),
        )
        sign_out_btn.bind(on_release=lambda *_: self._logout())
        sign_out_btn.add_widget(
            MDIcon(
                icon="logout",
                theme_icon_color="Custom",
                icon_color=theme.STATUS_DANGER,
                font_size=dp(20),
                pos_hint={"center_y": 0.5},
            )
        )
        sign_out_btn.add_widget(
            MDLabel(
                text="Sign Out",
                theme_text_color="Custom",
                text_color=theme.STATUS_DANGER,
                bold=True,
                font_style="Title",
                role="small",
                pos_hint={"center_y": 0.5},
            )
        )
        col.add_widget(sign_out_btn)

        scroll.add_widget(col)
        root.add_widget(scroll)

        # Bottom navigation bar matching Home & Profile views (Setting active)
        root.add_widget(self._build_bottom_navbar())
        self.add_widget(root)
        self._sync_active_chips()

    def _build_bottom_navbar(self) -> MDCard:
        nav_bar = MDCard(
            style="filled",
            theme_bg_color="Custom",
            md_bg_color=(0.05, 0.04, 0.13, 0.96),
            line_color=(0.24, 0.18, 0.42, 0.8),
            line_width=1,
            radius=[dp(20), dp(20), 0, 0],
            orientation="horizontal",
            padding=(dp(14), dp(8)),
            spacing=dp(10),
            size_hint=(1, None),
            height=dp(72),
        )

        def _nav_item(icon_name: str, text: str, active: bool, cb) -> MDCard:
            card = MDCard(
                style="filled",
                theme_bg_color="Custom",
                md_bg_color=(0.42, 0.15, 0.85, 1.0) if active else (0, 0, 0, 0),
                radius=[dp(14)],
                orientation="vertical",
                padding=(dp(6), dp(4)),
                spacing=dp(2),
                size_hint_x=1 / 3,
            )
            card.bind(on_release=lambda *_: cb())
            card.add_widget(
                MDIcon(
                    icon=icon_name,
                    theme_icon_color="Custom",
                    icon_color=(1.0, 1.0, 1.0, 1.0) if active else (0.80, 0.82, 0.92, 1.0),
                    font_size=dp(22),
                    pos_hint={"center_x": 0.5},
                )
            )
            card.add_widget(
                MDLabel(
                    text=text,
                    halign="center",
                    theme_text_color="Custom",
                    text_color=(1.0, 1.0, 1.0, 1.0) if active else (0.80, 0.82, 0.92, 1.0),
                    bold=active,
                    font_style="Label",
                    role="small",
                    size_hint_y=None,
                    height=dp(16),
                )
            )
            return card

        nav_bar.add_widget(_nav_item("home-outline", "Home", False, self._open_landing_home))
        nav_bar.add_widget(_nav_item("account-outline", "Profile", False, self._open_profile_tab))
        nav_bar.add_widget(_nav_item("cog-outline", "Setting", True, lambda: None))
        return nav_bar

    def _open_landing_home(self) -> None:
        if self.app_ref and self.app_ref.sm and self.app_ref.sm.has_screen("home"):
            home_scr = self.app_ref.sm.get_screen("home")
            if hasattr(home_scr, "request_landing"):
                home_scr.request_landing()
        self.go_to("home")

    def _open_profile_tab(self) -> None:
        if self.app_ref and self.app_ref.sm and self.app_ref.sm.has_screen("home"):
            home_scr = self.app_ref.sm.get_screen("home")
            if hasattr(home_scr, "request_profile"):
                home_scr.request_profile()
        self.go_to("home")

    def _sync_active_chips(self) -> None:
        s = self.coordinator.settings_mgr.settings
        self._style_chip_group(self._lang_btns, s.language)
        self._style_chip_group(self._wake_btns, s.wake_word)
        self._style_chip_group(self._currency_btns, s.preferred_currency)
        self._style_chip_group(self._lens_btns, s.camera_index)
        self._style_chip_group(self._rot_btns, s.camera_rotation_deg)

    @staticmethod
    def _language_display_name(code: str) -> str:
        for label, c in SUPPORTED_LANGUAGES:
            if c == code:
                return label
        return code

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
        self._style_chip_group(self._lang_btns, code)
        self.coordinator.speak(f"Language changed to {label}.", priority=SpeechPriority.HIGH, interrupt=True)

    def _set_wake_word(self, label: str, value: str) -> None:
        self.coordinator.haptics.vibrate(HapticPattern.TAP)
        self.coordinator.settings_mgr.update(wake_word=value)
        self.coordinator.apply_settings_to_subsystems()
        if self._wake_lbl:
            self._wake_lbl.text = f"Wake Word: '{label}'  |  'Stop'"
        self._style_chip_group(self._wake_btns, value)
        self.coordinator.speak(
            f"Wake word set to {label}. Say {label} to enable Voice Assistant, or Stop to disable.",
            priority=SpeechPriority.HIGH,
            interrupt=True,
        )

    def _set_currency(self, code: str) -> None:
        self.coordinator.settings_mgr.update(preferred_currency=code)
        if self._currency_lbl:
            self._currency_lbl.text = f"Preferred Currency: {code}"
        self._style_chip_group(self._currency_btns, code)
        self.coordinator.speak(f"Preferred currency set to {code}.")

    def _set_camera_lens(self, index: int) -> None:
        self.coordinator.haptics.vibrate(HapticPattern.TAP)
        self.coordinator.switch_camera(index)
        if self._cam_lens_lbl:
            self._cam_lens_lbl.text = f"Camera Lens: {'Front (Selfie)' if index == 1 else 'Back (Rear)'}"
        self._style_chip_group(self._lens_btns, index)

    def _set_rotation(self, deg: int) -> None:
        self.coordinator.haptics.vibrate(HapticPattern.TAP)
        self.coordinator.settings_mgr.update(camera_rotation_deg=deg)
        self.coordinator.apply_settings_to_subsystems()
        if self._rot_lbl:
            self._rot_lbl.text = f"Camera Rotation: {deg} deg"
        self._style_chip_group(self._rot_btns, deg)
        self.coordinator.speak(f"Camera rotation set to {deg} degrees.")

    def _erase_faces(self) -> None:
        self.coordinator.face_awareness.revoke_all_consent()
        self.coordinator.settings_mgr.update(face_recognition_consent=False)
        if "face_recognition_consent" in self._switches:
            self._switches["face_recognition_consent"].active = False
        self.coordinator.speak(
            "All stored face data erased and face recognition consent revoked.",
            SpeechPriority.HIGH,
            True,
        )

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
        self._sync_active_chips()
        self.coordinator.speak("Settings reset to defaults.", SpeechPriority.HIGH, True)

    def on_enter(self, *_args) -> None:
        s = self.coordinator.settings_mgr.settings
        if self._account_lbl:
            self._account_lbl.text = f"Signed in as: {s.active_user or 'Guest'}"
        if self._lang_lbl:
            self._lang_lbl.text = f"Language: {self._language_display_name(s.language)}"
        self._sync_active_chips()
        super().on_enter(*_args)
        if self._hero_wave is not None:
            self._hero_wave.start()
        self._refresh_diag_label()
        if self._diag_clock is None:
            self._diag_clock = Clock.schedule_interval(lambda _dt: self._refresh_diag_label(), 1.2)

    def on_leave(self, *_args) -> None:
        if self._diag_clock is not None:
            self._diag_clock.cancel()
            self._diag_clock = None
        if self._hero_wave is not None:
            self._hero_wave.stop()
        super().on_leave(*_args)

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
