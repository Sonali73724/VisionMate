"""VisionMate mobile application entry point (Android APK & Desktop)."""

from __future__ import annotations

import logging
import sys
import traceback

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


def _show_crash_fallback(err_text: str) -> None:
    """Persist startup tracebacks and display a pure-Kivy screen instead of closing silently."""
    try:
        from visionmate.core.platform_utils import get_app_data_dir

        crash_file = get_app_data_dir() / "visionmate_crash.log"
        crash_file.write_text(err_text, encoding="utf-8")
    except Exception:
        pass

    try:
        from kivy.app import App
        from kivy.uix.label import Label
        from kivy.uix.scrollview import ScrollView

        class _CrashFallbackApp(App):
            def build(self):
                sv = ScrollView(do_scroll_x=False)
                lbl = Label(
                    text=f"VisionMate Startup Error:\n\n{err_text}",
                    color=(1, 0.35, 0.35, 1),
                    halign="left",
                    valign="top",
                    size_hint_y=None,
                    padding=(24, 24),
                )
                lbl.bind(width=lambda inst, w: setattr(inst, "text_size", (w - 48, None)))
                lbl.bind(texture_size=lambda inst, sz: setattr(inst, "height", sz[1]))
                sv.add_widget(lbl)
                return sv

        _CrashFallbackApp().run()
    except Exception:
        pass


def main() -> int:
    try:
        from visionmate.ui import VisionMateApp

        app = VisionMateApp()
        app.run()
        return 0
    except Exception:
        err_text = traceback.format_exc()
        logger.exception("VisionMate failed to start:\n%s", err_text)
        _show_crash_fallback(err_text)
        return 1


if __name__ == "__main__":
    sys.exit(main())
