"""Reusable accessible KivyMD 2.0 widgets for VisionMate."""

from __future__ import annotations

import math
from typing import Callable, Optional

import cv2
import numpy as np
from kivy.clock import Clock
from kivy.core.image import Image as CoreImage
from kivy.graphics import Color, Ellipse, Line, RoundedRectangle
from kivy.graphics.texture import Texture
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.image import Image
from kivy.uix.widget import Widget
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
    """Large high-contrast tappable violet-glass card with glowing icon badge and haptic feedback."""

    def __init__(
        self,
        title: str,
        subtitle: str,
        icon: str,
        accent_color: tuple = theme.ACCENT_CYAN,
        bg_color: tuple = (0.085, 0.065, 0.20, 0.93),
        on_activate: Optional[Callable[[], None]] = None,
        **kwargs,
    ) -> None:
        super().__init__(
            style="filled",
            theme_bg_color="Custom",
            md_bg_color=bg_color,
            radius=theme.CARD_RADIUS,
            padding=dp(10),
            spacing=dp(6),
            orientation="vertical",
            ripple_behavior=False,
            size_hint_y=None,
            height=dp(120),
            **kwargs,
        )
        self._on_activate = on_activate
        with self.canvas.after:
            Color(*accent_color[:3], 0.45)
            self._border = Line(rounded_rectangle=(self.x, self.y, self.width, self.height, dp(18)), width=1.15)
        self.bind(pos=self._update_border, size=self._update_border)

        top_row = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(46), spacing=dp(8))
        icon_badge = MDCard(
            style="filled",
            theme_bg_color="Custom",
            md_bg_color=(accent_color[0], accent_color[1], accent_color[2], 0.16),
            line_color=(accent_color[0], accent_color[1], accent_color[2], 0.55),
            line_width=1.0,
            radius=[dp(10)],
            size_hint=(None, None),
            size=(dp(34), dp(34)),
            pos_hint={"center_y": 0.5},
        )
        badge_wrap = FloatLayout(size_hint=(1, 1))
        badge_wrap.add_widget(
            MDIcon(
                icon=icon,
                theme_icon_color="Custom",
                icon_color=accent_color,
                font_size=dp(20),
                pos_hint={"center_x": 0.5, "center_y": 0.5},
            )
        )
        icon_badge.add_widget(badge_wrap)
        top_row.add_widget(icon_badge)
        title_lbl = MDLabel(
            text=title,
            theme_text_color="Custom",
            text_color=theme.TEXT_PRIMARY,
            bold=True,
            font_style="Title",
            role="small",
            shorten=False,
            halign="left",
            valign="center",
            pos_hint={"center_y": 0.5},
        )
        title_lbl.bind(width=lambda inst, w: setattr(inst, "text_size", (max(dp(40), w), None)))
        top_row.add_widget(title_lbl)
        self.add_widget(top_row)
        sub_lbl = MDLabel(
            text=subtitle,
            theme_text_color="Custom",
            text_color=theme.TEXT_SECONDARY,
            font_style="Body",
            role="small",
            halign="left",
            valign="top",
        )
        sub_lbl.bind(width=lambda inst, w: setattr(inst, "text_size", (max(dp(40), w), None)))
        self.add_widget(sub_lbl)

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


