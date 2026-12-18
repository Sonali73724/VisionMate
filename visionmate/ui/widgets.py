"""Reusable accessible KivyMD 2.0 widgets for VisionMate."""

from __future__ import annotations

from typing import Callable, Optional

import cv2
import numpy as np
from kivy.graphics import Color, Line, RoundedRectangle
from kivy.graphics.texture import Texture
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.image import Image
from kivymd.uix.button import MDButton, MDButtonIcon, MDButtonText, MDIconButton
from kivymd.uix.card import MDCard
from kivymd.uix.label import MDIcon, MDLabel
from kivymd.uix.screen import MDScreen

from visionmate.core.haptics import HapticPattern
from visionmate.ui import theme
from visionmate.voice import SpeechPriority


def make_button(
    text: str,
    on_release: Callable,
    icon: str = "",
    bg_color: tuple = theme.ACCENT_CYAN,
    text_color: tuple = theme.TEXT_DARK,
    height_dp: float = 54,
    font_size_sp: float = 16,
    size_hint_x: float | None = 1.0,
) -> MDButton:
    """Create a large, high-contrast, WCAG-friendly Material 3 button."""
    compact = (size_hint_x is not None and size_hint_x <= 0.45) or font_size_sp <= 13
    lbl_widget = MDButtonText(
        text=text,
        theme_text_color="Custom",
        text_color=text_color,
        bold=True,
        font_style="Label" if compact else "Title",
        role="large" if compact else ("medium" if font_size_sp >= 16 else "small"),
        pos_hint={"center_x": 0.56 if icon and compact else 0.5, "center_y": 0.5},
    )
    children = []
    icon_widget = None
    if icon:
        icon_widget = MDButtonIcon(
            icon=icon,
            theme_icon_color="Custom",
            icon_color=text_color,
            pos_hint={"center_y": 0.5},
        )
        children.append(icon_widget)
    children.append(lbl_widget)

    btn = MDButton(
        *children,
        style="filled",
        theme_width="Custom",
        theme_bg_color="Custom",
        md_bg_color=bg_color,
        radius=theme.BUTTON_RADIUS,
        size_hint=(size_hint_x, None),
        size_hint_min_x=0,
        height=dp(height_dp),
    )
    btn._vm_text_label = lbl_widget  # type: ignore[attr-defined]
    btn._vm_icon_widget = icon_widget  # type: ignore[attr-defined]
    if icon_widget is not None:
        lbl_widget.bind(pos=lambda *_a: setattr(icon_widget, "x", lbl_widget.x - icon_widget.width - dp(6)))
    btn.bind(on_release=on_release)
    return btn


class AccessibleCard(MDCard):
    """Large high-contrast tappable card with icon, title, subtitle, and haptic feedback."""

    def __init__(
        self,
        title: str,
        subtitle: str,
        icon: str,
        accent_color: tuple = theme.ACCENT_CYAN,
        bg_color: tuple = theme.BG_SURFACE,
        on_activate: Optional[Callable[[], None]] = None,
        **kwargs,
    ) -> None:
        super().__init__(
            style="filled",
            theme_bg_color="Custom",
            md_bg_color=bg_color,
            radius=theme.CARD_RADIUS,
            padding=dp(14),
            spacing=dp(10),
            orientation="vertical",
            ripple_behavior=False,
            size_hint_y=None,
            height=dp(122),
            **kwargs,
        )
        self._on_activate = on_activate
        with self.canvas.after:
            Color(*accent_color[:3], 0.55)
            self._border = Line(rounded_rectangle=(self.x, self.y, self.width, self.height, dp(18)), width=1.2)
        self.bind(pos=self._update_border, size=self._update_border)

        top_row = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(36), spacing=dp(10))
        top_row.add_widget(
            MDIcon(
                icon=icon,
                theme_icon_color="Custom",
                icon_color=accent_color,
                font_size=dp(28),
                size_hint=(None, None),
                size=(dp(34), dp(34)),
            )
        )
        top_row.add_widget(
            MDLabel(
                text=title,
                theme_text_color="Custom",
                text_color=theme.TEXT_PRIMARY,
                bold=True,
                font_style="Title",
                role="medium",
                shorten=True,
            )
        )
        self.add_widget(top_row)
        self.add_widget(
            MDLabel(
                text=subtitle,
                theme_text_color="Custom",
                text_color=theme.TEXT_SECONDARY,
                font_style="Body",
                role="medium",
            )
        )

    def _update_border(self, *_args) -> None:
        self._border.rounded_rectangle = (self.x, self.y, self.width, self.height, dp(18))

    def on_release(self, *args) -> None:
        super().on_release(*args)
        if self._on_activate:
            from kivy.clock import Clock

            cb = self._on_activate
            Clock.schedule_once(lambda _dt: cb(), 0)


class CameraFeedView(Image):
    """Displays OpenCV BGR NumPy frames cleanly inside Kivy without blocking."""

    def __init__(self, **kwargs) -> None:
        super().__init__(fit_mode="contain", color=(1, 1, 1, 0), **kwargs)
        with self.canvas.before:
            Color(*theme.BG_SURFACE_ALT)
            self._bg = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(14)])
        self.bind(pos=self._update_bg, size=self._update_bg)

    def _update_bg(self, *_args) -> None:
        self._bg.pos = self.pos
        self._bg.size = self.size

    def clear_frame(self) -> None:
        self.color = (1, 1, 1, 0)
        self.texture = None
        self.canvas.ask_update()

    def update_frame(self, bgr_frame: np.ndarray) -> None:
        if bgr_frame is None or bgr_frame.size == 0:
            return
        rgb = cv2.cvtColor(bgr_frame, cv2.COLOR_BGR2RGB)
        # Kivy Texture origin is bottom-left (uvpos=(0,0)), so flip vertically for OpenCV top-left buffers
        flipped = np.ascontiguousarray(cv2.flip(rgb, 0))
        h, w = flipped.shape[:2]
        if self.texture is None or self.texture.size != (w, h):
            self.texture = Texture.create(size=(w, h), colorfmt="rgb")
        self.texture.blit_buffer(flipped.tobytes(), colorfmt="rgb", bufferfmt="ubyte")
        self.color = (1, 1, 1, 1)
        self.canvas.ask_update()


