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


def test_face_expression_classification_and_voice_scan(tmp_path) -> None:
    import cv2
    from visionmate.services.assistant_coordinator import AssistantCoordinator

    engine = FaceAwarenessEngine(consent_store_dir=tmp_path / "faces_expr")

    # Happy face (clear upward U-smile curve)
    happy_crop = np.full((96, 96, 3), 185, dtype=np.uint8)
    cv2.circle(happy_crop, (32, 34), 6, (25, 25, 25), -1)
    cv2.circle(happy_crop, (64, 34), 6, (25, 25, 25), -1)
    cv2.ellipse(happy_crop, (48, 66), (20, 10), 0, 0, 180, (25, 25, 25), 3)

    # Surprised face (tall dark open O-mouth)
    surprised_crop = np.full((96, 96, 3), 185, dtype=np.uint8)
    cv2.circle(surprised_crop, (32, 32), 7, (25, 25, 25), -1)
    cv2.circle(surprised_crop, (64, 32), 7, (25, 25, 25), -1)
    cv2.ellipse(surprised_crop, (48, 70), (11, 13), 0, 0, 360, (20, 20, 20), -1)

    # Neutral face (straight horizontal mouth)
    neutral_crop = np.full((96, 96, 3), 185, dtype=np.uint8)
    cv2.circle(neutral_crop, (32, 34), 6, (25, 25, 25), -1)
    cv2.circle(neutral_crop, (64, 34), 6, (25, 25, 25), -1)
    cv2.line(neutral_crop, (30, 70), (66, 70), (25, 25, 25), 3)

    assert engine._classify_expression(happy_crop) == "happy"
    assert engine._classify_expression(surprised_crop) == "surprised"
    assert engine._classify_expression(neutral_crop) == "neutral"

    # Coordinator voice command "scan" triggers face scan and announces reaction
    coord = AssistantCoordinator(data_dir=tmp_path / "coord_scan", headless_tts=True)
    try:
        scene = np.zeros((240, 320, 3), dtype=np.uint8)
        scene[40:136, 112:208] = happy_crop
        coord.face_awareness._detect_faces = lambda _f: [(112, 40, 96, 96)]  # type: ignore[method-assign]
        coord.current_screen = "people"
        parsed, reply = coord.handle_voice_command("scan", frame=scene)
        assert parsed.intent.value == "face_awareness"
        assert "happy" in reply.lower()
    finally:
        coord.shutdown()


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
