"""People & Faces Awareness screen with live camera, count, and consent-based enrollment."""

from __future__ import annotations

import threading

from kivy.clock import Clock
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.scrollview import ScrollView
from kivymd.uix.card import MDCard
from kivymd.uix.label import MDLabel
from kivymd.uix.textfield import MDTextField, MDTextFieldHintText

from visionmate.ui import theme
from visionmate.ui.widgets import CameraFeedView, VisionMateBaseScreen, make_button
from visionmate.voice import SpeechPriority


class PeopleFacesScreen(VisionMateBaseScreen):
    screen_title = "People & Faces"
    spoken_intro = (
        "People and faces screen. Camera is ready. Tap Scan People to detect nearby people "
        "or optionally save a trusted contact face with consent."
    )

    def __init__(self, coordinator, app_ref, **kwargs) -> None:
        super().__init__(coordinator, app_ref, **kwargs)
        self._cam_view: CameraFeedView | None = None
        self._status_lbl: MDLabel | None = None
        self._name_field: MDTextField | None = None
        self._preview_clock = None

    def build_ui(self) -> None:
        root = BoxLayout(orientation="vertical", padding=dp(14), spacing=dp(10))
        root.add_widget(self.build_header("People & Faces", show_cam_switch=True))

        self._cam_view = CameraFeedView(size_hint_y=0.38)
        root.add_widget(self._cam_view)

        root.add_widget(
            make_button(
                text="Scan People & Faces",
                icon="account-search",
                on_release=lambda *_: self._scan_people(),
                bg_color=theme.ACCENT_CYAN,
                text_color=theme.TEXT_DARK,
                height_dp=56,
            )
        )

        status_card = MDCard(
            style="filled",
            theme_bg_color="Custom",
            md_bg_color=theme.BG_SURFACE,
            radius=theme.CARD_RADIUS,
            padding=dp(12),
            size_hint_y=0.22,
        )
        scroll = ScrollView()
        self._status_lbl = MDLabel(
            text="Point camera toward surroundings and tap Scan People & Faces.",
            theme_text_color="Custom",
            text_color=theme.TEXT_PRIMARY,
            font_style="Title",
            role="medium",
            size_hint_y=None,
        )
        self._status_lbl.bind(texture_size=lambda inst, val: setattr(inst, "height", max(dp(56), val[1])))
        scroll.add_widget(self._status_lbl)
        status_card.add_widget(scroll)
        root.add_widget(status_card)

        consent_card = MDCard(
            style="filled",
            theme_bg_color="Custom",
            md_bg_color=theme.BG_SURFACE,
            radius=theme.CARD_RADIUS,
            orientation="vertical",
            padding=dp(12),
            spacing=dp(8),
            size_hint_y=None,
            height=dp(142),
        )
        consent_card.add_widget(
            MDLabel(
                text="Optional: Known Contact (Explicit Consent Only)",
                theme_text_color="Custom",
                text_color=theme.ACCENT_AMBER,
                bold=True,
                size_hint_y=None,
                height=dp(24),
            )
        )
        self._name_field = MDTextField(
            MDTextFieldHintText(text="Contact Name (with their consent)"),
            mode="outlined",
            size_hint_y=None,
            height=dp(48),
        )
        consent_card.add_widget(self._name_field)

        btn_row = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(46), spacing=dp(8))
        btn_row.add_widget(
            make_button(
                text="Save Face",
                icon="account-check",
                on_release=lambda *_: self._enroll_face(),
                bg_color=theme.STATUS_SAFE,
                text_color=theme.TEXT_DARK,
                height_dp=44,
                font_size_sp=13,
                size_hint_x=0.52,
            )
        )
        btn_row.add_widget(
            make_button(
                text="Revoke All",
                icon="account-off",
                on_release=lambda *_: self._revoke_consent(),
                bg_color=theme.STATUS_DANGER,
                text_color=theme.TEXT_PRIMARY,
                height_dp=44,
                font_size_sp=13,
                size_hint_x=0.48,
            )
        )
        consent_card.add_widget(btn_row)
        root.add_widget(consent_card)

        self.add_widget(root)

    def set_status_message(self, message: str) -> None:
        if self._status_lbl:
            self._status_lbl.text = message

    def on_enter(self, *_args) -> None:
        super().on_enter(*_args)
        self.coordinator.camera.start_async()
        self._preview_clock = Clock.schedule_interval(self._update_preview, 0.12)

    def on_leave(self, *_args) -> None:
        if self._preview_clock is not None:
            self._preview_clock.cancel()
            self._preview_clock = None
        self.coordinator.camera.pause()

    def _update_preview(self, _dt: float) -> None:
        frame, _ts = self.coordinator.camera.get_latest_frame()
        if frame is not None and self._cam_view:
            self._cam_view.update_frame(frame)

    def _scan_people(self) -> None:
        self.set_status_message("Scanning for people nearby...")

        def _worker() -> None:
            res = self.coordinator.analyze_faces_from_frame()
            Clock.schedule_once(lambda _dt: self.set_status_message(res.spoken_summary))

        threading.Thread(target=_worker, daemon=True).start()

    def _enroll_face(self) -> None:
        name = (self._name_field.text if self._name_field else "").strip()
        if not name:
            msg = "Please enter the person's name first to save their face with consent."
            self.set_status_message(msg)
            self.coordinator.speak(msg, priority=SpeechPriority.HIGH, interrupt=True)
            return
        frame, _ts = self.coordinator.camera.get_latest_frame()
        if frame is None:
            msg = "Camera frame not ready yet. Wait a second and try again."
            self.set_status_message(msg)
            self.coordinator.speak(msg, priority=SpeechPriority.HIGH, interrupt=True)
            return
        ok, msg = self.coordinator.face_engine.enroll_contact(name, frame, explicit_consent=True)
        self.set_status_message(msg)
        self.coordinator.speak(msg, priority=SpeechPriority.HIGH, interrupt=True)
        if ok and self._name_field:
            self._name_field.text = ""

    def _revoke_consent(self) -> None:
        self.coordinator.face_engine.revoke_all()
        msg = "All known face profiles have been cleared."
        self.set_status_message(msg)
        self.coordinator.speak(msg, priority=SpeechPriority.HIGH, interrupt=True)
