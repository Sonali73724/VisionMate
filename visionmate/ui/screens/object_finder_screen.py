"""Screen 8: Object Finder Screen with Directional Voice Guidance."""

from __future__ import annotations

import threading

from kivy.clock import Clock
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivymd.uix.card import MDCard
from kivymd.uix.label import MDLabel
from kivymd.uix.textfield import MDTextField, MDTextFieldHintText

from visionmate.ui import theme
from visionmate.ui.widgets import CameraFeedView, VisionMateBaseScreen, make_button


class ObjectFinderScreen(VisionMateBaseScreen):
    screen_title = "Object Finder"
    spoken_intro = "Object finder screen. Enter or pick an object to search for."

    def __init__(self, coordinator, app_ref, **kwargs) -> None:
        super().__init__(coordinator, app_ref, **kwargs)
        self._cam_view: CameraFeedView | None = None
        self._target_input: MDTextField | None = None
        self._guidance_lbl: MDLabel | None = None
        self._scanning = False
        self._busy = False
        self._clock = None
        self._last_spoken_scan_at = 0.0

    def build_ui(self) -> None:
        root = BoxLayout(orientation="vertical", padding=dp(14), spacing=dp(10))
        root.add_widget(self.build_header("Find Specific Object", show_cam_switch=True))

        input_row = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(56), spacing=dp(8))
        self._target_input = MDTextField(
            MDTextFieldHintText(text="Object (e.g., water bottle, chair)"),
            mode="outlined",
            size_hint_x=0.68,
        )
        input_row.add_widget(self._target_input)
        input_row.add_widget(
            make_button(
                text="Search",
                icon="magnify",
                on_release=lambda *_: self._start_target_search(),
                bg_color=theme.ACCENT_AMBER,
                text_color=theme.TEXT_DARK,
                height_dp=50,
                size_hint_x=0.32,
            )
        )
        root.add_widget(input_row)

        chips = GridLayout(cols=3, spacing=dp(8), size_hint_y=None, height=dp(52))
        for item in ("Water Bottle", "Chair", "Phone"):
            chips.add_widget(
                make_button(
                    text=item,
                    on_release=lambda _b, t=item: self._pick_target(t),
                    bg_color=theme.BG_SURFACE_ALT,
                    text_color=theme.TEXT_PRIMARY,
                    height_dp=46,
                )
            )
        root.add_widget(chips)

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
        self._guidance_lbl = MDLabel(
            text="Select an object above and pan your camera slowly.",
            theme_text_color="Custom",
            text_color=theme.ACCENT_CYAN,
            bold=True,
            font_style="Title",
            role="medium",
        )
        card.add_widget(self._guidance_lbl)
        root.add_widget(card)

        root.add_widget(
            make_button(
                text="Stop Search",
                icon="stop",
                on_release=lambda *_: self._stop_search(),
                bg_color=theme.BG_SURFACE_ALT,
                text_color=theme.TEXT_PRIMARY,
                height_dp=48,
            )
        )
        self.add_widget(root)

    def on_enter(self, *_args) -> None:
        import time

        super().on_enter(*_args)
        self.coordinator.camera.start_async()
        if self.coordinator.active_search_target and self._target_input:
            self._target_input.text = self.coordinator.active_search_target
            self._scanning = True
            self._last_spoken_scan_at = time.monotonic()
        self._clock = Clock.schedule_interval(self._tick, 0.35)

    def set_status_message(self, message: str) -> None:
        if self._guidance_lbl:
            self._guidance_lbl.text = message

    def on_leave(self, *_args) -> None:
        self._scanning = False
        if self._clock is not None:
            self._clock.cancel()
            self._clock = None
        self.coordinator.cancel_active_operations(pause_camera=True)
        super().on_leave(*_args)

    def _pick_target(self, target: str) -> None:
        if self._target_input:
            self._target_input.text = target
        self._start_target_search()

    def _start_target_search(self) -> None:
        query = self._target_input.text.strip() if self._target_input else ""
        if not query:
            self.coordinator.speak("Please enter or choose an object to find.")
            return
        self._scanning = True
        self.coordinator.speak(f"Searching for {query}. Slowly scan around you.")

    def _stop_search(self) -> None:
        self._scanning = False
        if self._guidance_lbl:
            self._guidance_lbl.text = "Object search paused."
        self.coordinator.speak("Object search stopped.")

    def _tick(self, _dt: float) -> None:
        frame, _ts = self.coordinator.camera.get_latest_frame()
        if frame is None:
            return
        if self._cam_view:
            self._cam_view.update_frame(frame)

        if not self._scanning or self._busy:
            return
        query = self._target_input.text.strip() if self._target_input else ""
        if not query:
            return

        self._busy = True
        threading.Thread(target=self._search_worker, args=(query, frame), daemon=True).start()

    def _search_worker(self, query: str, frame) -> None:
        import time

        try:
            now = time.monotonic()
            should_speak = (now - self._last_spoken_scan_at) >= 4.5
            guidance = self.coordinator.search_for_object(query, frame, speak_result=False)
            if guidance.found or should_speak:
                self._last_spoken_scan_at = now
                self.coordinator.speak(guidance.spoken_guidance, interrupt=guidance.found)
            Clock.schedule_once(lambda _dt: self._show_guidance(guidance))
        finally:
            self._busy = False

    def _show_guidance(self, guidance) -> None:
        if self._guidance_lbl:
            self._guidance_lbl.text = guidance.spoken_guidance
            self._guidance_lbl.text_color = theme.STATUS_SAFE if guidance.found else theme.ACCENT_AMBER
        if guidance.found:
            self._scanning = False
