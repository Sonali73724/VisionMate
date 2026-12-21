"""Screen 3: Animated Reference-Styled Login, Registration, Google & Guest Access Screen."""

from __future__ import annotations

from pathlib import Path

from kivy.animation import Animation
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.image import Image
from kivy.uix.scrollview import ScrollView
from kivymd.uix.button import MDIconButton
from kivymd.uix.card import MDCard
from kivymd.uix.label import MDIcon, MDLabel
from kivymd.uix.textfield import MDTextField, MDTextFieldHintText

from visionmate.ui import theme
from visionmate.ui.widgets import (
    AnimatedARScanOverlay,
    AnimatedNeonWaveOverlay,
    VisionMateBaseScreen,
    make_button,
)
from visionmate.voice import SpeechPriority


class LoginScreen(VisionMateBaseScreen):
    screen_title = "Sign In"
    spoken_intro = (
        "Account and access screen. Sign in, tap Register to create a new local account, "
        "or tap Continue in Accessible Guest Mode for instant access."
    )

    def __init__(self, coordinator, app_ref, **kwargs) -> None:
        super().__init__(coordinator, app_ref, **kwargs)
        self._mode: str = "login"
        self._user_field: MDTextField | None = None
        self._pin_field: MDTextField | None = None
        self._confirm_pin_field: MDTextField | None = None
        self._confirm_wrap: BoxLayout | None = None
        self._title_lbl: MDLabel | None = None
        self._hint_lbl: MDLabel | None = None
        self._status_lbl: MDLabel | None = None
        self._login_tab_btn = None
        self._register_tab_btn = None
        self._primary_btn = None
        self._card: MDCard | None = None
        self._switch_mode_lbl: MDLabel | None = None
        self._hero_anim: Animation | None = None
        self._hero_img: Image | None = None
        self._ar_overlay: AnimatedARScanOverlay | None = None
        self._wave_overlay: AnimatedNeonWaveOverlay | None = None
        self._pin_eye_btn: MDIconButton | None = None

    @staticmethod
    def _make_mini_callout(icon_name: str, title: str, dist: str, pos_hint: dict) -> MDCard:
        pill = MDCard(
            style="filled",
            theme_bg_color="Custom",
            md_bg_color=(0.11, 0.06, 0.24, 0.88),
            line_color=(0.68, 0.38, 1.0, 0.95),
            line_width=1.2,
            radius=[dp(14)],
            orientation="horizontal",
            padding=(dp(8), dp(3)),
            spacing=dp(6),
            size_hint=(None, None),
            size=(dp(116), dp(34)),
            pos_hint=pos_hint,
        )
        pill.add_widget(
            MDIcon(
                icon=icon_name,
                theme_icon_color="Custom",
                icon_color=(0.98, 0.98, 1.0, 1.0),
                font_size=dp(16),
                pos_hint={"center_y": 0.5},
            )
        )
        col = BoxLayout(orientation="vertical", spacing=dp(0), pos_hint={"center_y": 0.5})
        col.add_widget(
            MDLabel(
                text=title,
                theme_text_color="Custom",
                text_color=(1.0, 1.0, 1.0, 1.0),
                bold=True,
                font_style="Label",
                role="small",
                size_hint_y=None,
                height=dp(14),
            )
        )
        col.add_widget(
            MDLabel(
                text=dist,
                theme_text_color="Custom",
                text_color=(0.86, 0.80, 0.98, 1.0),
                font_style="Body",
                role="small",
                size_hint_y=None,
                height=dp(12),
            )
        )
        pill.add_widget(col)
        return pill

    def _start_animations(self) -> None:
        if self._hero_img is not None:
            Animation.cancel_all(self._hero_img)
            anim = (
                Animation(pos_hint={"x": -0.04, "y": -0.03}, size_hint=(1.08, 1.08), duration=6.5, t="in_out_sine")
                + Animation(pos_hint={"x": 0.0, "y": 0.0}, size_hint=(1.02, 1.02), duration=6.5, t="in_out_sine")
            )
            anim.repeat = True
            anim.start(self._hero_img)
            self._hero_anim = anim
        if self._ar_overlay is not None:
            self._ar_overlay.start()
        if self._wave_overlay is not None:
            self._wave_overlay.start()

    def _stop_animations(self) -> None:
        if self._hero_img is not None:
            Animation.cancel_all(self._hero_img)
        if self._ar_overlay is not None:
            self._ar_overlay.stop()
        if self._wave_overlay is not None:
            self._wave_overlay.stop()

    def _toggle_pin_visibility(self) -> None:
        if self._pin_field is None:
            return
        hidden = not self._pin_field.password
        self._pin_field.password = hidden
        if self._confirm_pin_field is not None:
            self._confirm_pin_field.password = hidden
        if self._pin_eye_btn is not None:
            self._pin_eye_btn.icon = "eye-off" if hidden else "eye"

    def build_ui(self) -> None:
        scroll = ScrollView(do_scroll_x=False, size_hint=(1, 1))
        page = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(8), padding=(0, 0, 0, dp(14)))
        page.bind(minimum_height=page.setter("height"))

        # Top Hero Street Banner + Animated AR Overlay + Neon Purple Wave Divider
        hero_box = FloatLayout(size_hint=(1, None), height=dp(176))
        hero_path = Path(__file__).resolve().parents[3] / "assets" / "icons" / "home_hero.jpg"
        if hero_path.exists():
            self._hero_img = Image(
                source=str(hero_path),
                fit_mode="cover",
                size_hint=(1.02, 1.02),
                pos_hint={"x": 0.0, "y": 0.0},
            )
            hero_box.add_widget(self._hero_img)

        # Purple bottom gradient tint over hero photo
        hero_box.add_widget(
            MDCard(
                style="filled",
                theme_bg_color="Custom",
                md_bg_color=(0.07, 0.04, 0.16, 0.45),
                radius=[0],
                size_hint=(1, 1),
                pos_hint={"x": 0, "y": 0},
            )
        )

        # Animated AR scan reticle + node lines + mini callout badges
        self._ar_overlay = AnimatedARScanOverlay(
            reticle_center=(0.47, 0.56),
            reticle_size=(0.24, 0.46),
            nodes=((0.44, 0.72), (0.53, 0.52), (0.49, 0.34)),
            targets=((0.67, 0.80), (0.67, 0.55), (0.67, 0.30)),
            size_hint=(1, 1),
            pos_hint={"x": 0, "y": 0},
        )
        self._ar_overlay.add_widget(self._make_mini_callout("bus", "Bus Stop", "12 m", {"right": 0.96, "top": 0.93}))
        self._ar_overlay.add_widget(self._make_mini_callout("seat", "Bench", "5 m", {"right": 0.96, "top": 0.68}))
        self._ar_overlay.add_widget(self._make_mini_callout("stairs", "Stairs", "8 m", {"right": 0.96, "top": 0.43}))
        hero_box.add_widget(self._ar_overlay)

        # Animated glowing neon S-wave at bottom edge of hero banner
        self._wave_overlay = AnimatedNeonWaveOverlay(
            wave_y_ratio=0.35,
            size_hint=(1, None),
            height=dp(30),
            pos_hint={"x": 0, "y": 0.0},
        )
        hero_box.add_widget(self._wave_overlay)

        # Quick Voice Mic button
        mic_btn = MDIconButton(
            icon="microphone",
            style="filled",
            theme_bg_color="Custom",
            md_bg_color=theme.ACCENT_AMBER,
            theme_icon_color="Custom",
            icon_color=theme.TEXT_DARK,
            size_hint=(None, None),
            size=(dp(40), dp(40)),
            pos_hint={"x": 0.04, "top": 0.93},
        )
        mic_btn.bind(on_release=lambda *_: self.trigger_quick_voice())
        hero_box.add_widget(mic_btn)
        page.add_widget(hero_box)

        # Center VisionMate Logo Badge + Tagline
        content = BoxLayout(
            orientation="vertical",
            spacing=dp(6),
            padding=(dp(16), dp(8), dp(16), dp(8)),
            size_hint_y=None,
        )
        content.bind(minimum_height=content.setter("height"))

        brand_row = BoxLayout(orientation="vertical", spacing=dp(1), size_hint_y=None, height=dp(80))
        eye_badge = MDCard(
            style="filled",
            theme_bg_color="Custom",
            md_bg_color=(0.10, 0.05, 0.24, 0.98),
            line_color=(0.72, 0.44, 1.0, 1.0),
            line_width=1.6,
            radius=[dp(22)],
            size_hint=(None, None),
            size=(dp(44), dp(44)),
            pos_hint={"center_x": 0.5},
        )
        eye_wrap = FloatLayout(size_hint=(1, 1))
        eye_wrap.add_widget(
            MDIcon(
                icon="eye-outline",
                theme_icon_color="Custom",
                icon_color=(0.98, 0.80, 0.30, 1.0),
                font_size=dp(24),
                pos_hint={"center_x": 0.5, "center_y": 0.5},
            )
        )
        eye_badge.add_widget(eye_wrap)
        brand_row.add_widget(eye_badge)
        brand_row.add_widget(
            MDLabel(
                text="[color=#FFFFFF]Vision[/color][color=#A855F7]Mate[/color]",
                markup=True,
                halign="center",
                bold=True,
                font_style="Headline",
                role="small",
                size_hint_y=None,
                height=dp(26),
            )
        )
        brand_row.add_widget(
            MDLabel(
                text="—  An Assistive Vision App for the Visually Impaired  —",
                halign="center",
                theme_text_color="Custom",
                text_color=theme.TEXT_SECONDARY,
                font_style="Body",
                role="small",
                size_hint_y=None,
                height=dp(16),
            )
        )
        content.add_widget(brand_row)

        # VisionMate Access glass chip (matches reference Screenshot 1)
        access_chip = MDCard(
            style="filled",
            theme_bg_color="Custom",
            md_bg_color=(0.09, 0.07, 0.21, 0.94),
            line_color=(0.30, 0.22, 0.55, 0.85),
            line_width=1.0,
            radius=[dp(14)],
            orientation="horizontal",
            padding=(dp(10), dp(6)),
            spacing=dp(10),
            size_hint_y=None,
            height=dp(46),
        )
        shield_badge = MDCard(
            style="filled",
            theme_bg_color="Custom",
            md_bg_color=(0.05, 0.14, 0.26, 1.0),
            radius=[dp(10)],
            size_hint=(None, None),
            size=(dp(34), dp(34)),
            pos_hint={"center_y": 0.5},
        )
        sw = FloatLayout(size_hint=(1, 1))
        sw.add_widget(
            MDIcon(
                icon="shield-account",
                theme_icon_color="Custom",
                icon_color=theme.ACCENT_CYAN,
                font_size=dp(20),
                pos_hint={"center_x": 0.5, "center_y": 0.5},
            )
        )
        shield_badge.add_widget(sw)
        access_chip.add_widget(shield_badge)
        ac_txt = BoxLayout(orientation="vertical", spacing=dp(1), pos_hint={"center_y": 0.5})
        ac_txt.add_widget(
            MDLabel(
                text="VisionMate Access",
                theme_text_color="Custom",
                text_color=theme.TEXT_PRIMARY,
                bold=True,
                font_style="Title",
                role="small",
                size_hint_y=None,
                height=dp(18),
            )
        )
        ac_txt.add_widget(
            MDLabel(
                text="Private offline profile or instant guest mode",
                theme_text_color="Custom",
                text_color=theme.TEXT_SECONDARY,
                font_style="Body",
                role="small",
                size_hint_y=None,
                height=dp(15),
            )
        )
        access_chip.add_widget(ac_txt)
        content.add_widget(access_chip)

        # Sign In | Register Segmented Pill Bar
        tab_row = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(44), spacing=dp(8))
        self._login_tab_btn = make_button(
            text="Sign In",
            icon="login",
            on_release=lambda *_: self._set_mode("login", announce=True),
            bg_color=theme.ACCENT_CYAN,
            text_color=theme.TEXT_DARK,
            height_dp=42,
            font_size_sp=14,
            size_hint_x=0.5,
        )
        self._register_tab_btn = make_button(
            text="Register",
            icon="account-plus",
            on_release=lambda *_: self._set_mode("register", announce=True),
            bg_color=theme.BG_SURFACE,
            text_color=theme.TEXT_PRIMARY,
            height_dp=42,
            font_size_sp=14,
            size_hint_x=0.5,
        )
        tab_row.add_widget(self._login_tab_btn)
        tab_row.add_widget(self._register_tab_btn)
        content.add_widget(tab_row)

        # Glassmorphic Auth Card
        self._card = MDCard(
            style="filled",
            theme_bg_color="Custom",
            md_bg_color=(0.08, 0.06, 0.18, 0.94),
            line_color=(0.44, 0.25, 0.78, 0.88),
            line_width=1.2,
            radius=[dp(18)],
            orientation="vertical",
            padding=(dp(14), dp(14)),
            spacing=dp(10),
            size_hint_y=None,
            height=dp(336),
        )
        self._card.bind(minimum_height=self._card.setter("height"))
        self._title_lbl = MDLabel(
            text="Sign In to VisionMate",
            theme_text_color="Custom",
            text_color=theme.TEXT_PRIMARY,
            bold=True,
            font_style="Title",
            role="large",
            size_hint_y=None,
            height=dp(28),
        )
        self._hint_lbl = MDLabel(
            text="Enter your profile name and 4+ character PIN or password.",
            theme_text_color="Custom",
            text_color=theme.TEXT_SECONDARY,
            font_style="Body",
            role="small",
            halign="left",
            valign="top",
            size_hint=(1, None),
            height=dp(36),
        )
        self._hint_lbl.bind(width=lambda inst, w: setattr(inst, "text_size", (max(dp(40), w), None)))
        self._hint_lbl.bind(texture_size=lambda inst, ts: setattr(inst, "height", max(dp(24), ts[1] + dp(6))))
        self._card.add_widget(self._title_lbl)
        self._card.add_widget(self._hint_lbl)

        self._user_field = MDTextField(
            MDTextFieldHintText(text="Your Name (e.g. Sonali)"),
            mode="outlined",
            size_hint_y=None,
            height=dp(52),
        )
        pin_row = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(52), spacing=dp(6))
        self._pin_field = MDTextField(
            MDTextFieldHintText(text="PIN or Password (4+ chars)"),
            mode="outlined",
            password=True,
            size_hint_x=0.84,
            size_hint_y=None,
            height=dp(52),
        )
        self._pin_eye_btn = MDIconButton(
            icon="eye-off",
            theme_icon_color="Custom",
            icon_color=theme.TEXT_SECONDARY,
            size_hint=(None, None),
            size=(dp(40), dp(40)),
            pos_hint={"center_y": 0.5},
        )
        self._pin_eye_btn.bind(on_release=lambda *_: self._toggle_pin_visibility())
        pin_row.add_widget(self._pin_field)
        pin_row.add_widget(self._pin_eye_btn)
        self._card.add_widget(self._user_field)
        self._card.add_widget(pin_row)

        self._confirm_wrap = BoxLayout(orientation="vertical", size_hint_y=None, height=dp(0), opacity=0)
        self._confirm_pin_field = MDTextField(
            MDTextFieldHintText(text="Confirm PIN or Password"),
            mode="outlined",
            password=True,
            size_hint_y=None,
            height=dp(52),
        )
        self._confirm_wrap.add_widget(self._confirm_pin_field)
        self._confirm_wrap.disabled = True
        self._card.add_widget(self._confirm_wrap)

        privacy_pill = MDCard(
            style="filled",
            theme_bg_color="Custom",
            md_bg_color=(0.06, 0.14, 0.28, 0.88),
            line_color=(0.20, 0.52, 0.84, 0.55),
            line_width=1.0,
            radius=[dp(10)],
            padding=(dp(10), dp(4)),
            size_hint_y=None,
            height=dp(42),
        )
        self._status_lbl = MDLabel(
            text="Stored privately on this device. No internet required.",
            halign="center",
            valign="center",
            theme_text_color="Custom",
            text_color=theme.ACCENT_CYAN,
            bold=True,
            font_style="Body",
            role="small",
        )
        self._status_lbl.bind(width=lambda inst, w: setattr(inst, "text_size", (max(dp(40), w), None)))
        privacy_pill.add_widget(self._status_lbl)
        self._card.add_widget(privacy_pill)

        self._primary_btn = make_button(
            text="Sign In Now",
            icon="login",
            on_release=lambda *_: self._submit_primary(),
            bg_color=theme.ACCENT_VIOLET,
            text_color=(1.0, 1.0, 1.0, 1.0),
            height_dp=48,
        )
        self._primary_btn.radius = [dp(24)]
        self._primary_btn.line_color = theme.ACCENT_VIOLET_GLOW
        self._primary_btn.line_width = 1.5
        self._card.add_widget(self._primary_btn)
        content.add_widget(self._card)

        content.add_widget(
            MDLabel(
                text="—  OR  —",
                halign="center",
                theme_text_color="Custom",
                text_color=theme.TEXT_SECONDARY,
                font_style="Label",
                role="medium",
                size_hint_y=None,
                height=dp(18),
            )
        )

        google_btn = make_button(
            text="Continue with Google",
            icon="google",
            on_release=lambda *_: self._handle_google(),
            bg_color=(0.10, 0.09, 0.22, 0.96),
            text_color=theme.TEXT_PRIMARY,
            height_dp=46,
            font_size_sp=15,
        )
        google_btn.radius = [dp(22)]
        google_btn.line_color = (0.32, 0.26, 0.56, 0.9)
        google_btn.line_width = 1.1
        content.add_widget(google_btn)

        guest_btn = make_button(
            text="Continue in Accessible Guest Mode",
            icon="account-check",
            on_release=lambda *_: self._handle_guest(),
            bg_color=theme.ACCENT_AMBER,
            text_color=theme.TEXT_DARK,
            height_dp=48,
            font_size_sp=15,
        )
        guest_btn.radius = [dp(24)]
        content.add_widget(guest_btn)

        switch_card = MDCard(
            style="filled",
            theme_bg_color="Custom",
            md_bg_color=(0, 0, 0, 0),
            size_hint_y=None,
            height=dp(26),
        )
        switch_card.bind(
            on_release=lambda *_: self._set_mode("register" if self._mode == "login" else "login", announce=True)
        )
        self._switch_mode_lbl = MDLabel(
            text="Don't have an account? [color=#A855F7][b]Sign Up[/b][/color]",
            markup=True,
            halign="center",
            theme_text_color="Custom",
            text_color=theme.TEXT_SECONDARY,
            font_style="Body",
            role="medium",
        )
        switch_card.add_widget(self._switch_mode_lbl)
        content.add_widget(switch_card)

        page.add_widget(content)
        scroll.add_widget(page)
        self.add_widget(scroll)

    def _style_tab(self, btn, active: bool) -> None:
        if btn is None:
            return
        btn.md_bg_color = theme.ACCENT_CYAN if active else theme.BG_SURFACE
        fg = theme.TEXT_DARK if active else theme.TEXT_PRIMARY
        lbl = getattr(btn, "_vm_text_label", None)
        ico = getattr(btn, "_vm_icon_widget", None)
        if lbl is not None:
            lbl.text_color = fg
        if ico is not None:
            ico.icon_color = fg

    def _set_mode(self, mode: str, announce: bool = False) -> None:
        self._mode = "register" if mode == "register" else "login"
        is_reg = self._mode == "register"
        self._style_tab(self._login_tab_btn, active=not is_reg)
        self._style_tab(self._register_tab_btn, active=is_reg)
        if self._title_lbl:
            self._title_lbl.text = "Create Local Profile" if is_reg else "Sign In to VisionMate"
        if self._hint_lbl:
            self._hint_lbl.text = (
                "Choose a name (2+ chars) and PIN/password (4+ chars)."
                if is_reg
                else "Enter your profile name and 4+ character PIN or password."
            )
        if self._confirm_wrap:
            self._confirm_wrap.height = dp(54) if is_reg else dp(0)
            self._confirm_wrap.opacity = 1 if is_reg else 0
            self._confirm_wrap.disabled = not is_reg
        if self._primary_btn:
            self._primary_btn.md_bg_color = theme.STATUS_SAFE if is_reg else theme.ACCENT_VIOLET
            self._primary_btn.line_color = theme.STATUS_SAFE if is_reg else theme.ACCENT_VIOLET_GLOW
            lbl = getattr(self._primary_btn, "_vm_text_label", None)
            ico = getattr(self._primary_btn, "_vm_icon_widget", None)
            fg = theme.TEXT_DARK if is_reg else (1.0, 1.0, 1.0, 1.0)
            if lbl is not None:
                lbl.text = "Create Account & Enter" if is_reg else "Sign In Now"
                lbl.text_color = fg
            if ico is not None:
                ico.icon = "account-plus" if is_reg else "login"
                ico.icon_color = fg
        if self._switch_mode_lbl:
            self._switch_mode_lbl.text = (
                "Already have an account? [color=#A855F7][b]Sign In[/b][/color]"
                if is_reg
                else "Don't have an account? [color=#A855F7][b]Sign Up[/b][/color]"
            )
        if self._status_lbl:
            self._status_lbl.text = (
                "Fill details above, then tap Create Account & Enter."
                if is_reg
                else "Stored privately on this device. No internet required."
            )
            self._status_lbl.text_color = theme.ACCENT_CYAN
        if announce:
            self.coordinator.speak(
                "Create account mode. Enter your name, a 4-character PIN, confirm PIN, then tap Create Account."
                if is_reg
                else "Sign in mode. Enter your name and PIN, or tap Register to create an account.",
                priority=SpeechPriority.HIGH,
                interrupt=True,
            )

    def _submit_primary(self) -> None:
        if self._mode == "register":
            self._handle_register()
        else:
            self._handle_login()

    def set_status_message(self, message: str) -> None:
        if self._status_lbl:
            self._status_lbl.text = message

    def on_enter(self, *_args) -> None:
        if self._pin_field:
            self._pin_field.text = ""
        if self._confirm_pin_field:
            self._confirm_pin_field.text = ""
        self._set_mode("login", announce=False)
        self._start_animations()
        super().on_enter(*_args)

    def on_leave(self, *_args) -> None:
        self._stop_animations()
        super().on_leave(*_args)

    def _handle_login(self) -> None:
        name = self._user_field.text if self._user_field else ""
        pin = self._pin_field.text if self._pin_field else ""
        res = self.coordinator.auth.login(name, pin)
        self._apply_auth_result(res)

    def _handle_register(self) -> None:
        name = self._user_field.text if self._user_field else ""
        pin = self._pin_field.text if self._pin_field else ""
        confirm = self._confirm_pin_field.text if self._confirm_pin_field else ""
        if confirm and pin.strip() != confirm.strip():
            self._show_error("PIN and Confirm PIN do not match. Please try again.")
            return
        res = self.coordinator.auth.register(name, pin)
        self._apply_auth_result(res)

    def _handle_guest(self) -> None:
        res = self.coordinator.auth.login_guest()
        self._apply_auth_result(res)

    def _handle_google(self) -> None:
        if self._status_lbl:
            self._status_lbl.text = "Opening browser for Google Sign-In..."
            self._status_lbl.text_color = theme.ACCENT_CYAN
        self.coordinator.speak("Opening browser for Google Sign-In.", priority=SpeechPriority.HIGH, interrupt=True)

        def _worker() -> None:
            from kivy.clock import Clock

            res = self.coordinator.auth.authenticate_with_google_browser()
            Clock.schedule_once(lambda _dt: self._apply_auth_result(res))

        import threading

        threading.Thread(target=_worker, daemon=True).start()

    def _show_error(self, msg: str) -> None:
        if self._status_lbl:
            self._status_lbl.text = msg
            self._status_lbl.text_color = theme.STATUS_DANGER
        self.coordinator.speak(msg, priority=SpeechPriority.HIGH, interrupt=True)

    def _apply_auth_result(self, res) -> None:
        if self._status_lbl:
            self._status_lbl.text = res.message
            self._status_lbl.text_color = theme.STATUS_SAFE if res.success else theme.STATUS_DANGER
        if res.success:
            self.coordinator.settings_mgr.update(active_user=res.username)
            if self.app_ref and self.app_ref.sm and self.app_ref.sm.has_screen("home"):
                home_scr = self.app_ref.sm.get_screen("home")
                if hasattr(home_scr, "request_landing"):
                    home_scr.request_landing()
            self.go_to("home")
        else:
            self.coordinator.speak(res.message, priority=SpeechPriority.HIGH, interrupt=True)