class AnimatedVioletBackdrop(Widget):
    """Lightweight GL-safe animated aurora orbs and violet particle backdrop (zero FBOs)."""

    def __init__(self, show_dots: bool = True, **kwargs) -> None:
        super().__init__(**kwargs)
        self.show_dots = show_dots
        self._phase = 0.0
        self._event = None
        self.bind(pos=self._redraw, size=self._redraw)

    def start(self) -> None:
        if self._event is None:
            self._event = Clock.schedule_interval(self._tick, 1.0 / 20.0)
        self._redraw()

    def stop(self) -> None:
        if self._event is not None:
            self._event.cancel()
            self._event = None

    def _tick(self, dt: float) -> None:
        parent = self.parent
        if self.get_root_window() is None:
            self.stop()
            return
        if parent is not None and hasattr(parent, "manager") and parent.manager is not None:
            if parent.manager.current != getattr(parent, "name", None):
                self.stop()
                return
        self._phase = (self._phase + dt * 1.15) % (math.tau * 8.0)
        self._redraw()

    def _redraw(self, *_args) -> None:
        self.canvas.clear()
        w, h = self.width, self.height
        if w <= 2 or h <= 2:
            return
        x0, y0 = self.x, self.y
        t = self._phase

        with self.canvas:
            # Deep violet-midnight base
            Color(*theme.BG_PRIMARY)
            RoundedRectangle(pos=(x0, y0), size=(w, h), radius=[0])

            # Soft drifting neon purple & indigo-cyan aurora blobs (layered alpha ellipses)
            orb1_cx = x0 + w * (0.20 + 0.08 * math.sin(t * 0.55))
            orb1_cy = y0 + h * (0.78 + 0.05 * math.cos(t * 0.45))
            r1 = min(w, h) * 0.52
            for scale, alpha in ((1.0, 0.06), (0.68, 0.08), (0.38, 0.09)):
                d = r1 * scale
                Color(0.48, 0.22, 0.96, alpha)
                Ellipse(pos=(orb1_cx - d * 0.5, orb1_cy - d * 0.5), size=(d, d))

            orb2_cx = x0 + w * (0.84 + 0.07 * math.cos(t * 0.42))
            orb2_cy = y0 + h * (0.34 + 0.06 * math.sin(t * 0.62))
            r2 = min(w, h) * 0.48
            for scale, alpha in ((1.0, 0.055), (0.64, 0.075), (0.34, 0.08)):
                d = r2 * scale
                Color(0.66, 0.35, 0.98, alpha)
                Ellipse(pos=(orb2_cx - d * 0.5, orb2_cy - d * 0.5), size=(d, d))

            orb3_cx = x0 + w * (0.30 + 0.09 * math.cos(t * 0.35 + 1.2))
            orb3_cy = y0 + h * (0.14 + 0.04 * math.sin(t * 0.5 + 0.8))
            r3 = min(w, h) * 0.36
            Color(0.18, 0.58, 0.92, 0.06)
            Ellipse(pos=(orb3_cx - r3 * 0.5, orb3_cy - r3 * 0.5), size=(r3, r3))

            # Subtle drifting particle / constellation dots
            if self.show_dots:
                for i in range(18):
                    fx = ((i * 0.173 + 0.07 * math.sin(t * 0.3 + i)) % 0.94) + 0.03
                    fy = ((i * 0.291 + 0.05 * math.cos(t * 0.38 + i * 1.4)) % 0.94) + 0.03
                    alpha = 0.12 + 0.18 * (0.5 + 0.5 * math.sin(t * 1.4 + i * 0.9))
                    sz = dp(2.4 + (i % 3) * 0.9)
                    Color(0.68, 0.46, 1.0, alpha)
                    Ellipse(pos=(x0 + w * fx, y0 + h * fy), size=(sz, sz))


class AnimatedNeonWaveOverlay(Widget):
    """Smooth glowing violet S-wave separator with a drifting luminous spark."""

    def __init__(self, wave_y_ratio: float = 0.48, **kwargs) -> None:
        super().__init__(**kwargs)
        self.wave_y_ratio = wave_y_ratio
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
        self._phase = (self._phase + dt * 1.5) % (math.tau * 4.0)
        self._redraw()

    def _redraw(self, *_args) -> None:
        self.canvas.clear()
        w, h = self.width, self.height
        if w <= 2 or h <= 2:
            return
        x0, y0 = self.x, self.y
        base_y = y0 + h * self.wave_y_ratio
        amp = max(dp(8), min(dp(18), h * 0.18))
        steps = 32
        pts: list[float] = []
        for i in range(steps + 1):
            frac = i / steps
            px = x0 + w * frac
            py = base_y + amp * math.sin(frac * math.pi * 2.0 - 0.5 + 0.35 * math.sin(self._phase * 0.5))
            pts.extend([px, py])

        with self.canvas:
            # Outer soft purple bloom
            Color(0.55, 0.24, 0.98, 0.24)
            Line(points=pts, width=dp(6.5))
            Color(0.68, 0.38, 1.0, 0.45)
            Line(points=pts, width=dp(3.0))
            Color(0.90, 0.78, 1.0, 0.92)
            Line(points=pts, width=dp(1.2))

            # Traveling luminous pulse dot along the wave
            spark_u = (self._phase / (math.tau * 2.0)) % 1.0
            sx = x0 + w * spark_u
            sy = base_y + amp * math.sin(spark_u * math.pi * 2.0 - 0.5 + 0.35 * math.sin(self._phase * 0.5))
            Color(0.84, 0.65, 1.0, 0.32)
            Ellipse(pos=(sx - dp(11), sy - dp(11)), size=(dp(22), dp(22)))
            Color(1.0, 1.0, 1.0, 0.95)
            Ellipse(pos=(sx - dp(3.5), sy - dp(3.5)), size=(dp(7), dp(7)))


