"""Tests for EmergencyService authorization gate, NavigationService, CameraManager, and Coordinator."""

from __future__ import annotations

import time

from visionmate.ai.object_detector import ObjectDetector
from visionmate.ai.types import BoundingBox, Detection
from visionmate.config.constants import SAFETY_DISCLAIMER
from visionmate.core.camera_manager import CameraManager
from visionmate.services.assistant_coordinator import AssistantCoordinator
from visionmate.services.emergency_service import EmergencyService
from visionmate.services.navigation_service import NavigationService


def test_emergency_requires_explicit_authorization(tmp_path) -> None:
    sent: list[tuple[str, str]] = []
    calls: list[str] = []
    svc = EmergencyService(
        contacts_path=tmp_path / "contacts.json",
        sms_sender=lambda phone, msg: sent.append((phone, msg)) or True,
        location_provider=lambda: (28.6139, 77.2090),
        call_sender=lambda phone: calls.append(phone) or True,
    )

    ok, _ = svc.add_contact("Riya", "+919876543210", "Sister")
    assert ok

    # Unauthorized send must block both SMS and emergency call
    blocked = svc.confirm_and_send_sos(user_authorized=False)
    assert not blocked.dispatched
    assert not blocked.call_initiated
    assert len(sent) == 0
    assert len(calls) == 0

    prompt = svc.request_sos()
    assert svc.is_pending_authorization
    assert "Confirm SOS" in prompt

    sent_res = svc.confirm_and_send_sos(user_authorized=True, share_location=True)
    assert sent_res.dispatched is True
    assert sent_res.call_initiated is True
    assert sent_res.location == (28.6139, 77.2090)
    assert len(sent) == 1
    assert calls == ["+919876543210"]
    assert "28.6139,77.209" in sent[0][1]


def test_navigation_corridor_and_safety_disclaimer(sample_bgr_frame) -> None:
    nav = NavigationService(location_provider=lambda: (12.9716, 77.5946))
    dets = [
        Detection("person", 0.9, BoundingBox(0.4, 0.1, 0.6, 0.9), direction="center", distance_m=0.8),
        Detection("door", 0.85, BoundingBox(0.75, 0.2, 0.95, 0.8), direction="right", distance_m=3.0),
    ]
    res = nav.analyze_navigation(sample_bgr_frame, dets)
    assert res.corridor_clearance in ("left", "right")
    assert res.safety_note == SAFETY_DISCLAIMER
    assert res.gps_location == (12.9716, 77.5946)


def test_camera_manager_push_and_coordinator_voice_flow(tmp_path, sample_bgr_frame) -> None:
    cam = CameraManager()
    cam.push_external_frame(sample_bgr_frame)
    frame, ts = cam.get_latest_frame()
    assert frame is not None and ts > 0

    mock_det = ObjectDetector(
        custom_infer_fn=lambda _f: [Detection("chair", 0.95, BoundingBox(0.05, 0.2, 0.30, 0.85))]
    )
    coord = AssistantCoordinator(data_dir=tmp_path, headless_tts=True, custom_detector=mock_det)
    try:
        coord.camera.push_external_frame(sample_bgr_frame)
        parsed, reply = coord.handle_voice_command("What is in front of me?")
        assert parsed.intent.value == "describe_scene"
        assert "chair" in reply.lower()

        parsed_find, reply_find = coord.handle_voice_command("Find a chair")
        assert parsed_find.intent.value == "find_object"
        assert "found chair" in reply_find.lower()
        time.sleep(0.05)
    finally:
        coord.shutdown()