class VisionMateBaseScreen(MDScreen):
    """Base screen providing consistent header, back navigation, voice bar, and TTS announcement."""

    screen_title: str = "VisionMate"
    spoken_intro: str = ""

    def __init__(self, coordinator, app_ref, **kwargs) -> None:
        super().__init__(**kwargs)
        self.coordinator = coordinator
        self.app_ref = app_ref
        self.md_bg_color = theme.BG_PRIMARY
        self._built = False

    def on_pre_enter(self, *_args) -> None:
        if not self._built:
            self._built = True
            self.build_ui()

    def on_enter(self, *_args) -> None:
        if self.coordinator.consume_suppress_screen_intro():
            return
        if self.spoken_intro and self.coordinator.settings_mgr.settings.auto_speak_screen:
            self.coordinator.speak(self.spoken_intro, priority=SpeechPriority.NORMAL)

    def build_ui(self) -> None:
        """Subclasses override this to construct widgets after MDApp initialization."""

    def build_header(
        self,
        title: str,
        show_back: bool = True,
        show_mic: bool = True,
        show_cam_switch: bool = False,
    ) -> BoxLayout:
        header = BoxLayout(
            orientation="horizontal",
            size_hint_y=None,
            height=dp(56),
            padding=(dp(6), dp(4)),
            spacing=dp(8),
        )
        if show_back:
            back_btn = MDIconButton(
                icon="arrow-left",
                style="tonal",
                theme_bg_color="Custom",
                md_bg_color=theme.BG_SURFACE_ALT,
                theme_icon_color="Custom",
                icon_color=theme.TEXT_PRIMARY,
                size_hint=(None, None),
                size=(dp(44), dp(44)),
            )
            back_btn.bind(on_release=lambda *_: self.go_to("home"))
            header.add_widget(back_btn)

        header.add_widget(
            MDLabel(
                text=title,
                theme_text_color="Custom",
                text_color=theme.TEXT_PRIMARY,
                bold=True,
                font_style="Title",
                role="medium",
                shorten=True,
                shorten_from="right",
                valign="center",
            )
        )

        if show_cam_switch:
            cam_btn = MDIconButton(
                icon="camera-flip",
                style="tonal",
                theme_bg_color="Custom",
                md_bg_color=theme.BG_SURFACE_ALT,
                theme_icon_color="Custom",
                icon_color=theme.ACCENT_CYAN,
                size_hint=(None, None),
                size=(dp(44), dp(44)),
            )
            cam_btn.bind(on_release=lambda *_: self._toggle_camera_lens())
            header.add_widget(cam_btn)

        if show_mic:
            mic_btn = MDIconButton(
                icon="microphone",
                style="filled",
                theme_bg_color="Custom",
                md_bg_color=theme.ACCENT_AMBER,
                theme_icon_color="Custom",
                icon_color=theme.TEXT_DARK,
                size_hint=(None, None),
                size=(dp(46), dp(46)),
            )
            mic_btn.bind(on_release=lambda *_: self.trigger_quick_voice())
            header.add_widget(mic_btn)
        return header

    def _toggle_camera_lens(self) -> None:
        self.coordinator.haptics.vibrate(HapticPattern.TAP)
        cam_view = getattr(self, "_cam_view", None)
        if cam_view is not None and hasattr(cam_view, "clear_frame"):
            cam_view.clear_frame()
        msg = self.coordinator.switch_camera()
        if hasattr(self, "set_status_message"):
            self.set_status_message(msg)

    def build_voice_footer(self) -> MDCard:
        bar = MDCard(
            style="filled",
            theme_bg_color="Custom",
            md_bg_color=theme.BG_SURFACE_ALT,
            radius=[dp(16)],
            size_hint_y=None,
            height=dp(62),
            padding=(dp(10), dp(6)),
            spacing=dp(8),
            orientation="horizontal",
        )
        speak_btn = make_button(
            text="Speak Command",
            icon="microphone",
            on_release=lambda *_: self.trigger_quick_voice(),
            bg_color=theme.ACCENT_AMBER,
            text_color=theme.TEXT_DARK,
            height_dp=48,
            size_hint_x=0.62,
        )
        repeat_btn = make_button(
            text="Repeat",
            icon="replay",
            on_release=lambda *_: self.coordinator.tts.repeat_last(),
            bg_color=theme.BG_SURFACE,
            text_color=theme.TEXT_PRIMARY,
            height_dp=48,
            size_hint_x=0.38,
        )
        bar.add_widget(speak_btn)
        bar.add_widget(repeat_btn)
        return bar

    def trigger_quick_voice(self) -> None:
        self.coordinator.haptics.vibrate(HapticPattern.TAP)
        self.app_ref.trigger_voice_listening()

    def go_to(self, screen_name: str) -> None:
        self.coordinator.haptics.vibrate(HapticPattern.TAP)
        self.app_ref.navigate_to(screen_name)
