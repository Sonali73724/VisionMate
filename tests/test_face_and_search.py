"""Tests for FaceAwarenessEngine consent policy and ObjectSearchEngine."""

from __future__ import annotations

import numpy as np

from visionmate.ai.face_awareness import FaceAwarenessEngine
from visionmate.ai.object_search import ObjectSearchEngine
from visionmate.ai.types import BoundingBox, Detection


def test_face_awareness_requires_explicit_consent(tmp_path, sample_bgr_frame) -> None:
    engine = FaceAwarenessEngine(consent_store_dir=tmp_path / "faces")
    face_crop = np.full((80, 80, 3), 180, dtype=np.uint8)

    # Cannot enroll without consent
    assert engine.enroll_contact("Maya", face_crop, consent_granted=False) is False
    assert engine.list_enrolled_contacts() == []

    # Enroll with consent, then verify revocation wipes data
    assert engine.enroll_contact("Maya", face_crop, consent_granted=True) is True
    assert engine.list_enrolled_contacts() == ["Maya"]

    dets = [Detection("person", 0.9, BoundingBox(0.3, 0.1, 0.7, 0.9), direction="center", distance_m=1.6)]
    res_no_consent = engine.analyze(sample_bgr_frame, dets, consent_enabled=False)
    assert res_no_consent.person_count >= 1
    assert res_no_consent.recognized_names == []

    engine.revoke_all_consent()
    assert engine.list_enrolled_contacts() == []


def test_object_search_synonyms_and_guidance() -> None:
    search = ObjectSearchEngine()
    assert search.resolve_target("Find my water bottle") == "bottle"
    assert search.resolve_target("where is my smartphone") == "cell phone"

    bottle = Detection(
        "bottle",
        0.88,
        BoundingBox(0.7, 0.3, 0.85, 0.75),
        direction="right",
        distance_m=1.1,
        distance_band="near",
    )
    found = search.search("my water bottle", [bottle])
    assert found.found is True
    assert "right" in found.spoken_guidance.lower()

    missing = search.search("my laptop", [bottle])
    assert missing.found is False
    assert "scanning" in missing.spoken_guidance.lower()
