"""People & Faces Awareness screen with live recognition boxes and multi-face save."""

from __future__ import annotations

import threading

from kivy.clock import Clock
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.scrollview import ScrollView
from kivymd.uix.card import MDCard
from kivymd.uix.label import MDLabel
from kivymd.uix.textfield import MDTextField, MDTextFieldHintText

from visionmate.core.haptics import HapticPattern
from visionmate.ui import theme
from visionmate.ui.widgets import CameraFeedView, VisionMateBaseScreen, make_button
from visionmate.voice import SpeechPriority


class PeopleFacesScreen(VisionMateBaseScreen):
    screen_title = "People & Faces"
    spoken_intro = (
        "People and faces screen. Camera is active. Scan known faces to save their names, "
        "or tap Scan People to hear who is in front of you."
    )

    def __init__(self, coordinator, app_ref, **kwargs) -> None:
        super().__init__(coordinator, app_ref, **kwargs)
        self._cam_view: CameraFeedView | None = None
        self._status_lbl: MDLabel | None = None
        self._saved_lbl: MDLabel | None = None
        self._name_field: MDTextField | None = None
        self._preview_clock = None
        self._auto_scan_clock = None
        self._auto_scan_attempts = 0
        self._preview_tick = 0
        self._last_labeled = []

    def build_ui(self) -> None:
        root = BoxLayout(orientation="vertical", padding=dp(14), spacing=dp(10))
        root.add_widget(self.build_header("People & Faces", show_cam_switch=True))

        self._cam_view = CameraFeedView(size_hint_y=0.36)
        root.add_widget(self._cam_view)

        root.add_widget(
            make_button(
                text="Scan People & Recognize Names",
                icon="account-search",
                on_release=lambda *_: self._scan_people(),
                bg_color=theme.ACCENT_CYAN,
                text_color=theme.TEXT_DARK,
                height_dp=54,
            )
        )

        status_card = MDCard(
            style="filled",
            theme_bg_color="Custom",
            md_bg_color=theme.BG_SURFACE,
            line_color=theme.BORDER_SUBTLE,
            line_width=1.0,
            radius=theme.CARD_RADIUS,
            padding=dp(12),
            size_hint_y=0.20,
        )
        scroll = ScrollView()
        self._status_lbl = MDLabel(
            text="Point camera at people and tap Scan People (or say 'Scan') to recognize names and reactions.",
            theme_text_color="Custom",
            text_color=theme.TEXT_PRIMARY,
            font_style="Title",
            role="medium",
            size_hint_y=None,
        )
        self._status_lbl.bind(texture_size=lambda inst, val: setattr(inst, "height", max(dp(50), val[1])))
        scroll.add_widget(self._status_lbl)
        status_card.add_widget(scroll)
        root.add_widget(status_card)

        consent_card = MDCard(
            style="filled",
            theme_bg_color="Custom",
            md_bg_color=theme.BG_SURFACE,
            line_color=theme.BORDER_SUBTLE,
            line_width=1.0,
            radius=theme.CARD_RADIUS,
            orientation="vertical",
            padding=dp(12),
            spacing=dp(8),
            size_hint_y=None,
            height=dp(186),
        )
        consent_card.bind(minimum_height=consent_card.setter("height"))
        consent_hdr = MDLabel(
            text="Scan & Save Known Faces (Multiple)",
            theme_text_color="Custom",
            text_color=theme.ACCENT_AMBER,
            bold=True,
            halign="left",
            valign="top",
            size_hint=(1, None),
            height=dp(24),
        )
        consent_hdr.bind(width=lambda inst, w: setattr(inst, "text_size", (max(dp(40), w), None)))
        consent_hdr.bind(texture_size=lambda inst, ts: setattr(inst, "height", max(dp(22), ts[1] + dp(2))))
        consent_card.add_widget(consent_hdr)
        self._saved_lbl = MDLabel(
            text="Saved Faces (0): None yet",
            theme_text_color="Custom",
            text_color=theme.ACCENT_CYAN,
            font_style="Body",
            role="small",
            shorten=True,
            size_hint_y=None,
            height=dp(20),
        )
        consent_card.add_widget(self._saved_lbl)
        self._name_field = MDTextField(
            MDTextFieldHintText(text="Person Name (e.g. Riya, Amit)"),
            mode="outlined",
            size_hint_y=None,
            height=dp(52),
        )
        consent_card.add_widget(self._name_field)

        btn_row = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(46), spacing=dp(8))
        btn_row.add_widget(
            make_button(
                text="Scan & Save Face",
                icon="account-plus",
                on_release=lambda *_: self._enroll_face(),
                bg_color=theme.STATUS_SAFE,
                text_color=theme.TEXT_DARK,
                height_dp=44,
                font_size_sp=13,
                size_hint_x=0.58,
            )
        )
        btn_row.add_widget(
            make_button(
                text="Clear All",
                icon="account-off",
                on_release=lambda *_: self._revoke_consent(),
                bg_color=theme.STATUS_DANGER,
                text_color=theme.TEXT_PRIMARY,
                height_dp=44,
                font_size_sp=13,
                size_hint_x=0.42,
            )
        )
        consent_card.add_widget(btn_row)
        root.add_widget(consent_card)

        self.add_widget(root)

    def set_status_message(self, message: str) -> None:
        if self._status_lbl:
            self._status_lbl.text = message

    def _refresh_saved_list(self) -> None:
        if self._saved_lbl is None:
            return
        names = self.coordinator.face_awareness.list_enrolled_contacts()
        if names:
            self._saved_lbl.text = f"Saved Faces ({len(names)}): {', '.join(names)}"
        else:
            self._saved_lbl.text = "Saved Faces (0): None yet"

    def on_enter(self, *_args) -> None:
        self._refresh_saved_list()
        was_suppressed = self.coordinator.consume_suppress_screen_intro()
        if not was_suppressed and self.spoken_intro and self.coordinator.settings_mgr.settings.auto_speak_screen:
            self.coordinator.speak(self.spoken_intro, priority=SpeechPriority.NORMAL)
        if self._backdrop is not None:
            self._backdrop.start()
        self.coordinator.camera.start_async()
        self._preview_clock = Clock.schedule_interval(self._update_preview, 0.12)
        if not was_suppressed and not self.coordinator.tts.headless:
            self._auto_scan_attempts = 0
            if self._auto_scan_clock is not None:
                self._auto_scan_clock.cancel()
            self._auto_scan_clock = Clock.schedule_interval(self._try_auto_scan_on_enter, 0.2)

    def _try_auto_scan_on_enter(self, _dt: float) -> None:
        self._auto_scan_attempts += 1
        frame, _ts = self.coordinator.camera.get_latest_frame()
        if frame is not None:
            if self._auto_scan_clock is not None:
                self._auto_scan_clock.cancel()
                self._auto_scan_clock = None
            self._scan_people()
        elif self._auto_scan_attempts >= 20:  # ~4s timeout if camera didn't open
            if self._auto_scan_clock is not None:
                self._auto_scan_clock.cancel()
                self._auto_scan_clock = None

    def on_leave(self, *_args) -> None:
        if self._auto_scan_clock is not None:
            self._auto_scan_clock.cancel()
            self._auto_scan_clock = None
        if self._preview_clock is not None:
            self._preview_clock.cancel()
            self._preview_clock = None
        self.coordinator.cancel_active_operations(pause_camera=True)
        super().on_leave(*_args)

    def _update_preview(self, _dt: float) -> None:
        frame, _ts = self.coordinator.camera.get_latest_frame()
        if frame is None or self._cam_view is None:
            return
        self._preview_tick += 1
        if self._preview_tick % 2 == 1:
            consent = bool(
                self.coordinator.settings_mgr.settings.face_recognition_consent
                or self.coordinator.face_awareness.list_enrolled_contacts()
            )
            self._last_labeled = self.coordinator.face_awareness.label_faces_with_expressions(
                frame, consent_enabled=consent
            )
        annotated = self.coordinator.face_awareness.draw_face_annotations(frame, self._last_labeled)
        self._cam_view.update_frame(annotated)

    def _scan_people(self) -> None:
        self.coordinator.haptics.vibrate(HapticPattern.TAP)
        # Ensure saved contacts can be recognized right away when explicitly scanning on this screen
        if self.coordinator.face_awareness.list_enrolled_contacts() and not self.coordinator.settings_mgr.settings.face_recognition_consent:
            self.coordinator.settings_mgr.update(face_recognition_consent=True)
        self.set_status_message("Scanning faces & recognizing saved people...")

        def _worker() -> None:
            res = self.coordinator.analyze_faces_from_frame()
            Clock.schedule_once(lambda _dt: self.set_status_message(res.spoken_summary))

        threading.Thread(target=_worker, daemon=True).start()

    def _enroll_face(self) -> None:
        self.coordinator.haptics.vibrate(HapticPattern.TAP)
        name = (self._name_field.text if self._name_field else "").strip()
        if not name:
            msg = "Please enter the person's name first, then tap Scan and Save Face."
            self.set_status_message(msg)
            self.coordinator.speak(msg, priority=SpeechPriority.HIGH, interrupt=True)
            return
        frame, _ts = self.coordinator.camera.get_latest_frame()
        if frame is None:
            msg = "Camera frame not ready yet. Wait a second and try again."
            self.set_status_message(msg)
            self.coordinator.speak(msg, priority=SpeechPriority.HIGH, interrupt=True)
            return

        self.set_status_message("Scanning and saving face...")

        def _enroll_worker() -> None:
            dets = self.coordinator.object_detector.detect(frame)
            ok, _saved_names, msg = self.coordinator.face_awareness.enroll_from_camera_frame(
                name, frame, consent_granted=True, detections=dets
            )

            def _finish(_dt: float) -> None:
                if ok:
                    self.coordinator.settings_mgr.update(face_recognition_consent=True)
                    self.coordinator.haptics.vibrate(HapticPattern.SUCCESS)
                    self._refresh_saved_list()
                    if self._name_field:
                        self._name_field.text = ""
                self.set_status_message(msg)
                self.coordinator.speak(msg, priority=SpeechPriority.HIGH, interrupt=True)

            Clock.schedule_once(_finish, 0)

        threading.Thread(target=_enroll_worker, daemon=True).start()

    def _revoke_consent(self) -> None:
        self.coordinator.haptics.vibrate(HapticPattern.TAP)
        self.coordinator.face_awareness.revoke_all_consent()
        self.coordinator.settings_mgr.update(face_recognition_consent=False)
        self._last_labeled = []
        self._refresh_saved_list()
        msg = "All saved face profiles have been cleared."
        self.set_status_message(msg)
        self.coordinator.speak(msg, priority=SpeechPriority.HIGH, interrupt=True)
