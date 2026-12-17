"""Shared pytest fixtures for VisionMate test suite."""

from __future__ import annotations

import numpy as np
import pytest


@pytest.fixture
def sample_bgr_frame() -> np.ndarray:
    """Create a synthetic textured 480x640 BGR frame."""
    rng = np.random.default_rng(42)
    frame = rng.integers(40, 210, size=(480, 640, 3), dtype=np.uint8)
    return frame
