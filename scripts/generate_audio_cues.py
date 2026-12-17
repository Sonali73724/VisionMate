"""Generate offline synthesized WAV audio feedback cues into assets/sounds/."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from visionmate.core.audio_cues import AudioCuePlayer

if __name__ == "__main__":
    player = AudioCuePlayer()
    player.ensure_sound_assets()
    print(f"Audio cues ready in: {player.sounds_dir}")
