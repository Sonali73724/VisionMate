"""Screen 5: Live Object & Obstacle Detection Camera Screen."""

from __future__ import annotations

import threading

from kivy.clock import Clock
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivymd.uix.card import MDCard
from kivymd.uix.label import MDLabel

from visionmate.ai import ObjectDetector
from visionmate.ui import theme
from visionmate.ui.widgets import CameraFeedView, VisionMateBaseScreen, make_button


class LiveDetectionScreen(VisionMateBaseScreen):
    screen_title = "Live Vision"
    spoken_intro = "Live detection screen. Camera scanning objects and obstacles ahead."

    def __init__(self, coordinator, app_ref, **kwargs) -> None:
        super().__init__(coordinator, app_ref, **kwargs)
        self._cam_view: CameraFeedView | None = None
        self._alert_card: MDCard | None = None
        self._alert_lbl: MDLabel | None = None
        self._objects_lbl: MDLabel | None = None
        self._toggle_btn = None
        self._scanning = False
        self._infer_busy = False
        self._ui_clock = None

    def build_ui(self) -> None:
        root = BoxLayout(orientation="vertical", padding=dp(14), spacing=dp(10))
        root.add_widget(self.build_header("Live Object & Obstacle", show_cam_switch=True))

        self._alert_card = MDCard(
            style="filled",
            theme_bg_color="Custom",
            md_bg_color=theme.BG_SURFACE_ALT,
            radius=theme.CARD_RADIUS,
            padding=dp(12),
            size_hint_y=None,
            height=dp(68),
        )
        self._alert_lbl = MDLabel(
            text="Status: Ready to scan surroundings.",
            theme_text_color="Custom",
            text_color=theme.STATUS_SAFE,
            bold=True,
            font_style="Title",
            role="medium",
        )
        self._alert_card.add_widget(self._alert_lbl)
        root.add_widget(self._alert_card)

        self._cam_view = CameraFeedView(size_hint_y=0.52)
        root.add_widget(self._cam_view)

        self._objects_lbl = MDLabel(
            text="Detected objects will appear here.",
            theme_text_color="Custom",
            text_color=theme.TEXT_SECONDARY,
            size_hint_y=None,
            height=dp(58),
        )
        root.add_widget(self._objects_lbl)

        row1 = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(56), spacing=dp(10))
        self._toggle_btn = make_button(
            text="Pause Scan",
            icon="pause",
            on_release=lambda *_: self._toggle_scan(),
            bg_color=theme.ACCENT_AMBER,
            text_color=theme.TEXT_DARK,
            size_hint_x=0.5,
        )
        row1.add_widget(self._toggle_btn)
        row1.add_widget(
            make_button(
                text="Describe Scene",
                icon="volume-high",
                on_release=lambda *_: self._describe_now(),
                bg_color=theme.ACCENT_CYAN,
                text_color=theme.TEXT_DARK,
                size_hint_x=0.5,
            )
        )
        root.add_widget(row1)
        root.add_widget(self.build_voice_footer())
        self.add_widget(root)

    def on_enter(self, *_args) -> None:
        super().on_enter(*_args)
        self._scanning = True
        self.coordinator.camera.start_async()
        interval = 1.0 / max(2.0, self.coordinator.settings_mgr.settings.detection_fps)
        self._ui_clock = Clock.schedule_interval(self._tick, interval)

    def set_status_message(self, message: str) -> None:
        if self._alert_lbl:
            self._alert_lbl.text = message

    def on_leave(self, *_args) -> None:
        self._scanning = False
        if self._ui_clock is not None:
            self._ui_clock.cancel()
            self._ui_clock = None
        self.coordinator.cancel_active_operations(pause_camera=True)
        super().on_leave(*_args)

    def _toggle_scan(self) -> None:
        self._scanning = not self._scanning
        if self._scanning:
            self.coordinator.camera.resume()
            self.coordinator.speak("Live scanning resumed.")
        else:
            self.coordinator.camera.pause()
            self.coordinator.speak("Live scanning paused.")

    def _describe_now(self) -> None:
        threading.Thread(target=self.coordinator.describe_surroundings, daemon=True).start()

    def _tick(self, _dt: float) -> None:
        if not self._scanning or self._infer_busy:
            return
        frame, _ts = self.coordinator.camera.get_latest_frame()
        if frame is None:
            if self._alert_lbl and self.coordinator.camera.error_message:
                self._alert_lbl.text = self.coordinator.camera.error_message
            return

        self._infer_busy = True
        threading.Thread(target=self._process_frame_worker, args=(frame,), daemon=True).start()

    def _process_frame_worker(self, frame) -> None:
        try:
            if not self._scanning:
                return
            detections, alert = self.coordinator.run_live_frame_analysis(frame, announce_changes=True)
            if not self._scanning:
                return
            annotated = ObjectDetector.draw_detections(frame, detections)
            Clock.schedule_once(lambda _dt: self._update_ui(annotated, detections, alert) if self._scanning else None)
        finally:
            self._infer_busy = False

    def _update_ui(self, annotated_frame, detections, alert) -> None:
        if self._cam_view:
            self._cam_view.update_frame(annotated_frame)
        if self._alert_lbl:
            self._alert_lbl.text = alert.spoken_message
            color_map = {
                "safe": theme.STATUS_SAFE,
                "caution": theme.STATUS_CAUTION,
                "danger": theme.STATUS_DANGER,
            }
            self._alert_lbl.text_color = color_map.get(alert.risk_level, theme.TEXT_PRIMARY)
        if self._objects_lbl:
            if detections:
                summary = ", ".join(f"{d.label} ({d.direction}, {d.distance_m:.1f}m)" for d in detections[:4])
                self._objects_lbl.text = f"Detected: {summary}"
            else:
                self._objects_lbl.text = f"Detector backend: {self.coordinator.object_detector.active_backend} — Scanning..."
