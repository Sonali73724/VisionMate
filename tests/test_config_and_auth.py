"""Unit tests for SettingsManager and AuthService."""

from __future__ import annotations

from visionmate.config.settings_manager import SettingsManager
from visionmate.services.auth_service import AuthService


def test_settings_persistence_and_clamping(tmp_path) -> None:
    cfg = tmp_path / "settings.json"
    mgr = SettingsManager(cfg)
    mgr.update(speech_rate=5.0, speech_volume=-1.0, preferred_currency="INR", battery_saver_mode=True)

    reloaded = SettingsManager(cfg)
    assert reloaded.settings.speech_rate == 2.0
    assert reloaded.settings.speech_volume == 0.0
    assert reloaded.settings.preferred_currency == "INR"
    assert reloaded.settings.battery_saver_mode is True


def test_auth_register_login_and_guest(tmp_path) -> None:
    auth = AuthService(tmp_path / "users.json")

    bad = auth.register("A", "12")
    assert not bad.success

    reg = auth.register("Asha", "1234")
    assert reg.success
    assert reg.username == "Asha"

    dup = auth.register("asha", "9999")
    assert not dup.success

    ok = auth.login("Asha", "1234")
    assert ok.success

    wrong = auth.login("Asha", "0000")
    assert not wrong.success

    guest = auth.login_guest()
    assert guest.success
    assert guest.username == "Guest"


def test_language_and_logout_flow(tmp_path) -> None:
    from visionmate.services.assistant_coordinator import AssistantCoordinator

    routed: list[str] = []
    coord = AssistantCoordinator(data_dir=tmp_path, headless_tts=True)
    try:
        coord.on_screen_change_requested = routed.append
        coord.settings_mgr.update(active_user="Asha", language="hi-IN")
        coord.apply_settings_to_subsystems()
        assert coord.tts.language == "hi-IN"
        assert coord.speech_recognizer.language == "hi-IN"

        coord.logout()
        assert coord.settings_mgr.settings.active_user == ""
        assert "login" in routed
    finally:
        coord.shutdown()
