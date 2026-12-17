"""Screen 2: Accessible voice-guided Onboarding Screen."""

from __future__ import annotations

from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.widget import Widget
from kivymd.uix.card import MDCard
from kivymd.uix.label import MDIcon, MDLabel

from visionmate.config.constants import SAFETY_DISCLAIMER
from visionmate.ui import theme
from visionmate.ui.widgets import VisionMateBaseScreen, make_button
from visionmate.voice import SpeechPriority


_SLIDES: tuple[tuple[str, str, str], ...] = (
    (
        "eye-outline",
        "Real-Time Vision & Obstacles",
        "Point your phone camera ahead to hear nearby objects, people, and immediate obstacle warnings with gentle vibration alerts.",
    ),
    (
        "text-recognition",
        "Instant Document & Label Reading",
        "Scan medicine bottles, books, menus, and banknotes. Pause, resume, or repeat spoken text anytime.",
    ),
    (
        "microphone",
        "Full Voice Control",
        "Speak naturally: 'What is in front of me?', 'Find my water bottle', 'Read this text', or 'Emergency SOS'.",
    ),
    (
        "shield-check",
        "Safety & Independence",
        SAFETY_DISCLAIMER,
    ),
)


class OnboardingScreen(VisionMateBaseScreen):
    screen_title = "Welcome Tour"

    def __init__(self, coordinator, app_ref, **kwargs) -> None:
        super().__init__(coordinator, app_ref, **kwargs)
        self._slide_idx = 0
        self._icon_widget: MDIcon | None = None
        self._title_lbl: MDLabel | None = None
        self._body_lbl: MDLabel | None = None
        self._step_lbl: MDLabel | None = None
        self._next_btn = None

    def build_ui(self) -> None:
        root = BoxLayout(orientation="vertical", padding=dp(18), spacing=dp(14))
        root.add_widget(self.build_header("Getting Started", show_back=False, show_mic=True))

        self._step_lbl = MDLabel(
            text="Step 1 of 4",
            halign="center",
            theme_text_color="Custom",
            text_color=theme.ACCENT_AMBER,
            bold=True,
            size_hint_y=None,
            height=dp(30),
        )
        root.add_widget(self._step_lbl)

        card = MDCard(
            style="filled",
            theme_bg_color="Custom",
            md_bg_color=theme.BG_SURFACE,
            radius=theme.CARD_RADIUS,
            orientation="vertical",
            padding=dp(24),
            spacing=dp(16),
        )
        icon_row = BoxLayout(size_hint_y=None, height=dp(72))
        icon_row.add_widget(Widget())
        self._icon_widget = MDIcon(
            icon=_SLIDES[0][0],
            theme_icon_color="Custom",
            icon_color=theme.ACCENT_CYAN,
            font_size=dp(64),
            size_hint=(None, None),
            size=(dp(72), dp(72)),
        )
        icon_row.add_widget(self._icon_widget)
        icon_row.add_widget(Widget())
        card.add_widget(icon_row)

        self._title_lbl = MDLabel(
            text=_SLIDES[0][1],
            halign="center",
            theme_text_color="Custom",
            text_color=theme.TEXT_PRIMARY,
            bold=True,
            font_style="Headline",
            role="small",
            size_hint_y=None,
            height=dp(68),
        )
        card.add_widget(self._title_lbl)

        self._body_lbl = MDLabel(
            text=_SLIDES[0][2],
            halign="center",
            theme_text_color="Custom",
            text_color=theme.TEXT_SECONDARY,
            font_style="Body",
            role="large",
        )
        card.add_widget(self._body_lbl)
        root.add_widget(card)

        root.add_widget(
            make_button(
                text="Read Slide Aloud",
                icon="volume-high",
                on_release=lambda *_: self._speak_current_slide(),
                bg_color=theme.BG_SURFACE_ALT,
                text_color=theme.TEXT_PRIMARY,
                height_dp=50,
            )
        )

        nav_row = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(58), spacing=dp(12))
        nav_row.add_widget(
            make_button(
                text="Previous",
                icon="chevron-left",
                on_release=lambda *_: self._prev(),
                bg_color=theme.BG_SURFACE,
                text_color=theme.TEXT_PRIMARY,
                height_dp=56,
                size_hint_x=0.45,
            )
        )
        self._next_btn = make_button(
            text="Next",
            icon="chevron-right",
            on_release=lambda *_: self._next(),
            bg_color=theme.ACCENT_CYAN,
            text_color=theme.TEXT_DARK,
            height_dp=56,
            size_hint_x=0.55,
        )
        nav_row.add_widget(self._next_btn)
        root.add_widget(nav_row)

        root.add_widget(
            make_button(
                text="Skip Tour",
                on_release=lambda *_: self._finish(),
                bg_color=theme.BG_PRIMARY,
                text_color=theme.TEXT_SECONDARY,
                height_dp=44,
            )
        )
        self.add_widget(root)

    def on_enter(self, *_args) -> None:
        self._render_slide()

    def _render_slide(self) -> None:
        if self._icon_widget is None:
            return
        icon, title, body = _SLIDES[self._slide_idx]
        self._icon_widget.icon = icon
        self._title_lbl.text = title
        self._body_lbl.text = body
        self._step_lbl.text = f"Step {self._slide_idx + 1} of {len(_SLIDES)}"
        self._speak_current_slide()

    def _speak_current_slide(self) -> None:
        _, title, body = _SLIDES[self._slide_idx]
        self.coordinator.speak(f"{title}. {body}", priority=SpeechPriority.HIGH, interrupt=True)

    def _prev(self) -> None:
        if self._slide_idx > 0:
            self._slide_idx -= 1
            self._render_slide()

    def _next(self) -> None:
        if self._slide_idx < len(_SLIDES) - 1:
            self._slide_idx += 1
            self._render_slide()
        else:
            self._finish()

    def _finish(self) -> None:
        self.coordinator.settings_mgr.update(onboarding_completed=True)
        self.go_to("login")
