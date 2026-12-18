"""Screen 6: OCR Text Reading Screen with Play, Pause, Resume, and Repeat."""

from __future__ import annotations

import threading

from kivy.clock import Clock
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.scrollview import ScrollView
from kivymd.uix.card import MDCard
from kivymd.uix.label import MDLabel

from visionmate.ui import theme
from visionmate.ui.widgets import CameraFeedView, VisionMateBaseScreen, make_button


class OCRReadingScreen(VisionMateBaseScreen):
    screen_title = "Read Text (OCR)"
    spoken_intro = "Text reading screen. Point the camera at a document or label and tap Scan and Read."

    def __init__(self, coordinator, app_ref, **kwargs) -> None:
        super().__init__(coordinator, app_ref, **kwargs)
        self._cam_view: CameraFeedView | None = None
        self._text_lbl: MDLabel | None = None
        self._meta_lbl: MDLabel | None = None
        self._preview_clock = None

    def build_ui(self) -> None:
        root = BoxLayout(orientation="vertical", padding=dp(14), spacing=dp(10))
        root.add_widget(self.build_header("Document & Label Reader", show_cam_switch=True))

        self._cam_view = CameraFeedView(size_hint_y=0.34)
        root.add_widget(self._cam_view)

        root.add_widget(
            make_button(
                text="Scan & Read Text",
                icon="camera-enhance",
                on_release=lambda *_: self._capture_and_read(),
                bg_color=theme.ACCENT_AMBER,
                text_color=theme.TEXT_DARK,
                height_dp=58,
            )
        )

        text_card = MDCard(
            style="filled",
            theme_bg_color="Custom",
            md_bg_color=theme.BG_SURFACE,
            radius=theme.CARD_RADIUS,
            padding=dp(14),
            orientation="vertical",
            size_hint_y=0.40,
        )
        self._meta_lbl = MDLabel(
            text="Ready to read printed or digital text.",
            theme_text_color="Custom",
            text_color=theme.ACCENT_CYAN,
            size_hint_y=None,
            height=dp(28),
        )
        text_card.add_widget(self._meta_lbl)

        scroll = ScrollView()
        self._text_lbl = MDLabel(
            text="Scanned text will appear here in large accessible type.",
            theme_text_color="Custom",
            text_color=theme.TEXT_PRIMARY,
            font_style="Body",
            role="large",
            size_hint_y=None,
        )
        self._text_lbl.bind(texture_size=lambda inst, val: setattr(inst, "height", max(dp(80), val[1])))
        scroll.add_widget(self._text_lbl)
        text_card.add_widget(scroll)
        root.add_widget(text_card)

        controls = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(52), spacing=dp(6))
        controls.add_widget(
            make_button(
                text="Pause",
                icon="pause",
                on_release=lambda *_: self.coordinator.tts.pause(),
                bg_color=theme.BG_SURFACE_ALT,
                text_color=theme.TEXT_PRIMARY,
                height_dp=48,
                font_size_sp=12,
                size_hint_x=0.33,
            )
        )
        controls.add_widget(
            make_button(
                text="Resume",
                icon="play",
                on_release=lambda *_: self.coordinator.tts.resume(),
                bg_color=theme.ACCENT_CYAN,
                text_color=theme.TEXT_DARK,
                height_dp=48,
                font_size_sp=12,
                size_hint_x=0.33,
            )
        )
        controls.add_widget(
            make_button(
                text="Repeat",
                icon="replay",
                on_release=lambda *_: self.coordinator.tts.repeat_last(),
                bg_color=theme.STATUS_SAFE,
                text_color=theme.TEXT_DARK,
                height_dp=48,
                font_size_sp=12,
                size_hint_x=0.34,
            )
        )
        root.add_widget(controls)
        self.add_widget(root)

    def on_enter(self, *_args) -> None:
        super().on_enter(*_args)
        self.coordinator.camera.start_async()
        self.coordinator.ocr_engine.preload_async()
        self._preview_clock = Clock.schedule_interval(self._update_preview, 0.12)

    def set_status_message(self, message: str) -> None:
        if self._meta_lbl:
            self._meta_lbl.text = message

    def on_leave(self, *_args) -> None:
        if self._preview_clock is not None:
            self._preview_clock.cancel()
            self._preview_clock = None
        self.coordinator.camera.pause()

    def _update_preview(self, _dt: float) -> None:
        frame, _ts = self.coordinator.camera.get_latest_frame()
        if frame is not None and self._cam_view:
            self._cam_view.update_frame(frame)

    def _capture_and_read(self) -> None:
        if self._meta_lbl:
            self._meta_lbl.text = "Scanning text..."
        threading.Thread(target=self._ocr_worker, daemon=True).start()

    def _ocr_worker(self) -> None:
        res = self.coordinator.read_text_from_frame()
        Clock.schedule_once(lambda _dt: self._display_ocr_result(res))

    def _display_ocr_result(self, res) -> None:
        if self._meta_lbl:
            conf_pct = int(res.confidence * 100)
            self._meta_lbl.text = f"Engine: {res.engine_used} • Confidence: {conf_pct}%"
        if self._text_lbl:
            if res.text:
                self._text_lbl.text = res.text
            elif res.warnings:
                self._text_lbl.text = "No text detected. " + " ".join(res.warnings)
            else:
                self._text_lbl.text = "No clear text found. Hold steady and try again."
