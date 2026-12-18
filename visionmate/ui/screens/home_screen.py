"""Screen 4: Accessible High-Contrast Home Dashboard."""

from __future__ import annotations

from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.scrollview import ScrollView
from kivymd.uix.button import MDIconButton
from kivymd.uix.card import MDCard
from kivymd.uix.label import MDLabel

from visionmate.core.haptics import HapticPattern
from visionmate.ui import theme
from visionmate.ui.widgets import AccessibleCard, VisionMateBaseScreen
from visionmate.voice import SpeechPriority


class HomeDashboardScreen(VisionMateBaseScreen):
    screen_title = "VisionMate Home"
    spoken_intro = "Home dashboard. Choose a feature card or tap Speak Command at the bottom."

    def __init__(self, coordinator, app_ref, **kwargs) -> None:
        super().__init__(coordinator, app_ref, **kwargs)
        self._welcome_lbl: MDLabel | None = None

    def build_ui(self) -> None:
        root = BoxLayout(orientation="vertical", padding=dp(14), spacing=dp(10))
        header = self.build_header("VisionMate", show_back=False, show_mic=True)
        logout_icon = MDIconButton(
            icon="logout",
            style="tonal",
            theme_bg_color="Custom",
            md_bg_color=theme.BG_SURFACE_ALT,
            theme_icon_color="Custom",
            icon_color=theme.STATUS_DANGER,
            size_hint=(None, None),
            size=(dp(46), dp(46)),
        )
        logout_icon.bind(on_release=lambda *_: self._logout())
        header.add_widget(logout_icon)
        root.add_widget(header)

        banner = MDCard(
            style="filled",
            theme_bg_color="Custom",
            md_bg_color=theme.BG_SURFACE_ALT,
            radius=theme.CARD_RADIUS,
            padding=dp(14),
            size_hint_y=None,
            height=dp(72),
            orientation="vertical",
        )
        self._welcome_lbl = MDLabel(
            text="Ready to assist. Say 'What is in front of me?'",
            theme_text_color="Custom",
            text_color=theme.ACCENT_AMBER,
            bold=True,
            font_style="Title",
            role="medium",
        )
        banner.add_widget(self._welcome_lbl)
        root.add_widget(banner)

        scroll = ScrollView(do_scroll_x=False)
        grid = GridLayout(cols=2, spacing=dp(12), size_hint_y=None, padding=(0, dp(4)))
        grid.bind(minimum_height=grid.setter("height"))

        cards_spec = [
            ("Live Vision", "Detect objects & obstacles", "eye", theme.ACCENT_CYAN, lambda: self.go_to("live_detection")),
            ("Read Text (OCR)", "Books, labels & signs", "text-box-search", theme.ACCENT_AMBER, lambda: self.go_to("ocr")),
            ("Voice Assistant", "Hands-free commands", "microphone-message", theme.ACCENT_INDIGO, lambda: self.go_to("voice_assistant")),
            ("Find Object", "Locate lost items", "crosshairs-gps", theme.STATUS_SAFE, lambda: self.go_to("object_finder")),
            ("Navigation", "Doors, stairs & path", "compass", theme.ACCENT_CYAN, lambda: self.go_to("navigation")),
            ("Currency Scan", "Identify cash notes", "cash", theme.ACCENT_AMBER, lambda: self.go_to("currency")),
            ("People & Faces", "Count & consent lookup", "account-group", theme.ACCENT_INDIGO, lambda: self.go_to("people")),
            ("Emergency SOS", "Alert trusted contacts", "alert-octagon", theme.STATUS_DANGER, lambda: self.go_to("emergency")),
            ("Settings", "Voice, speed & privacy", "cog", theme.TEXT_SECONDARY, lambda: self.go_to("settings")),
            ("Repeat Last", "Hear last instruction", "replay", theme.STATUS_SAFE, lambda: self.coordinator.tts.repeat_last()),
            ("Logout", "Sign out of account", "logout", theme.STATUS_DANGER, self._logout),
        ]

        for title, sub, icon, accent, cb in cards_spec:
            grid.add_widget(
                AccessibleCard(
                    title=title,
                    subtitle=sub,
                    icon=icon,
                    accent_color=accent,
                    on_activate=cb,
                )
            )

        scroll.add_widget(grid)
        root.add_widget(scroll)
        root.add_widget(self.build_voice_footer())
        self.add_widget(root)

    def on_enter(self, *_args) -> None:
        user = self.coordinator.settings_mgr.settings.active_user or "Friend"
        self.set_status_message(f"Hello {user}. Say 'Hey Vision' or 'Speak' to enable Voice Assistant.")
        super().on_enter(*_args)

    def set_status_message(self, message: str) -> None:
        if self._welcome_lbl:
            self._welcome_lbl.text = message

    def _logout(self) -> None:
        self.coordinator.haptics.vibrate(HapticPattern.TAP)
        self.coordinator.logout()
        self.app_ref.navigate_to("login")

    def _quick_currency(self) -> None:
        self.set_status_message("Opening camera to scan currency note...")
        self.coordinator.speak("Scanning currency note. Hold steady.", priority=SpeechPriority.HIGH, interrupt=True)

        def _worker() -> None:
            from kivy.clock import Clock

            res = self.coordinator.recognize_currency_from_frame()
            Clock.schedule_once(lambda _dt: self.set_status_message(res.spoken_message))

        import threading

        threading.Thread(target=_worker, daemon=True).start()

    def _quick_faces(self) -> None:
        self.set_status_message("Opening camera to check people nearby...")
        self.coordinator.speak("Checking people around you.", priority=SpeechPriority.HIGH, interrupt=True)

        def _worker() -> None:
            from kivy.clock import Clock

            res = self.coordinator.analyze_faces_from_frame()
            Clock.schedule_once(lambda _dt: self.set_status_message(res.spoken_summary))

        import threading

        threading.Thread(target=_worker, daemon=True).start()
