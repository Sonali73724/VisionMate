"""Screen 10: Emergency SOS Screen with Explicit Authorization & Trusted Contacts."""

from __future__ import annotations

from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.scrollview import ScrollView
from kivymd.uix.card import MDCard
from kivymd.uix.label import MDLabel
from kivymd.uix.textfield import MDTextField, MDTextFieldHintText

from visionmate.core.haptics import HapticPattern
from visionmate.ui import theme
from visionmate.ui.widgets import VisionMateBaseScreen, make_button
from visionmate.voice import SpeechPriority


class EmergencyScreen(VisionMateBaseScreen):
    screen_title = "Emergency SOS"
    spoken_intro = (
        "Emergency SOS screen. Location alerts and emergency call are triggered only after your explicit confirmation."
    )

    def __init__(self, coordinator, app_ref, **kwargs) -> None:
        super().__init__(coordinator, app_ref, **kwargs)
        self._status_lbl: MDLabel | None = None
        self._contacts_lbl: MDLabel | None = None
        self._name_input: MDTextField | None = None
        self._phone_input: MDTextField | None = None
        self._confirm_row: BoxLayout | None = None

    def build_ui(self) -> None:
        root = BoxLayout(orientation="vertical", padding=dp(14), spacing=dp(10))
        root.add_widget(self.build_header("Emergency Assistance"))

        scroll = ScrollView(do_scroll_x=False)
        col = BoxLayout(orientation="vertical", spacing=dp(12), size_hint_y=None)
        col.bind(minimum_height=col.setter("height"))

        sos_card = MDCard(
            style="filled",
            theme_bg_color="Custom",
            md_bg_color=(0.24, 0.06, 0.08, 1.0),
            radius=theme.CARD_RADIUS,
            padding=dp(14),
            orientation="vertical",
            spacing=dp(10),
            size_hint_y=None,
            height=dp(200),
        )
        sos_card.bind(minimum_height=sos_card.setter("height"))
        self._status_lbl = MDLabel(
            text="Tap Request SOS below. Confirming will alert and call your trusted contact.",
            theme_text_color="Custom",
            text_color=theme.TEXT_PRIMARY,
            bold=True,
            size_hint_y=None,
        )
        self._status_lbl.bind(texture_size=lambda inst, val: setattr(inst, "height", max(dp(44), val[1] + dp(8))))
        sos_card.add_widget(self._status_lbl)

        sos_card.add_widget(
            make_button(
                text="REQUEST EMERGENCY SOS",
                icon="alert-octagon",
                on_release=lambda *_: self._request_sos(),
                bg_color=theme.STATUS_DANGER,
                text_color=theme.TEXT_PRIMARY,
                height_dp=56,
            )
        )

        self._confirm_row = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(52), spacing=dp(8))
        self._confirm_row.add_widget(
            make_button(
                text="Confirm SOS & Call",
                icon="phone-alert",
                on_release=lambda *_: self._confirm_sos(),
                bg_color=theme.ACCENT_AMBER,
                text_color=theme.TEXT_DARK,
                height_dp=48,
                font_size_sp=13,
                size_hint_x=0.60,
            )
        )
        self._confirm_row.add_widget(
            make_button(
                text="Cancel",
                icon="close",
                on_release=lambda *_: self._cancel_sos(),
                bg_color=theme.BG_SURFACE_ALT,
                text_color=theme.TEXT_PRIMARY,
                height_dp=48,
                font_size_sp=13,
                size_hint_x=0.40,
            )
        )
        sos_card.add_widget(self._confirm_row)
        col.add_widget(sos_card)

        # Add Trusted Contact Form
        form = MDCard(
            style="filled",
            theme_bg_color="Custom",
            md_bg_color=theme.BG_SURFACE,
            radius=theme.CARD_RADIUS,
            padding=dp(12),
            orientation="vertical",
            spacing=dp(10),
            size_hint_y=None,
            height=dp(215),
        )
        form.add_widget(
            MDLabel(
                text="Add Trusted Emergency Contact",
                theme_text_color="Custom",
                text_color=theme.ACCENT_CYAN,
                bold=True,
                size_hint_y=None,
                height=dp(28),
            )
        )
        self._name_input = MDTextField(MDTextFieldHintText(text="Contact Name"), mode="outlined")
        self._phone_input = MDTextField(MDTextFieldHintText(text="Phone Number (with country code)"), mode="outlined")
        form.add_widget(self._name_input)
        form.add_widget(self._phone_input)
        form.add_widget(
            make_button(
                text="Save Contact",
                icon="account-plus",
                on_release=lambda *_: self._add_contact(),
                bg_color=theme.ACCENT_CYAN,
                text_color=theme.TEXT_DARK,
                height_dp=48,
            )
        )
        col.add_widget(form)

        # Contacts List
        list_card = MDCard(
            style="filled",
            theme_bg_color="Custom",
            md_bg_color=theme.BG_SURFACE,
            radius=theme.CARD_RADIUS,
            padding=dp(12),
            orientation="vertical",
            size_hint_y=None,
            height=dp(100),
        )
        list_card.bind(minimum_height=list_card.setter("height"))
        self._contacts_lbl = MDLabel(
            text="No trusted contacts added yet.",
            theme_text_color="Custom",
            text_color=theme.TEXT_SECONDARY,
            size_hint_y=None,
        )
        self._contacts_lbl.bind(texture_size=lambda inst, val: setattr(inst, "height", max(dp(60), val[1] + dp(8))))
        list_card.add_widget(self._contacts_lbl)
        col.add_widget(list_card)

        scroll.add_widget(col)
        root.add_widget(scroll)
        self.add_widget(root)

    def on_enter(self, *_args) -> None:
        super().on_enter(*_args)
        self._refresh_contacts()

    def _refresh_contacts(self) -> None:
        contacts = self.coordinator.emergency.list_contacts()
        if self._contacts_lbl:
            if contacts:
                lines = [f"• {c.name}: {c.phone} ({c.relationship})" for c in contacts]
                self._contacts_lbl.text = "Trusted Contacts:\n" + "\n".join(lines)
            else:
                self._contacts_lbl.text = "No trusted contacts configured yet."

    def _add_contact(self) -> None:
        ok, msg = self.coordinator.emergency.add_contact(
            self._name_input.text,
            self._phone_input.text,
        )
        if ok:
            self._name_input.text = ""
            self._phone_input.text = ""
            self._refresh_contacts()
        if self._status_lbl:
            self._status_lbl.text = msg
        self.coordinator.speak(msg, priority=SpeechPriority.HIGH, interrupt=True)

    def _request_sos(self) -> None:
        self.coordinator.haptics.vibrate(HapticPattern.SOS, force=True)
        prompt = self.coordinator.emergency.request_sos()
        if self._status_lbl:
            self._status_lbl.text = prompt
        self.coordinator.speak(prompt, priority=SpeechPriority.CRITICAL, interrupt=True)

    def _confirm_sos(self) -> None:
        if not self.coordinator.emergency.is_pending_authorization:
            msg = "Tap Request Emergency SOS first, then Confirm Send SOS."
            if self._status_lbl:
                self._status_lbl.text = msg
            self.coordinator.speak(msg, priority=SpeechPriority.HIGH, interrupt=True)
            return

        res = self.coordinator.emergency.confirm_and_send_sos(user_authorized=True, share_location=True)
        if self._status_lbl:
            self._status_lbl.text = res.message
        self.coordinator.audio_cues.play("sos")
        self.coordinator.speak(res.message, priority=SpeechPriority.CRITICAL, interrupt=True)

    def _cancel_sos(self) -> None:
        msg = self.coordinator.emergency.cancel_sos()
        if self._status_lbl:
            self._status_lbl.text = msg
        self.coordinator.speak(msg, priority=SpeechPriority.HIGH, interrupt=True)
