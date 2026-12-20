"""Screen 3: Accessible Login, Registration, and Instant Guest Access Screen."""

from __future__ import annotations

from pathlib import Path

from kivy.animation import Animation
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.image import Image
from kivymd.uix.button import MDIconButton
from kivymd.uix.card import MDCard
from kivymd.uix.label import MDIcon, MDLabel
from kivymd.uix.textfield import MDTextField, MDTextFieldHintText

from visionmate.ui import theme
from visionmate.ui.widgets import VisionMateBaseScreen, make_button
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

    @staticmethod
    def _make_mini_callout(icon_name: str, title: str, dist: str, pos_hint: dict) -> MDCard:
        pill = MDCard(
            style="filled",
            theme_bg_color="Custom",
            md_bg_color=(0.10, 0.05, 0.22, 0.88),
            line_color=(0.68, 0.38, 1.0, 0.95),
            line_width=1.2,
            radius=[dp(12)],
            orientation="horizontal",
            padding=(dp(10), dp(4)),
            spacing=dp(8),
            size_hint=(None, None),
            size=(dp(124), dp(38)),
            pos_hint=pos_hint,
        )
        pill.add_widget(
            MDIcon(
                icon=icon_name,
                theme_icon_color="Custom",
                icon_color=(0.98, 0.98, 1.0, 1.0),
                font_size=dp(18),
                pos_hint={"center_y": 0.5},
            )
        )
        col = BoxLayout(orientation="vertical", spacing=dp(1), pos_hint={"center_y": 0.5})
        col.add_widget(
            MDLabel(
                text=title,
                theme_text_color="Custom",
                text_color=(1.0, 1.0, 1.0, 1.0),
                bold=True,
                font_style="Label",
                role="small",
                size_hint_y=None,
                height=dp(15),
            )
        )
        col.add_widget(
            MDLabel(
                text=dist,
                theme_text_color="Custom",
                text_color=(0.88, 0.84, 0.98, 1.0),
                font_style="Body",
                role="small",
                size_hint_y=None,
                height=dp(13),
            )
        )
        pill.add_widget(col)
        return pill

    def _start_hero_animation(self) -> None:
        if self._hero_img is None:
            return
        Animation.cancel_all(self._hero_img)
        anim = (
            Animation(pos_hint={"x": -0.04, "y": -0.03}, size_hint=(1.10, 1.10), duration=7.0, t="in_out_sine")
            + Animation(pos_hint={"x": 0.0, "y": 0.0}, size_hint=(1.04, 1.04), duration=7.0, t="in_out_sine")
        )
        anim.repeat = True
        anim.start(self._hero_img)
        self._hero_anim = anim

    def build_ui(self) -> None:
        root = FloatLayout()

        # Full-screen animated background image
        hero_path = Path(__file__).resolve().parents[3] / "assets" / "icons" / "home_hero.jpg"
        if hero_path.exists():
            self._hero_img = Image(
                source=str(hero_path),
                fit_mode="cover",
                size_hint=(1.04, 1.04),
                pos_hint={"x": 0.0, "y": 0.0},
            )
            root.add_widget(self._hero_img)
            self._start_hero_animation()

        # Dark purple-indigo readability scrim over bottom 72% of background
        root.add_widget(
            MDCard(
                style="filled",
                theme_bg_color="Custom",
                md_bg_color=(0.04, 0.03, 0.11, 0.72),
                radius=[0],
                size_hint=(1, 0.74),
                pos_hint={"x": 0, "y": 0},
            )
        )

        # Floating top controls & AR callouts over the upper background
        mic_btn = MDIconButton(
            icon="microphone",
            style="filled",
            theme_bg_color="Custom",
            md_bg_color=theme.ACCENT_AMBER,
            theme_icon_color="Custom",
            icon_color=theme.TEXT_DARK,
            size_hint=(None, None),
            size=(dp(42), dp(42)),
            pos_hint={"x": 0.04, "top": 0.97},
        )
        mic_btn.bind(on_release=lambda *_: self.trigger_quick_voice())
        root.add_widget(mic_btn)

        # Single-page foreground layout (no ScrollView)
        body = BoxLayout(
            orientation="vertical",
            spacing=dp(8),
            padding=(dp(16), dp(132), dp(16), dp(12)),
            size_hint=(1, 1),
        )

        # Brand identity section with circular glowing badge
        brand_row = BoxLayout(orientation="vertical", spacing=dp(2), size_hint_y=None, height=dp(86))
        eye_badge = MDCard(
            style="filled",
            theme_bg_color="Custom",
            md_bg_color=(0.09, 0.05, 0.20, 0.95),
            line_color=(0.68, 0.38, 1.0, 1.0),
            line_width=1.5,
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
                icon_color=(0.82, 0.62, 1.0, 1.0),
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
        body.add_widget(brand_row)

        # Glassmorphic form container
        self._card = MDCard(
            style="filled",
            theme_bg_color="Custom",
            md_bg_color=(0.06, 0.05, 0.14, 0.90),
            line_color=(0.35, 0.24, 0.58, 0.90),
            line_width=1.1,
            radius=[dp(20)],
            orientation="vertical",
            padding=(dp(14), dp(12)),
            spacing=dp(7),
            size_hint_y=None,
            height=dp(298),
        )
        self._title_lbl = MDLabel(
            text="Welcome Back",
            halign="center",
            theme_text_color="Custom",
            text_color=theme.TEXT_PRIMARY,
            bold=True,
            font_style="Title",
            role="large",
            size_hint_y=None,
            height=dp(24),
        )
        self._hint_lbl = MDLabel(
            text="Sign in to continue using VisionMate",
            halign="center",
            theme_text_color="Custom",
            text_color=theme.TEXT_SECONDARY,
            font_style="Body",
            role="small",
            size_hint_y=None,
            height=dp(18),
        )
        self._card.add_widget(self._title_lbl)
        self._card.add_widget(self._hint_lbl)

        self._user_field = MDTextField(
            MDTextFieldHintText(text="Your Name (e.g. Sonali)"),
            mode="outlined",
            size_hint_y=None,
            height=dp(50),
        )
        self._pin_field = MDTextField(
            MDTextFieldHintText(text="PIN or Password (min 4 characters)"),
            mode="outlined",
            password=True,
            size_hint_y=None,
            height=dp(50),
        )
        self._card.add_widget(self._user_field)
        self._card.add_widget(self._pin_field)

        self._confirm_wrap = BoxLayout(orientation="vertical", size_hint_y=None, height=dp(0), opacity=0)
        self._confirm_pin_field = MDTextField(
            MDTextFieldHintText(text="Confirm PIN or Password"),
            mode="outlined",
            password=True,
            size_hint_y=None,
            height=dp(50),
        )
        self._confirm_wrap.add_widget(self._confirm_pin_field)
        self._confirm_wrap.disabled = True
        self._card.add_widget(self._confirm_wrap)

        self._status_lbl = MDLabel(
            text="Stored privately on this device. No internet required.",
            halign="center",
            theme_text_color="Custom",
            text_color=(0.80, 0.62, 1.0, 1.0),
            bold=True,
            font_style="Body",
            role="small",
            size_hint_y=None,
            height=dp(20),
        )
        self._card.add_widget(self._status_lbl)

        self._primary_btn = make_button(
            text="Login",
            icon="login",
            on_release=lambda *_: self._submit_primary(),
            bg_color=(0.45, 0.16, 0.88, 1.0),
            text_color=(1.0, 1.0, 1.0, 1.0),
            height_dp=48,
        )
        self._primary_btn.radius = [dp(24)]
        self._primary_btn.line_color = (0.78, 0.58, 1.0, 1.0)
        self._primary_btn.line_width = 1.5
        self._card.add_widget(self._primary_btn)
        body.add_widget(self._card)

        body.add_widget(
            MDLabel(
                text="—  Or  —",
                halign="center",
                theme_text_color="Custom",
                text_color=theme.TEXT_SECONDARY,
                font_style="Label",
                role="medium",
                size_hint_y=None,
                height=dp(16),
            )
        )

        alt_row = BoxLayout(orientation="horizontal", spacing=dp(10), size_hint_y=None, height=dp(46))
        alt_row.add_widget(
            make_button(
                text="Google",
                icon="google",
                on_release=lambda *_: self._handle_google(),
                bg_color=(0.96, 0.96, 0.98, 1.0),
                text_color=theme.TEXT_DARK,
                height_dp=46,
                font_size_sp=15,
                size_hint_x=0.5,
            )
        )
        alt_row.add_widget(
            make_button(
                text="Guest Mode",
                icon="account-check",
                on_release=lambda *_: self._handle_guest(),
                bg_color=theme.ACCENT_AMBER,
                text_color=theme.TEXT_DARK,
                height_dp=46,
                font_size_sp=15,
                size_hint_x=0.5,
            )
        )
        body.add_widget(alt_row)

        switch_card = MDCard(
            style="filled",
            theme_bg_color="Custom",
            md_bg_color=(0, 0, 0, 0),
            size_hint_y=None,
            height=dp(26),
        )
        switch_card.bind(on_release=lambda *_: self._set_mode("register" if self._mode == "login" else "login", announce=True))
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
        body.add_widget(switch_card)

        root.add_widget(body)
        self.add_widget(root)

    def _style_tab(self, btn, active: bool) -> None:
        if btn is None:
            return
        btn.md_bg_color = theme.ACCENT_CYAN if active else theme.BG_SURFACE_ALT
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
            self._title_lbl.text = "Create Account" if is_reg else "Welcome Back"
        if self._hint_lbl:
            self._hint_lbl.text = (
                "Choose a name (2+ chars) and PIN/password (4+ chars)"
                if is_reg
                else "Sign in to continue using VisionMate"
            )
        if self._confirm_wrap:
            self._confirm_wrap.height = dp(52) if is_reg else dp(0)
            self._confirm_wrap.opacity = 1 if is_reg else 0
            self._confirm_wrap.disabled = not is_reg
        if self._card:
            self._card.height = dp(356) if is_reg else dp(298)
        if self._primary_btn:
            self._primary_btn.md_bg_color = theme.STATUS_SAFE if is_reg else (0.45, 0.16, 0.88, 1.0)
            lbl = getattr(self._primary_btn, "_vm_text_label", None)
            ico = getattr(self._primary_btn, "_vm_icon_widget", None)
            if lbl is not None:
                lbl.text = "Create Account" if is_reg else "Login"
            if ico is not None:
                ico.icon = "account-plus" if is_reg else "login"
        if self._switch_mode_lbl:
            self._switch_mode_lbl.text = (
                "Already have an account? [color=#A855F7][b]Sign In[/b][/color]"
                if is_reg
                else "Don't have an account? [color=#A855F7][b]Sign Up[/b][/color]"
            )
        if self._status_lbl:
            self._status_lbl.text = (
                "Fill details above, then tap Create Account."
                if is_reg
                else "Stored privately on this device. No internet required."
            )
            self._status_lbl.text_color = (0.75, 0.52, 1.0, 1.0)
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
        super().on_enter(*_args)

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
        self.coordinator.speak(res.message, priority=SpeechPriority.HIGH, interrupt=True)
        if res.success:
            self.coordinator.settings_mgr.update(active_user=res.username)
            self.go_to("home")
