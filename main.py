"""VisionMate mobile application entry point (Android APK & Desktop)."""

from __future__ import annotations

import logging
import sys

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)


def main() -> int:
    from visionmate.ui import VisionMateApp

    app = VisionMateApp()
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
