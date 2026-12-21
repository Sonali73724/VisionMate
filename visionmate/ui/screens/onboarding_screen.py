"""Screen 2: Accessible voice-guided Onboarding Screen with animated hero & AR preview."""

from __future__ import annotations

from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.image import Image
from kivy.uix.widget import Widget
from kivymd.uix.card import MDCard
from kivymd.uix.label import MDIcon, MDLabel

from visionmate.config.constants import SAFETY_DISCLAIMER
from visionmate.core.platform_utils import get_asset_path
from visionmate.ui import theme
from visionmate.ui.widgets import AnimatedARScanOverlay, VisionMateBaseScreen, make_button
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
        self._hero_img: Image | None = None
        self._scan_overlay: AnimatedARScanOverlay | None = None
        self._next_btn = None

    def build_ui(self) -> None:
        root = BoxLayout(orientation="vertical", padding=dp(16), spacing=dp(10))
        root.add_widget(self.build_header("Getting Started", show_back=False, show_mic=True))

        self._step_lbl = MDLabel(
            text="Step 1 of 4",
            halign="center",
            theme_text_color="Custom",
            text_color=theme.ACCENT_AMBER,
            bold=True,
            size_hint_y=None,
            height=dp(24),
        )
        root.add_widget(self._step_lbl)

        # Animated visual showcase using user's actual hero artwork
        showcase = MDCard(
            style="filled",
            theme_bg_color="Custom",
            md_bg_color=(0.06, 0.04, 0.14, 0.96),
            line_color=(0.56, 0.30, 0.94, 0.85),
            line_width=1.4,
            radius=[dp(18)],
            size_hint_y=0.34,
        )
        hero_wrap = FloatLayout(size_hint=(1, 1))
        street_img = get_asset_path("icons", "home_hero.jpg")
        welcome_img = get_asset_path("images", "welcome_hero.png")
        initial_src = str(welcome_img if welcome_img.exists() else street_img)
        self._hero_img = Image(
            source=initial_src if (welcome_img.exists() or street_img.exists()) else "",
            fit_mode="cover",
            size_hint=(1, 1),
            pos_hint={"x": 0, "y": 0},
        )
        hero_wrap.add_widget(self._hero_img)
        self._scan_overlay = AnimatedARScanOverlay(
            reticle_center=(0.45, 0.52),
            reticle_size=(0.36, 0.44),
            nodes=((0.42, 0.62), (0.50, 0.40)),
            targets=((0.68, 0.72), (0.68, 0.34)),
            size_hint=(1, 1),
            pos_hint={"x": 0, "y": 0},
        )
        hero_wrap.add_widget(self._scan_overlay)
        showcase.add_widget(hero_wrap)
        root.add_widget(showcase)

        card = MDCard(
            style="filled",
            theme_bg_color="Custom",
            md_bg_color=theme.BG_SURFACE,
            line_color=theme.BORDER_SUBTLE,
            line_width=1.1,
            radius=theme.CARD_RADIUS,
            orientation="vertical",
            padding=dp(18),
            spacing=dp(10),
        )
        icon_row = BoxLayout(size_hint_y=None, height=dp(52))
        icon_row.add_widget(Widget())
        self._icon_widget = MDIcon(
            icon=_SLIDES[0][0],
            theme_icon_color="Custom",
            icon_color=theme.ACCENT_VIOLET_GLOW,
            font_size=dp(48),
            size_hint=(None, None),
            size=(dp(56), dp(56)),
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
            font_style="Title",
            role="large",
            size_hint_y=None,
            height=dp(48),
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
                height_dp=46,
            )
        )

        nav_row = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(54), spacing=dp(12))
        nav_row.add_widget(
            make_button(
                text="Previous",
                icon="chevron-left",
                on_release=lambda *_: self._prev(),
                bg_color=theme.BG_SURFACE,
                text_color=theme.TEXT_PRIMARY,
                height_dp=52,
                size_hint_x=0.42,
            )
        )
        self._next_btn = make_button(
            text="Next",
            icon="chevron-right",
            on_release=lambda *_: self._next(),
            bg_color=theme.ACCENT_VIOLET,
            text_color=(1.0, 1.0, 1.0, 1.0),
            height_dp=52,
            size_hint_x=0.58,
        )
        self._next_btn.radius = [dp(26)]
        self._next_btn.line_color = theme.ACCENT_VIOLET_GLOW
        self._next_btn.line_width = 1.4
        nav_row.add_widget(self._next_btn)
        root.add_widget(nav_row)

        root.add_widget(
            make_button(
                text="Skip Tour",
                on_release=lambda *_: self._finish(),
                bg_color=(0, 0, 0, 0),
                text_color=theme.TEXT_SECONDARY,
                height_dp=40,
            )
        )
        self.add_widget(root)

    def on_enter(self, *_args) -> None:
        if self._backdrop is not None:
            self._backdrop.start()
        if self._scan_overlay is not None:
            self._scan_overlay.start()
        self._render_slide()

    def on_leave(self, *_args) -> None:
        if self._scan_overlay is not None:
            self._scan_overlay.stop()
        super().on_leave(*_args)

    def _render_slide(self) -> None:
        if self._icon_widget is None:
            return
        icon, title, body = _SLIDES[self._slide_idx]
        self._icon_widget.icon = icon
        self._title_lbl.text = title
        self._body_lbl.text = body
        self._step_lbl.text = f"Step {self._slide_idx + 1} of {len(_SLIDES)}"
        if self._hero_img is not None:
            street_img = get_asset_path("icons", "home_hero.jpg")
            welcome_img = get_asset_path("images", "welcome_hero.png")
            target = street_img if (self._slide_idx % 2 == 0 and street_img.exists()) else welcome_img
            if target.exists():
                self._hero_img.source = str(target)
        if self._next_btn is not None:
            lbl = getattr(self._next_btn, "_vm_text_label", None)
            if lbl is not None:
                lbl.text = "Tap to Continue" if self._slide_idx == len(_SLIDES) - 1 else "Next"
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
