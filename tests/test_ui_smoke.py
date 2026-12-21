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
            "people",
            "emergency",
            "settings",
        ]
        assert sm.screen_names == expected_screens

        for name in expected_screens:
            scr = sm.get_screen(name)
            scr.on_pre_enter()
            assert len(scr.children) >= 1

        login_scr = sm.get_screen("login")
        login_scr._set_mode("register", announce=False)
        assert login_scr._mode == "register"
        login_scr._user_field.text = "SonaliTest"
        login_scr._pin_field.text = "1234"
        login_scr._confirm_pin_field.text = "1234"
        login_scr._submit_primary()
        assert coord.settings_mgr.settings.active_user == "SonaliTest"
        assert sm.current == "home"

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
        home_scr._show_profile()
        assert home_scr._profile_avatar is not None
        # Verify profile photo square crop & settings persistence
        from PIL import Image as PILImage
        from visionmate.core.platform_utils import _save_square_profile_photo

        raw_img = tmp_path / "raw_avatar.png"
        PILImage.new("RGB", (120, 80), color=(90, 40, 180)).save(raw_img)
        cropped = _save_square_profile_photo(raw_img, tmp_path / "saved_avatar.jpg", size=128)
        assert cropped.exists()
        coord.settings_mgr.update(profile_photo_path=str(cropped))
        home_scr._sync_profile_fields()
        assert home_scr._resolve_profile_avatar_path() == str(cropped)

        home_scr._logout()
        assert coord.settings_mgr.settings.active_user == ""
        assert sm.current == "login"
    finally:
        coord.shutdown()
