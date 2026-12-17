"""Screen 7: Voice Assistant Screen with Mic, Quick Commands, and Transcript."""

from __future__ import annotations

import threading

from kivy.clock import Clock
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.scrollview import ScrollView
from kivymd.uix.card import MDCard
from kivymd.uix.label import MDLabel
from kivymd.uix.textfield import MDTextField, MDTextFieldHintText

from visionmate.ui import theme
from visionmate.ui.widgets import VisionMateBaseScreen, make_button


class VoiceAssistantScreen(VisionMateBaseScreen):
    screen_title = "Voice Assistant"
    spoken_intro = "Voice assistant screen. Tap Speak Command or choose a quick command."

    def __init__(self, coordinator, app_ref, **kwargs) -> None:
        super().__init__(coordinator, app_ref, **kwargs)
        self._status_lbl: MDLabel | None = None
        self._transcript_lbl: MDLabel | None = None
        self._cmd_input: MDTextField | None = None
        self._history: list[str] = []

    def build_ui(self) -> None:
        root = BoxLayout(orientation="vertical", padding=dp(14), spacing=dp(10))
        root.add_widget(self.build_header("Voice Assistant", show_back=True, show_mic=False))

        self._status_lbl = MDLabel(
            text="Tap the microphone button below and speak naturally.",
            halign="center",
            theme_text_color="Custom",
            text_color=theme.ACCENT_CYAN,
            bold=True,
            size_hint_y=None,
            height=dp(36),
        )
        root.add_widget(self._status_lbl)

        root.add_widget(
            make_button(
                text="Tap to Speak Command",
                icon="microphone",
                on_release=lambda *_: self._listen_now(),
                bg_color=theme.ACCENT_AMBER,
                text_color=theme.TEXT_DARK,
                height_dp=68,
            )
        )

        # Quick accessible command buttons
        quick_grid = GridLayout(cols=2, spacing=dp(8), size_hint_y=None, height=dp(168))
        quick_cmds = (
            ("What's in front?", "What is in front of me?"),
            ("Read this text", "Read this text"),
            ("Detect obstacles", "Detect obstacles"),
            ("Find a chair", "Find a chair"),
            ("Check currency", "Check currency"),
            ("Repeat last", "Repeat the last instruction"),
        )
        for label, cmd in quick_cmds:
            quick_grid.add_widget(
                make_button(
                    text=label,
                    on_release=lambda _b, c=cmd: self._execute_text_command(c),
                    bg_color=theme.BG_SURFACE_ALT,
                    text_color=theme.TEXT_PRIMARY,
                    height_dp=48,
                )
            )
        root.add_widget(quick_grid)

        # Transcript card
        card = MDCard(
            style="filled",
            theme_bg_color="Custom",
            md_bg_color=theme.BG_SURFACE,
            radius=theme.CARD_RADIUS,
            padding=dp(12),
        )
        scroll = ScrollView()
        self._transcript_lbl = MDLabel(
            text="Conversation history will appear here.",
            theme_text_color="Custom",
            text_color=theme.TEXT_PRIMARY,
            size_hint_y=None,
        )
        self._transcript_lbl.bind(texture_size=lambda inst, val: setattr(inst, "height", max(dp(80), val[1])))
        scroll.add_widget(self._transcript_lbl)
        card.add_widget(scroll)
        root.add_widget(card)

        # Text fallback row (useful with Braille keyboards or quiet environments)
        input_row = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(56), spacing=dp(8))
        self._cmd_input = MDTextField(
            MDTextFieldHintText(text="Or type a command..."),
            mode="outlined",
            size_hint_x=0.72,
        )
        input_row.add_widget(self._cmd_input)
        input_row.add_widget(
            make_button(
                text="Send",
                icon="send",
                on_release=lambda *_: self._submit_typed(),
                bg_color=theme.ACCENT_CYAN,
                text_color=theme.TEXT_DARK,
                height_dp=50,
                size_hint_x=0.28,
            )
        )
        root.add_widget(input_row)
        self.add_widget(root)

    def set_status_message(self, message: str) -> None:
        if self._status_lbl:
            self._status_lbl.text = message

    def _listen_now(self) -> None:
        if self.coordinator.speech_recognizer.is_listening:
            self.set_status_message("Already listening... Please speak.")
            return
        self.coordinator.wake_word.pause()
        self.set_status_message("Approved! Yes, you can speak now...")

        def _approve_and_listen() -> None:
            from visionmate.voice import SpeechPriority

            self.coordinator.tts.speak_and_wait(
                "Yes, speak now.",
                priority=SpeechPriority.HIGH,
                interrupt=True,
                timeout_s=2.5,
            )
            self.coordinator.audio_cues.play("ready")
            started = self.coordinator.speech_recognizer.listen_async(
                on_result=lambda text: Clock.schedule_once(lambda _dt: self._execute_text_command(text)),
                on_error=lambda err: Clock.schedule_once(lambda _dt: self._on_listen_error(err)),
                on_status=lambda st: Clock.schedule_once(lambda _dt: self.set_status_message(st)),
            )
            if not started:
                self.coordinator.wake_word.resume()

        threading.Thread(target=_approve_and_listen, daemon=True).start()

    def _on_listen_error(self, err: str) -> None:
        self.coordinator.wake_word.resume()
        if self._status_lbl:
            self._status_lbl.text = err
        self.coordinator.speak(err)

    def _submit_typed(self) -> None:
        if self._cmd_input and self._cmd_input.text.strip():
            cmd = self._cmd_input.text.strip()
            self._cmd_input.text = ""
            self._execute_text_command(cmd)

    def _execute_text_command(self, text: str) -> None:
        if self._status_lbl:
            self._status_lbl.text = f"Processing: {text}"
        self._append_log(f"You: {text}")
        threading.Thread(target=self._run_cmd_worker, args=(text,), daemon=True).start()

    def _run_cmd_worker(self, text: str) -> None:
        from visionmate.voice import VoiceIntent

        parsed, reply = self.coordinator.handle_voice_command(text)
        if parsed.intent != VoiceIntent.STOP_VOICE:
            self.coordinator.wake_word.resume()
        Clock.schedule_once(lambda _dt: self._on_reply(reply, stopped=(parsed.intent == VoiceIntent.STOP_VOICE)))

    def _on_reply(self, reply: str, stopped: bool = False) -> None:
        if self._status_lbl:
            self._status_lbl.text = reply if stopped else "Ready for next command."
        self._append_log(f"VisionMate: {reply}")

    def _append_log(self, line: str) -> None:
        self._history.append(line)
        self._history = self._history[-14:]
        if self._transcript_lbl:
            self._transcript_lbl.text = "\n\n".join(self._history)
