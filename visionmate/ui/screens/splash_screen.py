"""Screen 1: Branded Splash Screen with custom vector eye-sonar logo."""

from __future__ import annotations

from kivy.clock import Clock
from kivy.graphics import Color, Ellipse, Line
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.image import Image
from kivy.uix.widget import Widget
from kivymd.uix.card import MDCard
from kivymd.uix.label import MDLabel

from visionmate.config.constants import APP_NAME, APP_TAGLINE
from visionmate.core.platform_utils import get_asset_path
from visionmate.ui import theme
from visionmate.ui.widgets import VisionMateBaseScreen, make_button
from visionmate.voice import SpeechPriority


class _VisionLogoWidget(Widget):
    def __init__(self, **kwargs) -> None:
        super().__init__(size_hint=(None, None), size=(dp(140), dp(140)), **kwargs)
        self.bind(pos=self._redraw, size=self._redraw)

    def _redraw(self, *_args) -> None:
        self.canvas.clear()
        cx, cy = self.center_x, self.center_y
        with self.canvas:
            Color(*theme.ACCENT_CYAN[:3], 0.18)
            Ellipse(pos=(cx - dp(66), cy - dp(66)), size=(dp(132), dp(132)))
            Color(*theme.ACCENT_CYAN)
            Line(circle=(cx, cy, dp(56)), width=2.4)
            Color(*theme.ACCENT_AMBER)
            Line(circle=(cx, cy, dp(36)), width=2.2)
            Color(*theme.ACCENT_CYAN)
            Ellipse(pos=(cx - dp(16), cy - dp(16)), size=(dp(32), dp(32)))
            Color(*theme.TEXT_PRIMARY)
            Ellipse(pos=(cx - dp(6), cy - dp(6)), size=(dp(12), dp(12)))


class SplashScreen(VisionMateBaseScreen):
    screen_title = APP_NAME

    def __init__(self, coordinator, app_ref, **kwargs) -> None:
        super().__init__(coordinator, app_ref, **kwargs)
        self._auto_event = None

    def build_ui(self) -> None:
        root = BoxLayout(
            orientation="vertical",
            padding=dp(28),
            spacing=dp(22),
        )
        root.add_widget(Widget(size_hint_y=0.25))

        logo_wrap = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(160))
        logo_wrap.add_widget(Widget())
        icon_path = get_asset_path("icons", "app_icon.png")
        if icon_path.exists():
            logo_card = MDCard(
                style="filled",
                theme_bg_color="Custom",
                md_bg_color=(0.043, 0.075, 0.125, 1),
                radius=[dp(30)],
                padding=dp(6),
                size_hint=(None, None),
                size=(dp(156), dp(156)),
            )
            logo_card.add_widget(Image(source=str(icon_path), fit_mode="contain"))
            logo_wrap.add_widget(logo_card)
        else:
            logo_wrap.add_widget(_VisionLogoWidget())
        logo_wrap.add_widget(Widget())
        root.add_widget(logo_wrap)

        root.add_widget(
            MDLabel(
                text=APP_NAME,
                halign="center",
                theme_text_color="Custom",
                text_color=theme.TEXT_PRIMARY,
                bold=True,
                font_style="Display",
                role="small",
                size_hint_y=None,
                height=dp(56),
            )
        )
        root.add_widget(
            MDLabel(
                text="AI Smart Assistant for Visual Independence",
                halign="center",
                theme_text_color="Custom",
                text_color=theme.ACCENT_CYAN,
                font_style="Title",
                role="medium",
                size_hint_y=None,
                height=dp(36),
            )
        )
        root.add_widget(
            MDLabel(
                text=f'"{APP_TAGLINE}"',
                halign="center",
                theme_text_color="Custom",
                text_color=theme.TEXT_SECONDARY,
                font_style="Body",
                role="large",
                size_hint_y=None,
                height=dp(56),
            )
        )

        root.add_widget(Widget(size_hint_y=0.20))
        root.add_widget(
            make_button(
                text="Continue",
                icon="arrow-right",
                on_release=lambda *_: self._advance(),
                bg_color=theme.ACCENT_AMBER,
                text_color=theme.TEXT_DARK,
                height_dp=56,
            )
        )
        self.add_widget(root)

    def on_enter(self, *_args) -> None:
        self.coordinator.audio_cues.play("ready")
        self.coordinator.speak(
            f"Welcome to {APP_NAME}. {APP_TAGLINE}",
            priority=SpeechPriority.HIGH,
        )
        self._auto_event = Clock.schedule_once(lambda _dt: self._advance(), 2.2)

    def on_leave(self, *_args) -> None:
        if self._auto_event is not None:
            self._auto_event.cancel()
            self._auto_event = None

    def _advance(self) -> None:
        if self._auto_event is not None:
            self._auto_event.cancel()
            self._auto_event = None
        s = self.coordinator.settings_mgr.settings
        if not s.onboarding_completed:
            self.go_to("onboarding")
        elif s.active_user:
            self.go_to("home")
        else:
            self.go_to("login")
