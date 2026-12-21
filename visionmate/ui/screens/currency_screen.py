"""Dedicated Currency Scan Screen with live camera preview and confidence-aware scanning."""

from __future__ import annotations

import threading

from kivy.clock import Clock
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivymd.uix.card import MDCard
from kivymd.uix.label import MDLabel

from visionmate.config.constants import SUPPORTED_CURRENCIES
from visionmate.core.haptics import HapticPattern
from visionmate.ui import theme
from visionmate.ui.widgets import CameraFeedView, VisionMateBaseScreen, make_button


class CurrencyScanScreen(VisionMateBaseScreen):
    screen_title = "Currency Scan"
    spoken_intro = "Currency scan screen. Hold the note flat in good lighting and tap Scan Note."

    def __init__(self, coordinator, app_ref, **kwargs) -> None:
        super().__init__(coordinator, app_ref, **kwargs)
        self._cam_view: CameraFeedView | None = None
        self._result_lbl: MDLabel | None = None
        self._currency_lbl: MDLabel | None = None
        self._preview_clock = None
        self._auto_scan_event = None
        self._busy = False

    def build_ui(self) -> None:
        s = self.coordinator.settings_mgr.settings
        root = BoxLayout(orientation="vertical", padding=dp(14), spacing=dp(10))
        root.add_widget(self.build_header("Currency Recognition", show_cam_switch=True))

        self._currency_lbl = MDLabel(
            text=f"Active Currency: {s.preferred_currency}",
            theme_text_color="Custom",
            text_color=theme.ACCENT_CYAN,
            bold=True,
            size_hint_y=None,
            height=dp(28),
        )
        root.add_widget(self._currency_lbl)

        cur_row = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(46), spacing=dp(8))
        for code in SUPPORTED_CURRENCIES:
            cur_row.add_widget(
                make_button(
                    text=code,
                    on_release=lambda _b, c=code: self._set_currency(c),
                    bg_color=theme.BG_SURFACE_ALT,
                    text_color=theme.TEXT_PRIMARY,
                    height_dp=44,
                    size_hint_x=0.25,
                )
            )
        root.add_widget(cur_row)

        self._cam_view = CameraFeedView(size_hint_y=0.45)
        root.add_widget(self._cam_view)

        card = MDCard(
            style="filled",
            theme_bg_color="Custom",
            md_bg_color=theme.BG_SURFACE,
            radius=theme.CARD_RADIUS,
            padding=dp(14),
            size_hint_y=None,
            height=dp(96),
        )
        self._result_lbl = MDLabel(
            text="Camera opening... Hold currency note steady.",
            theme_text_color="Custom",
            text_color=theme.ACCENT_AMBER,
            bold=True,
            font_style="Title",
            role="medium",
        )
        card.add_widget(self._result_lbl)
        root.add_widget(card)

        root.add_widget(
            make_button(
                text="Scan Currency Note",
                icon="cash",
                on_release=lambda *_: self._scan_now(),
                bg_color=theme.ACCENT_AMBER,
                text_color=theme.TEXT_DARK,
                height_dp=56,
            )
        )
        root.add_widget(self.build_voice_footer())
        self.add_widget(root)

    def on_enter(self, *_args) -> None:
        was_voice_triggered = self.coordinator._suppress_next_screen_intro
        super().on_enter(*_args)
        s = self.coordinator.settings_mgr.settings
        if self._currency_lbl:
            self._currency_lbl.text = f"Active Currency: {s.preferred_currency}"
        self.coordinator.camera.start_async()
        self._preview_clock = Clock.schedule_interval(self._update_preview, 0.12)
        if not was_voice_triggered:
            self.set_status_message("Opening camera... Hold note flat in good light.")
            self._auto_scan_event = Clock.schedule_once(lambda _dt: self._scan_now(), 1.8)

    def on_leave(self, *_args) -> None:
        if self._auto_scan_event is not None:
            self._auto_scan_event.cancel()
            self._auto_scan_event = None
        if self._preview_clock is not None:
            self._preview_clock.cancel()
            self._preview_clock = None
        self.coordinator.cancel_active_operations(pause_camera=True)
        super().on_leave(*_args)

    def set_status_message(self, message: str) -> None:
        if self._result_lbl:
            self._result_lbl.text = message

    def _set_currency(self, code: str) -> None:
        self.coordinator.haptics.vibrate(HapticPattern.TAP)
        self.coordinator.settings_mgr.update(preferred_currency=code)
        if self._currency_lbl:
            self._currency_lbl.text = f"Active Currency: {code}"
        self.coordinator.speak(f"Preferred currency set to {code}.")

    def _update_preview(self, _dt: float) -> None:
        frame, _ts = self.coordinator.camera.get_latest_frame()
        if frame is not None and self._cam_view:
            self._cam_view.update_frame(frame)
        elif self._result_lbl and self.coordinator.camera.error_message:
            self._result_lbl.text = self.coordinator.camera.error_message

    def _scan_now(self) -> None:
        if self._busy:
            return
        self._busy = True
        self.set_status_message("Scanning currency note...")
        threading.Thread(target=self._scan_worker, daemon=True).start()

    def _scan_worker(self) -> None:
        try:
            res = self.coordinator.recognize_currency_from_frame()
            Clock.schedule_once(lambda _dt: self._apply_result(res))
        finally:
            self._busy = False

    def _apply_result(self, res) -> None:
        if self._result_lbl:
            self._result_lbl.text = res.spoken_message
            self._result_lbl.text_color = theme.STATUS_SAFE if res.is_confident else theme.ACCENT_AMBER
