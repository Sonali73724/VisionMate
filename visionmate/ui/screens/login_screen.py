"""Screen 3: Accessible Login, Registration, and Instant Guest Access Screen."""

from __future__ import annotations

from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.scrollview import ScrollView
from kivymd.uix.card import MDCard
from kivymd.uix.label import MDLabel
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

    def build_ui(self) -> None:
        root = BoxLayout(orientation="vertical", padding=dp(16), spacing=dp(12))
        root.add_widget(self.build_header("Account & Access", show_back=False, show_mic=True))

        scroll = ScrollView(size_hint_y=1)
        body = BoxLayout(orientation="vertical", spacing=dp(14), size_hint_y=None, padding=(0, dp(4)))
        body.bind(minimum_height=body.setter("height"))

        tab_row = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(52), spacing=dp(10))
        self._login_tab_btn = make_button(
            text="Sign In",
            icon="login",
            on_release=lambda *_: self._set_mode("login", announce=True),
            bg_color=theme.ACCENT_CYAN,
            text_color=theme.TEXT_DARK,
            height_dp=50,
            font_size_sp=15,
            size_hint_x=0.5,
        )
        self._register_tab_btn = make_button(
            text="Register",
            icon="account-plus",
            on_release=lambda *_: self._set_mode("register", announce=True),
            bg_color=theme.BG_SURFACE_ALT,
            text_color=theme.TEXT_PRIMARY,
            height_dp=50,
            font_size_sp=15,
            size_hint_x=0.5,
        )
        tab_row.add_widget(self._login_tab_btn)
        tab_row.add_widget(self._register_tab_btn)
        body.add_widget(tab_row)

        self._card = MDCard(
            style="filled",
            theme_bg_color="Custom",
            md_bg_color=theme.BG_SURFACE,
            radius=theme.CARD_RADIUS,
            orientation="vertical",
            padding=dp(16),
            spacing=dp(12),
            size_hint_y=None,
            height=dp(390),
        )
        self._title_lbl = MDLabel(
            text="Sign In to VisionMate",
            theme_text_color="Custom",
            text_color=theme.TEXT_PRIMARY,
            bold=True,
            font_style="Title",
            role="large",
            size_hint_y=None,
            height=dp(32),
        )
        self._hint_lbl = MDLabel(
            text="Enter your profile name and 4+ character PIN or password.",
            theme_text_color="Custom",
            text_color=theme.TEXT_SECONDARY,
            size_hint_y=None,
            height=dp(38),
        )
        self._card.add_widget(self._title_lbl)
        self._card.add_widget(self._hint_lbl)

        self._user_field = MDTextField(
            MDTextFieldHintText(text="Your Name (e.g. Sonali)"),
            mode="outlined",
            size_hint_y=None,
            height=dp(58),
        )
        self._pin_field = MDTextField(
            MDTextFieldHintText(text="PIN or Password (min 4 characters)"),
            mode="outlined",
            password=True,
            size_hint_y=None,
            height=dp(58),
        )
        self._card.add_widget(self._user_field)
        self._card.add_widget(self._pin_field)

        self._confirm_wrap = BoxLayout(orientation="vertical", size_hint_y=None, height=dp(0), opacity=0)
        self._confirm_pin_field = MDTextField(
            MDTextFieldHintText(text="Confirm PIN or Password"),
            mode="outlined",
            password=True,
            size_hint_y=None,
            height=dp(58),
        )
        self._confirm_wrap.add_widget(self._confirm_pin_field)
        self._confirm_wrap.disabled = True
        self._card.add_widget(self._confirm_wrap)

        self._status_lbl = MDLabel(
            text="Stored privately on this device. No internet required.",
            theme_text_color="Custom",
            text_color=theme.ACCENT_CYAN,
            bold=True,
            size_hint_y=None,
            height=dp(44),
        )
        self._card.add_widget(self._status_lbl)

        self._primary_btn = make_button(
            text="Sign In Now",
            icon="login",
            on_release=lambda *_: self._submit_primary(),
            bg_color=theme.ACCENT_CYAN,
            text_color=theme.TEXT_DARK,
            height_dp=56,
        )
        self._card.add_widget(self._primary_btn)
        body.add_widget(self._card)

        body.add_widget(
            make_button(
                text="Continue in Accessible Guest Mode",
                icon="account-check",
                on_release=lambda *_: self._handle_guest(),
                bg_color=theme.ACCENT_AMBER,
                text_color=theme.TEXT_DARK,
                height_dp=58,
            )
        )
        scroll.add_widget(body)
        root.add_widget(scroll)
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
            self._title_lbl.text = "Create Local Profile" if is_reg else "Sign In to VisionMate"
        if self._hint_lbl:
            self._hint_lbl.text = (
                "Choose a name (2+ chars) and PIN/password (4+ chars)."
                if is_reg
                else "Enter your profile name and 4+ character PIN or password."
            )
        if self._confirm_wrap:
            self._confirm_wrap.height = dp(60) if is_reg else dp(0)
            self._confirm_wrap.opacity = 1 if is_reg else 0
            self._confirm_wrap.disabled = not is_reg
        if self._card:
            self._card.height = dp(462) if is_reg else dp(390)
        if self._primary_btn:
            self._primary_btn.md_bg_color = theme.STATUS_SAFE if is_reg else theme.ACCENT_CYAN
            lbl = getattr(self._primary_btn, "_vm_text_label", None)
            ico = getattr(self._primary_btn, "_vm_icon_widget", None)
            if lbl is not None:
                lbl.text = "Create Account & Enter" if is_reg else "Sign In Now"
            if ico is not None:
                ico.icon = "account-plus" if is_reg else "login"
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
