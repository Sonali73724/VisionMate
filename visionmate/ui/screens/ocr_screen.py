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
        self._text_scroll: ScrollView | None = None
        self._preview_clock = None

    def build_ui(self) -> None:
        root = BoxLayout(orientation="vertical", padding=dp(14), spacing=dp(10))
        root.add_widget(self.build_header("Document & Label Reader", show_cam_switch=True))

        self._cam_view = CameraFeedView(size_hint_y=0.32)
        root.add_widget(self._cam_view)

        scan_btn = make_button(
            text="Scan & Read Text",
            icon="camera-enhance",
            on_release=lambda *_: self._capture_and_read(),
            bg_color=theme.ACCENT_AMBER,
            text_color=theme.TEXT_DARK,
            height_dp=54,
        )
        scan_btn.radius = [dp(16)]
        root.add_widget(scan_btn)

        text_card = MDCard(
            style="filled",
            theme_bg_color="Custom",
            md_bg_color=theme.BG_SURFACE,
            line_color=theme.BORDER_SUBTLE,
            line_width=1.1,
            radius=theme.CARD_RADIUS,
            padding=dp(12),
            spacing=dp(6),
            orientation="vertical",
            size_hint_y=0.42,
        )
        self._meta_lbl = MDLabel(
            text="Ready to read printed or digital text.",
            theme_text_color="Custom",
            text_color=theme.ACCENT_CYAN,
            bold=True,
            font_style="Label",
            role="large",
            halign="left",
            valign="top",
            size_hint=(1, None),
            height=dp(24),
        )
        self._meta_lbl.bind(
            width=lambda inst, w: setattr(inst, "text_size", (max(dp(100), w), None)),
            texture_size=lambda inst, val: setattr(inst, "height", max(dp(24), val[1] + dp(4))),
        )
        text_card.add_widget(self._meta_lbl)

        scroll = ScrollView(do_scroll_x=False, bar_width=dp(4))
        self._text_scroll = scroll
        self._text_lbl = MDLabel(
            text="Scanned text will appear here in large accessible type.",
            theme_text_color="Custom",
            text_color=theme.TEXT_PRIMARY,
            font_style="Body",
            role="large",
            halign="left",
            valign="top",
            size_hint=(1, None),
            height=dp(80),
        )
        scroll.bind(
            width=lambda _inst, w: setattr(self._text_lbl, "text_size", (max(dp(120), w - dp(8)), None))
        )
        self._text_lbl.bind(
            texture_size=lambda inst, val: setattr(inst, "height", max(dp(80), val[1] + dp(14)))
        )
        scroll.add_widget(self._text_lbl)
        text_card.add_widget(scroll)
        root.add_widget(text_card)

        controls = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(50), spacing=dp(6))
        for btn_txt, btn_ico, cb, bg, fg in (
            ("Pause", "pause", lambda *_: self.coordinator.tts.pause(), theme.BG_SURFACE_ALT, theme.TEXT_PRIMARY),
            ("Resume", "play", lambda *_: self.coordinator.tts.resume(), theme.ACCENT_CYAN, theme.TEXT_DARK),
            ("Repeat", "replay", lambda *_: self.coordinator.tts.repeat_last(), theme.STATUS_SAFE, theme.TEXT_DARK),
        ):
            b = make_button(
                text=btn_txt,
                icon=btn_ico,
                on_release=cb,
                bg_color=bg,
                text_color=fg,
                height_dp=46,
                font_size_sp=11,
                size_hint_x=1.0 / 3.0,
            )
            b.radius = [dp(14)]
            controls.add_widget(b)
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
        self.coordinator.cancel_active_operations(pause_camera=True)
        super().on_leave(*_args)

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
            if self._text_scroll is not None:
                self._text_lbl.text_size = (max(dp(120), self._text_scroll.width - dp(8)), None)
                self._text_scroll.scroll_y = 1.0
