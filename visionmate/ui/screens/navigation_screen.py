"""Screen 9: Smart Navigation Assistance Screen with Safety Notice."""

from __future__ import annotations

import threading

from kivy.clock import Clock
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivymd.uix.card import MDCard
from kivymd.uix.label import MDLabel

from visionmate.config.constants import SAFETY_DISCLAIMER
from visionmate.ui import theme
from visionmate.ui.widgets import CameraFeedView, VisionMateBaseScreen, make_button


class NavigationScreen(VisionMateBaseScreen):
    screen_title = "Navigation"
    spoken_intro = (
        "Navigation assistance screen. Reminder: camera guidance does not replace a white cane or guide dog."
    )

    def __init__(self, coordinator, app_ref, **kwargs) -> None:
        super().__init__(coordinator, app_ref, **kwargs)
        self._cam_view: CameraFeedView | None = None
        self._nav_lbl: MDLabel | None = None
        self._gps_lbl: MDLabel | None = None
        self._clock = None

    def build_ui(self) -> None:
        root = BoxLayout(orientation="vertical", padding=dp(14), spacing=dp(10))
        root.add_widget(self.build_header("Smart Navigation", show_cam_switch=True))

        disclaimer_card = MDCard(
            style="filled",
            theme_bg_color="Custom",
            md_bg_color=(0.24, 0.14, 0.05, 1.0),
            radius=theme.CARD_RADIUS,
            padding=dp(12),
            size_hint_y=None,
            height=dp(84),
        )
        disclaimer_card.add_widget(
            MDLabel(
                text=SAFETY_DISCLAIMER,
                theme_text_color="Custom",
                text_color=theme.ACCENT_AMBER,
                font_style="Body",
                role="small",
            )
        )
        root.add_widget(disclaimer_card)

        self._cam_view = CameraFeedView(size_hint_y=0.38)
        root.add_widget(self._cam_view)

        info_card = MDCard(
            style="filled",
            theme_bg_color="Custom",
            md_bg_color=theme.BG_SURFACE,
            radius=theme.CARD_RADIUS,
            padding=dp(14),
            orientation="vertical",
            spacing=dp(8),
            size_hint_y=None,
            height=dp(130),
        )
        self._nav_lbl = MDLabel(
            text="Tap Analyze Path Ahead for doors, stairs, and corridor clearance.",
            theme_text_color="Custom",
            text_color=theme.TEXT_PRIMARY,
            bold=True,
            font_style="Title",
            role="medium",
        )
        self._gps_lbl = MDLabel(
            text="GPS Status: Standby",
            theme_text_color="Custom",
            text_color=theme.ACCENT_CYAN,
            size_hint_y=None,
            height=dp(28),
        )
        info_card.add_widget(self._nav_lbl)
        info_card.add_widget(self._gps_lbl)
        root.add_widget(info_card)

        root.add_widget(
            make_button(
                text="Analyze Path & Landmarks",
                icon="compass",
                on_release=lambda *_: self._analyze_now(),
                bg_color=theme.ACCENT_CYAN,
                text_color=theme.TEXT_DARK,
                height_dp=58,
            )
        )
        root.add_widget(self.build_voice_footer())
        self.add_widget(root)

    def on_enter(self, *_args) -> None:
        super().on_enter(*_args)
        self.coordinator.camera.start_async()
        self._clock = Clock.schedule_interval(self._update_preview, 0.15)

    def set_status_message(self, message: str) -> None:
        if self._nav_lbl:
            self._nav_lbl.text = message

    def on_leave(self, *_args) -> None:
        if self._clock is not None:
            self._clock.cancel()
            self._clock = None
        self.coordinator.cancel_active_operations(pause_camera=True)
        super().on_leave(*_args)

    def _update_preview(self, _dt: float) -> None:
        frame, _ts = self.coordinator.camera.get_latest_frame()
        if frame is not None and self._cam_view:
            self._cam_view.update_frame(frame)

    def _analyze_now(self) -> None:
        threading.Thread(target=self._nav_worker, daemon=True).start()

    def _nav_worker(self) -> None:
        nav = self.coordinator.get_navigation_guidance()
        Clock.schedule_once(lambda _dt: self._apply_nav(nav))

    def _apply_nav(self, nav) -> None:
        if self._nav_lbl:
            self._nav_lbl.text = nav.primary_instruction
        if self._gps_lbl:
            if nav.gps_location:
                self._gps_lbl.text = f"GPS: {nav.gps_location[0]}, {nav.gps_location[1]}"
            else:
                self._gps_lbl.text = "GPS: Offline / Visual mode active"