class AnimatedARScanOverlay(FloatLayout):
    """Animated corner reticle, sweeping scan laser, and AR connector graphics."""

    def __init__(
        self,
        reticle_center: tuple[float, float] = (0.48, 0.56),
        reticle_size: tuple[float, float] = (0.30, 0.22),
        nodes: tuple[tuple[float, float], ...] = ((0.44, 0.65), (0.55, 0.54), (0.50, 0.44)),
        targets: tuple[tuple[float, float], ...] = ((0.66, 0.68), (0.68, 0.55), (0.66, 0.42)),
        **kwargs,
    ) -> None:
        super().__init__(**kwargs)
        self.reticle_center = reticle_center
        self.reticle_size = reticle_size
        self.nodes = nodes
        self.targets = targets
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
        self._phase = (self._phase + dt * 2.0) % (math.tau * 8.0)
        self._redraw()

    def _redraw(self, *_args) -> None:
        self.canvas.before.clear()
        w, h = self.width, self.height
        if w <= 4 or h <= 4:
            return
        x0, y0 = self.x, self.y
        pulse = 1.0 + 0.05 * math.sin(self._phase * 1.4)
        rx = x0 + w * self.reticle_center[0]
        ry = y0 + h * self.reticle_center[1]
        rw = w * self.reticle_size[0] * pulse
        rh = h * self.reticle_size[1] * pulse
        lx, rx2 = rx - rw * 0.5, rx + rw * 0.5
        by, ty = ry - rh * 0.5, ry + rh * 0.5
        corner = min(rw, rh) * 0.24

        with self.canvas.before:
            # Corner brackets
            for width_px, rgba in ((dp(4.0), (0.68, 0.36, 1.0, 0.28)), (dp(1.8), (0.98, 0.98, 1.0, 0.92))):
                Color(*rgba)
                Line(points=[lx, ty - corner, lx, ty, lx + corner, ty], width=width_px)
                Line(points=[rx2 - corner, ty, rx2, ty, rx2, ty - corner], width=width_px)
                Line(points=[lx, by + corner, lx, by, lx + corner, by], width=width_px)
                Line(points=[rx2 - corner, by, rx2, by, rx2, by + corner], width=width_px)

            # Vertical sweeping scan beam inside the reticle
            sweep = 0.5 + 0.5 * math.sin(self._phase * 1.1)
            beam_y = by + rh * sweep
            Color(0.56, 0.35, 1.0, 0.25)
            Line(points=[lx + dp(4), beam_y, rx2 - dp(4), beam_y], width=dp(4.2))
            Color(0.32, 0.85, 1.0, 0.80)
            Line(points=[lx + dp(4), beam_y, rx2 - dp(4), beam_y], width=dp(1.4))

            # Glowing node dots & leader lines to AR callouts
            for idx, (nx_f, ny_f) in enumerate(self.nodes):
                if idx >= len(self.targets):
                    break
                tx_f, ty_f = self.targets[idx]
                nx, ny = x0 + w * nx_f, y0 + h * ny_f
                tx, ty_pt = x0 + w * tx_f, y0 + h * ty_f
                Color(0.70, 0.42, 1.0, 0.55)
                Line(points=[nx, ny, tx, ty_pt], width=dp(1.1))
                halo_r = dp(8 + 2.5 * math.sin(self._phase * 1.8 + idx * 1.1))
                Color(0.68, 0.38, 1.0, 0.32)
                Ellipse(pos=(nx - halo_r, ny - halo_r), size=(halo_r * 2, halo_r * 2))
                Color(0.96, 0.94, 1.0, 0.95)
                Ellipse(pos=(nx - dp(3.2), ny - dp(3.2)), size=(dp(6.4), dp(6.4)))


