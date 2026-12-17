"""UI smoke tests verifying VisionMateApp and all 11 KivyMD screens initialize cleanly."""

from __future__ import annotations

from visionmate.services.assistant_coordinator import AssistantCoordinator
from visionmate.ui.app import VisionMateApp


def test_all_eleven_screens_build_without_error(tmp_path) -> None:
    coord = AssistantCoordinator(data_dir=tmp_path, headless_tts=True)
    app = VisionMateApp(coordinator=coord)
    try:
        sm = app.build()
        expected_screens = [
            "splash",
            "onboarding",
            "login",
            "home",
            "live_detection",
            "ocr",
            "voice_assistant",
            "object_finder",
            "navigation",
            "currency",
            "emergency",
            "settings",
        ]
        assert sm.screen_names == expected_screens

        for name in expected_screens:
            scr = sm.get_screen(name)
            scr.on_pre_enter()
            assert len(scr.children) >= 1

        settings_scr = sm.get_screen("settings")
        settings_scr._set_language("Hindi", "hi-IN")
        assert coord.settings_mgr.settings.language == "hi-IN"
        assert coord.tts.language == "hi-IN"

        coord.settings_mgr.update(active_user="TestUser")
        settings_scr._logout()
        assert coord.settings_mgr.settings.active_user == ""
        assert sm.current == "login"

        coord.settings_mgr.update(active_user="HomeUser")
        home_scr = sm.get_screen("home")
        home_scr._logout()
        assert coord.settings_mgr.settings.active_user == ""
        assert sm.current == "login"
    finally:
        coord.shutdown()
