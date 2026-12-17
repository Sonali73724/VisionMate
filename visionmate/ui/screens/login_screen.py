"""Screen 3: Accessible Login, Registration, and Instant Guest Access Screen."""

from __future__ import annotations

from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.widget import Widget
from kivymd.uix.card import MDCard
from kivymd.uix.label import MDLabel
from kivymd.uix.textfield import MDTextField, MDTextFieldHintText

from visionmate.ui import theme
from visionmate.ui.widgets import VisionMateBaseScreen, make_button
from visionmate.voice import SpeechPriority


class LoginScreen(VisionMateBaseScreen):
    screen_title = "Sign In"
    spoken_intro = "Sign in screen. Enter your name and PIN, or tap Continue as Guest for immediate access."

    def __init__(self, coordinator, app_ref, **kwargs) -> None:
        super().__init__(coordinator, app_ref, **kwargs)
        self._user_field: MDTextField | None = None
        self._pin_field: MDTextField | None = None
        self._status_lbl: MDLabel | None = None

    def build_ui(self) -> None:
        root = BoxLayout(orientation="vertical", padding=dp(20), spacing=dp(14))
        root.add_widget(self.build_header("Account & Access", show_back=False, show_mic=True))

        card = MDCard(
            style="filled",
            theme_bg_color="Custom",
            md_bg_color=theme.BG_SURFACE,
            radius=theme.CARD_RADIUS,
            orientation="vertical",
            padding=dp(18),
            spacing=dp(14),
            size_hint_y=None,
            height=dp(330),
        )
        card.add_widget(
            MDLabel(
                text="Sign In or Create Local Profile",
                theme_text_color="Custom",
                text_color=theme.TEXT_PRIMARY,
                bold=True,
                font_style="Title",
                role="large",
                size_hint_y=None,
                height=dp(34),
            )
        )

        self._user_field = MDTextField(
            MDTextFieldHintText(text="Your Name"),
            mode="outlined",
            size_hint_y=None,
            height=dp(56),
        )
        self._pin_field = MDTextField(
            MDTextFieldHintText(text="4+ Digit PIN or Password"),
            mode="outlined",
            password=True,
            size_hint_y=None,
            height=dp(56),
        )
        card.add_widget(self._user_field)
        card.add_widget(self._pin_field)

        self._status_lbl = MDLabel(
            text="Stored privately on your device.",
            theme_text_color="Custom",
            text_color=theme.TEXT_SECONDARY,
            size_hint_y=None,
            height=dp(36),
        )
        card.add_widget(self._status_lbl)

        btn_row = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(56), spacing=dp(10))
        btn_row.add_widget(
            make_button(
                text="Sign In",
                icon="login",
                on_release=lambda *_: self._handle_login(),
                bg_color=theme.ACCENT_CYAN,
                text_color=theme.TEXT_DARK,
                size_hint_x=0.5,
            )
        )
        btn_row.add_widget(
            make_button(
                text="Register",
                icon="account-plus",
                on_release=lambda *_: self._handle_register(),
                bg_color=theme.BG_SURFACE_ALT,
                text_color=theme.TEXT_PRIMARY,
                size_hint_x=0.5,
            )
        )
        card.add_widget(btn_row)
        root.add_widget(card)

        root.add_widget(
            make_button(
                text="Continue in Accessible Guest Mode",
                icon="account-check",
                on_release=lambda *_: self._handle_guest(),
                bg_color=theme.ACCENT_AMBER,
                text_color=theme.TEXT_DARK,
                height_dp=60,
            )
        )
        root.add_widget(Widget())
        self.add_widget(root)

    def on_enter(self, *_args) -> None:
        if self._pin_field:
            self._pin_field.text = ""
        if self._status_lbl:
            self._status_lbl.text = "Stored privately on your device."
            self._status_lbl.text_color = theme.TEXT_SECONDARY
        super().on_enter(*_args)

    def _handle_login(self) -> None:
        res = self.coordinator.auth.login(self._user_field.text, self._pin_field.text)
        self._apply_auth_result(res)

    def _handle_register(self) -> None:
        res = self.coordinator.auth.register(self._user_field.text, self._pin_field.text)
        self._apply_auth_result(res)

    def _handle_guest(self) -> None:
        res = self.coordinator.auth.login_guest()
        self._apply_auth_result(res)

    def _apply_auth_result(self, res) -> None:
        if self._status_lbl:
            self._status_lbl.text = res.message
            self._status_lbl.text_color = theme.STATUS_SAFE if res.success else theme.STATUS_DANGER
        self.coordinator.speak(res.message, priority=SpeechPriority.HIGH, interrupt=True)
        if res.success:
            self.coordinator.settings_mgr.update(active_user=res.username)
            self.go_to("home")
