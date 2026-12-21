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


def test_multiple_saved_faces_recognized_and_called_by_name(tmp_path) -> None:
    import cv2

    engine = FaceAwarenessEngine(consent_store_dir=tmp_path / "faces_multi")

    # Build two distinct face-like crops with distinct high-contrast facial patterns
    riya_crop = np.full((96, 96, 3), 180, dtype=np.uint8)
    cv2.circle(riya_crop, (32, 34), 7, (20, 20, 20), -1)
    cv2.circle(riya_crop, (64, 34), 7, (20, 20, 20), -1)
    cv2.ellipse(riya_crop, (48, 68), (18, 8), 0, 0, 180, (30, 30, 30), 3)

    amit_crop = np.full((96, 96, 3), 110, dtype=np.uint8)
    cv2.rectangle(amit_crop, (20, 24), (40, 38), (240, 240, 240), -1)
    cv2.rectangle(amit_crop, (56, 24), (76, 38), (240, 240, 240), -1)
    cv2.line(amit_crop, (48, 30), (48, 62), (25, 25, 25), 5)
    cv2.line(amit_crop, (30, 74), (66, 74), (20, 20, 20), 4)

    assert engine.enroll_contact("Riya", riya_crop, consent_granted=True) is True
    assert engine.enroll_contact("Amit", amit_crop, consent_granted=True) is True
    assert engine.list_enrolled_contacts() == ["Amit", "Riya"]

    # Reload from disk and verify persistence + individual matching
    reloaded = FaceAwarenessEngine(consent_store_dir=tmp_path / "faces_multi")
    assert reloaded.list_enrolled_contacts() == ["Amit", "Riya"]
    assert reloaded._match_contact(riya_crop) == "Riya"
    assert reloaded._match_contact(amit_crop) == "Amit"

    # Place Riya's crop inside a synthetic frame and mock _detect_faces to verify naming summary
    scene = np.zeros((240, 320, 3), dtype=np.uint8)
    scene[40:136, 112:208] = riya_crop
    reloaded._detect_faces = lambda _f: [(112, 40, 96, 96)]  # type: ignore[method-assign]
    res = reloaded.analyze(scene, [], consent_enabled=True)
    assert res.recognized_names == ["Riya"]
    assert "Riya is in front of you." in res.spoken_summary

    assert reloaded.delete_contact("Amit") is True
    assert reloaded.list_enrolled_contacts() == ["Riya"]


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
