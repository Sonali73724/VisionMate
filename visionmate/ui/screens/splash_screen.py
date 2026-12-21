"""Screen 1: Branded Splash Screen with animated neon sonar halo and VisionMate logo."""

from __future__ import annotations

import math

from kivy.clock import Clock
from kivy.graphics import Color, Ellipse, Line
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout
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
        super().__init__(size_hint=(None, None), size=(dp(186), dp(186)), **kwargs)
        self._phase = 0.0
        self._event = None
        self.bind(pos=self._redraw, size=self._redraw)

    def start(self) -> None:
        if self._event is None:
            self._event = Clock.schedule_interval(self._tick, 1.0 / 24.0)
        self._redraw()

    def stop(self) -> None:
        if self._event is not None:
            self._event.cancel()
            self._event = None

    def _tick(self, dt: float) -> None:
        if self.get_root_window() is None:
            self.stop()
            return
        self._phase = (self._phase + dt * 2.2) % (math.tau * 4.0)
        self._redraw()

    def _redraw(self, *_args) -> None:
        self.canvas.clear()
        cx, cy = self.center_x, self.center_y
        p = self._phase
        r_outer = dp(82) + dp(7) * math.sin(p)
        r_mid = dp(68) + dp(4) * math.cos(p * 1.3)
        with self.canvas:
            Color(0.48, 0.22, 0.96, 0.14 + 0.06 * math.sin(p))
            Ellipse(pos=(cx - r_outer, cy - r_outer), size=(r_outer * 2, r_outer * 2))
            Color(0.66, 0.35, 0.98, 0.55)
            Line(circle=(cx, cy, r_outer), width=dp(1.6))
            Color(*theme.ACCENT_CYAN[:3], 0.65)
            Line(circle=(cx, cy, r_mid), width=dp(1.8))
            Color(*theme.ACCENT_AMBER[:3], 0.70)
            Line(circle=(cx, cy, dp(52)), width=dp(1.4))


class SplashScreen(VisionMateBaseScreen):
    screen_title = APP_NAME

    def __init__(self, coordinator, app_ref, **kwargs) -> None:
        super().__init__(coordinator, app_ref, **kwargs)
        self._auto_event = None
        self._halo: _VisionLogoWidget | None = None

    def build_ui(self) -> None:
        root = BoxLayout(
            orientation="vertical",
            padding=dp(28),
            spacing=dp(18),
        )
        root.add_widget(Widget(size_hint_y=0.18))

        logo_wrap = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(196))
        logo_wrap.add_widget(Widget())

        center_box = FloatLayout(size_hint=(None, None), size=(dp(196), dp(196)))
        self._halo = _VisionLogoWidget(pos_hint={"center_x": 0.5, "center_y": 0.5})
        center_box.add_widget(self._halo)

        icon_path = get_asset_path("icons", "app_icon.png")
        if icon_path.exists():
            logo_card = MDCard(
                style="filled",
                theme_bg_color="Custom",
                md_bg_color=(0.08, 0.05, 0.19, 0.96),
                line_color=(0.66, 0.35, 0.98, 0.9),
                line_width=1.8,
                radius=[dp(30)],
                padding=dp(8),
                size_hint=(None, None),
                size=(dp(124), dp(124)),
                pos_hint={"center_x": 0.5, "center_y": 0.5},
            )
            logo_card.add_widget(Image(source=str(icon_path), fit_mode="contain"))
            center_box.add_widget(logo_card)

        logo_wrap.add_widget(center_box)
        logo_wrap.add_widget(Widget())
        root.add_widget(logo_wrap)

        root.add_widget(
            MDLabel(
                text="[color=#FFFFFF]Vision[/color][color=#A855F7]Mate[/color]",
                markup=True,
                halign="center",
                bold=True,
                font_style="Display",
                role="small",
                size_hint_y=None,
                height=dp(54),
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
                height=dp(34),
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
                height=dp(52),
            )
        )

        root.add_widget(Widget(size_hint_y=0.18))
        btn = make_button(
            text="Tap to Continue",
            icon="arrow-right",
            on_release=lambda *_: self._advance(),
            bg_color=theme.ACCENT_VIOLET,
            text_color=(1.0, 1.0, 1.0, 1.0),
            height_dp=56,
        )
        btn.radius = [dp(28)]
        btn.line_color = theme.ACCENT_VIOLET_GLOW
        btn.line_width = 1.6
        root.add_widget(btn)
        self.add_widget(root)

    def on_enter(self, *_args) -> None:
        if self._backdrop is not None:
            self._backdrop.start()
        if self._halo is not None:
            self._halo.start()
        self.coordinator.audio_cues.play("ready")
        self.coordinator.speak(
            f"Welcome to {APP_NAME}. {APP_TAGLINE}",
            priority=SpeechPriority.HIGH,
        )
        self._auto_event = Clock.schedule_once(lambda _dt: self._advance(), 2.2)

    def on_leave(self, *_args) -> None:
        if self._halo is not None:
            self._halo.stop()
        super().on_leave(*_args)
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