class CircularAvatar(Widget):
    """Anti-aliased circular profile avatar rendered with zero FBO overhead."""

    def __init__(self, image_path: str = "", size_dp: float = 68, **kwargs) -> None:
        super().__init__(size_hint=(None, None), size=(dp(size_dp), dp(size_dp)), **kwargs)
        self._texture = None
        self.set_image(image_path, redraw=False)
        self.bind(pos=self._redraw, size=self._redraw)

    def set_image(self, image_path: str, redraw: bool = True) -> None:
        self._texture = None
        if image_path:
            try:
                self._texture = CoreImage(image_path, nocache=True).texture
            except Exception:
                self._texture = None
            if self._texture is None:
                try:
                    from PIL import Image as PILImage

                    with PILImage.open(image_path) as im:
                        rgb = im.convert("RGB").transpose(PILImage.Transpose.FLIP_TOP_BOTTOM)
                        tex = Texture.create(size=rgb.size, colorfmt="rgb")
                        tex.blit_buffer(rgb.tobytes(), colorfmt="rgb", bufferfmt="ubyte")
                        self._texture = tex
                except Exception:
                    self._texture = None
        if redraw:
            self._redraw()

    def _redraw(self, *_args) -> None:
        self.canvas.clear()
        w, h = self.width, self.height
        if w <= 2 or h <= 2:
            return
        d = min(w, h)
        px = self.x + (w - d) * 0.5
        py = self.y + (h - d) * 0.5
        with self.canvas:
            Color(0.68, 0.36, 1.0, 0.45)
            Ellipse(pos=(px - dp(3), py - dp(3)), size=(d + dp(6), d + dp(6)))
            if self._texture is not None:
                Color(1, 1, 1, 1)
                Ellipse(texture=self._texture, pos=(px, py), size=(d, d))
            else:
                Color(0.14, 0.10, 0.28, 1.0)
                Ellipse(pos=(px, py), size=(d, d))
            Color(0.75, 0.48, 1.0, 0.95)
            Line(circle=(px + d * 0.5, py + d * 0.5, d * 0.5), width=dp(1.6))


class VisionMateBaseScreen(MDScreen):
    """Base screen providing consistent header, animated backdrop, voice bar, and TTS announcement."""

    screen_title: str = "VisionMate"
    spoken_intro: str = ""
    enable_animated_backdrop: bool = True

    def __init__(self, coordinator, app_ref, **kwargs) -> None:
        super().__init__(**kwargs)
        self.coordinator = coordinator
        self.app_ref = app_ref
        self.md_bg_color = theme.BG_PRIMARY
        self._built = False
        self._backdrop: AnimatedVioletBackdrop | None = None

    def on_pre_enter(self, *_args) -> None:
        if not self._built:
            self._built = True
            self.build_ui()
            if self.enable_animated_backdrop and self._backdrop is None:
                self._backdrop = AnimatedVioletBackdrop(size_hint=(1, 1))
                self.add_widget(self._backdrop, index=len(self.children))

    def on_enter(self, *_args) -> None:
        if self._backdrop is not None:
            self._backdrop.start()
        if self.coordinator.consume_suppress_screen_intro():
            return
        if self.spoken_intro and self.coordinator.settings_mgr.settings.auto_speak_screen:
            self.coordinator.speak(self.spoken_intro, priority=SpeechPriority.NORMAL, interrupt=True)

    def on_leave(self, *_args) -> None:
        if self._backdrop is not None:
            self._backdrop.stop()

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
            md_bg_color=(0.08, 0.06, 0.19, 0.96),
            line_color=(0.36, 0.24, 0.66, 0.85),
            line_width=1.0,
            radius=[dp(18)],
            size_hint_y=None,
            height=dp(58),
            padding=(dp(8), dp(6)),
            spacing=dp(8),
            orientation="horizontal",
        )
        speak_btn = make_button(
            text="Speak Command",
            icon="microphone",
            on_release=lambda *_: self.trigger_quick_voice(),
            bg_color=theme.ACCENT_AMBER,
            text_color=theme.TEXT_DARK,
            height_dp=44,
            size_hint_x=0.62,
        )
        speak_btn.radius = [dp(14)]
        repeat_btn = make_button(
            text="Repeat",
            icon="replay",
            on_release=lambda *_: self.coordinator.tts.repeat_last(),
            bg_color=(0.14, 0.10, 0.30, 1.0),
            text_color=theme.TEXT_PRIMARY,
            height_dp=44,
            size_hint_x=0.38,
        )
        repeat_btn.radius = [dp(14)]
        repeat_btn.line_color = (0.44, 0.28, 0.82, 0.85)
        repeat_btn.line_width = 1.0
        bar.add_widget(speak_btn)
        bar.add_widget(repeat_btn)
        return bar

    def trigger_quick_voice(self) -> None:
        self.coordinator.haptics.vibrate(HapticPattern.TAP)
        self.app_ref.trigger_voice_listening()

    def go_to(self, screen_name: str) -> None:
        self.coordinator.haptics.vibrate(HapticPattern.TAP)
        pause_cam = screen_name in ("home", "login", "settings", "emergency", "voice_assistant", "onboarding")
        self.coordinator.cancel_active_operations(pause_camera=pause_cam)
        self.app_ref.navigate_to(screen_name)
