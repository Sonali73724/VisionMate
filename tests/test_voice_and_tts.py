"""Tests for NLP IntentParser and priority TTSEngine."""

from __future__ import annotations

import time

from visionmate.voice.intent_parser import IntentParser, VoiceIntent
from visionmate.voice.speech_localizer import localize_for_speech
from visionmate.voice.tts_engine import SpeechPriority, TTSEngine
from visionmate.voice.wake_word import WakeWordListener, extract_stop_command, extract_wake_command


def test_intent_parser_covers_core_commands() -> None:
    parser = IntentParser()

    assert parser.parse("What is in front of me?").intent == VoiceIntent.DESCRIBE_SCENE
    assert parser.parse("Read this text").intent == VoiceIntent.READ_TEXT
    assert parser.parse("Read this document").intent == VoiceIntent.READ_TEXT
    assert parser.parse("Detect obstacles").intent == VoiceIntent.DETECT_OBSTACLES
    assert parser.parse("Describe my surroundings").intent == VoiceIntent.DESCRIBE_SCENE
    assert parser.parse("Repeat the last instruction").intent == VoiceIntent.REPEAT_LAST

    find_intent = parser.parse("Find my water bottle")
    assert find_intent.intent == VoiceIntent.FIND_OBJECT
    assert find_intent.target_object == "water bottle"

    assert parser.parse("What note is this currency?").intent == VoiceIntent.RECOGNIZE_CURRENCY
    assert parser.parse("How many people are around?").intent == VoiceIntent.FACE_AWARENESS
    assert parser.parse("Scan people").intent == VoiceIntent.FACE_AWARENESS
    assert parser.parse("Scan people and faces").intent == VoiceIntent.FACE_AWARENESS
    assert parser.parse("Emergency SOS").intent == VoiceIntent.EMERGENCY_SOS
    assert parser.parse("Confirm SOS").intent == VoiceIntent.CONFIRM_SOS


def test_intent_parser_opens_all_modules_by_name() -> None:
    parser = IntentParser()
    cases = {
        "home": "home",
        "dashboard": "home",
        "live vision": "live_detection",
        "live detection": "live_detection",
        "camera": "live_detection",
        "ocr": "ocr",
        "document reader": "ocr",
        "voice assistant": "voice_assistant",
        "object finder": "object_finder",
        "navigation": "navigation",
        "smart navigation": "navigation",
        "people": "people",
        "people and faces": "people",
        "emergency": "emergency",
        "emergency assistance": "emergency",
        "settings": "settings",
        "settings kholo": "settings",
        "open ocr": "ocr",
        "navigation chalu karo": "navigation",
        "onboarding": "onboarding",
        "login": "login",
    }
    for spoken, expected_screen in cases.items():
        res = parser.parse(spoken)
        assert res.intent == VoiceIntent.NAVIGATE_SCREEN, f"Failed for {spoken}: {res}"
        assert res.target_screen == expected_screen


def test_wake_word_speak_triggers_and_extracts_command() -> None:
    assert extract_wake_command("speak") == (True, "")
    assert extract_wake_command("Hey Vision") == (True, "")
    assert extract_wake_command("hey vision speak") == (True, "")
    assert extract_wake_command("hey vision speak find my chair") == (True, "find my chair")
    assert extract_wake_command("Hey Vision open settings") == (True, "open settings")
    assert extract_wake_command("VisionMate navigation") == (True, "navigation")
    assert extract_wake_command("hello world") == (False, "")

    woke: list[str] = []
    stopped: list[bool] = []
    listener = WakeWordListener(
        wake_word="hey vision",
        enabled=True,
        on_wake=woke.append,
        on_stop=lambda: stopped.append(True),
    )
    assert listener.process_transcript("hey vision") is True
    assert listener.process_transcript("please speak") is True
    assert listener.process_transcript("speak navigation") is True
    assert woke == ["", "", "navigation"]

    assert extract_stop_command("stop") is True
    assert extract_stop_command("disable") is True
    assert extract_stop_command("stop reading") is False
    assert listener.process_transcript("stop") is True
    assert listener.is_paused is True
    assert stopped == [True]


def test_active_mode_routes_chair_and_front_commands_with_camera(tmp_path, sample_bgr_frame) -> None:
    from visionmate.ai.object_detector import ObjectDetector
    from visionmate.ai.types import BoundingBox, Detection
    from visionmate.services.assistant_coordinator import AssistantCoordinator

    routed: list[str] = []
    mock_det = ObjectDetector(
        custom_infer_fn=lambda _f: [Detection("chair", 0.92, BoundingBox(0.35, 0.2, 0.65, 0.85))]
    )
    coord = AssistantCoordinator(data_dir=tmp_path, headless_tts=True, custom_detector=mock_det)
    try:
        coord.on_screen_change_requested = routed.append
        coord.camera.push_external_frame(sample_bgr_frame)
        coord.camera._running = True
        coord.camera._paused = False
        coord.camera._frame_count = 5

        cmds: list[str] = []
        coord.wake_word.on_command = cmds.append
        coord.wake_word.set_active_mode(True)
        coord.wake_word.process_transcript("find my chair")
        assert cmds == ["find my chair"]

        parsed, reply = coord.handle_voice_command("find my chair", frame=sample_bgr_frame)
        assert parsed.intent == VoiceIntent.FIND_OBJECT
        assert "chair" in reply.lower()

        parsed2, reply2 = coord.handle_voice_command("what is in front of me")
        assert parsed2.intent == VoiceIntent.DESCRIBE_SCENE
        assert "live_detection" in routed
        assert "chair" in reply2.lower()
    finally:
        coord.shutdown()


def test_stop_voice_intent_and_tts_speak_and_wait(tmp_path) -> None:
    from visionmate.services.assistant_coordinator import AssistantCoordinator

    parser = IntentParser()
    assert parser.parse("stop").intent == VoiceIntent.STOP_VOICE
    assert parser.parse("disable assistant").intent == VoiceIntent.STOP_VOICE
    assert parser.parse("band karo").intent == VoiceIntent.STOP_VOICE

    coord = AssistantCoordinator(data_dir=tmp_path, headless_tts=True)
    try:
        assert "enabled" in coord.enable_voice_assistant().lower()
        assert coord.voice_assistant_enabled is True
        assert coord.tts.speak_and_wait("Voice Assistant enabled.", timeout_s=1.0) is True
        parsed, reply = coord.handle_voice_command("stop")
        assert parsed.intent == VoiceIntent.STOP_VOICE
        assert coord.voice_assistant_enabled is False
        assert coord.wake_word.is_paused is True
        assert "disabled" in reply.lower()
    finally:
        coord.shutdown()


def test_tts_engine_headless_pause_resume_and_repeat() -> None:
    spoken: list[str] = []
    tts = TTSEngine(headless=True, on_utterance=spoken.append)
    try:
        tts.speak("Chair on your left.", priority=SpeechPriority.NORMAL)
        time.sleep(0.15)
        assert "Chair on your left." in spoken

        repeated = tts.repeat_last()
        time.sleep(0.15)
        assert repeated == "Chair on your left."
        assert spoken.count("Chair on your left.") >= 2

        assert tts.pause() is True
        assert tts.is_paused is True
        assert tts.resume() is True
        assert tts.is_paused is False
    finally:
        tts.shutdown()


def test_hindi_speech_localization_while_ui_remains_english(tmp_path) -> None:
    from visionmate.services.assistant_coordinator import AssistantCoordinator

    assert localize_for_speech("A chair is on your left, about 1.5 meters away.", "en-US") == (
        "A chair is on your left, about 1.5 meters away."
    )
    hi_chair = localize_for_speech("A chair is on your left, about 1.5 meters away.", "hi-IN")
    assert "कुर्सी" in hi_chair and "1.5" in hi_chair

    hi_lang = localize_for_speech("Language changed to Hindi.", "hi-IN")
    assert "हिन्दी" in hi_lang

    ui_messages: list[str] = []
    coord = AssistantCoordinator(data_dir=tmp_path, headless_tts=True)
    try:
        coord.on_assistant_message = ui_messages.append
        coord.settings_mgr.update(language="hi-IN")
        coord.apply_settings_to_subsystems()
        coord.speak("Language changed to Hindi.", SpeechPriority.HIGH, interrupt=True)
        coord.tts.wait_until_idle(timeout_s=1.0)
        assert ui_messages[-1] == "Language changed to Hindi."
        assert "हिन्दी" in coord.tts.spoken_history[-1]
    finally:
        coord.shutdown()


def test_hindi_voice_commands_open_camera_modules_and_find_objects(tmp_path, sample_bgr_frame) -> None:
    from visionmate.ai.object_detector import ObjectDetector
    from visionmate.ai.types import BoundingBox, Detection
    from visionmate.services.assistant_coordinator import AssistantCoordinator

    parser = IntentParser()
    assert parser.parse("मेरे सामने क्या है").intent == VoiceIntent.DESCRIBE_SCENE
    assert parser.parse("mere samne kya hai").intent == VoiceIntent.DESCRIBE_SCENE
    assert parser.parse("पढ़ें").intent == VoiceIntent.READ_TEXT
    assert parser.parse("padho").intent == VoiceIntent.READ_TEXT
    assert parser.parse("खोजें").intent == VoiceIntent.NAVIGATE_SCREEN
    assert parser.parse("खोजें").target_screen == "object_finder"

    find_hi = parser.parse("मेरी कुर्सी खोजें")
    assert find_hi.intent == VoiceIntent.FIND_OBJECT

    routed: list[str] = []
    mock_det = ObjectDetector(
        custom_infer_fn=lambda _f: [Detection("chair", 0.9, BoundingBox(0.1, 0.2, 0.35, 0.85))]
    )
    coord = AssistantCoordinator(data_dir=tmp_path, headless_tts=True, custom_detector=mock_det)
    try:
        coord.on_screen_change_requested = routed.append
        coord.settings_mgr.update(language="hi-IN")
        coord.apply_settings_to_subsystems()

        # Simulate Hindi search with camera frame
        parsed, _reply = coord.handle_voice_command("मेरी कुर्सी खोजें", frame=sample_bgr_frame)
        assert parsed.intent == VoiceIntent.FIND_OBJECT
        coord.tts.wait_until_idle(timeout_s=1.0)
        assert "कुर्सी" in coord.tts.spoken_history[-1]

        # Simulate "मेरे सामने क्या है" without pre-supplied frame -> routes to live_detection
        routed.clear()
        coord.camera.push_external_frame(sample_bgr_frame)
        coord.camera._running = True
        coord.camera._paused = False
        coord.camera._frame_count = 10
        parsed_front, _reply_front = coord.handle_voice_command("मेरे सामने क्या है")
        assert parsed_front.intent == VoiceIntent.DESCRIBE_SCENE
        assert "live_detection" in routed
    finally:
        coord.shutdown()


def test_tts_deduplicates_rapid_repeats_and_blocks_echo(tmp_path) -> None:
    from visionmate.services.assistant_coordinator import AssistantCoordinator

    coord = AssistantCoordinator(data_dir=tmp_path, headless_tts=True)
    try:
        coord.settings_mgr.update(language="hi-IN")
        coord.apply_settings_to_subsystems()
        coord.speak("Path ahead looks clear.", SpeechPriority.HIGH, interrupt=True)
        coord.speak("Path ahead looks clear.", SpeechPriority.HIGH, interrupt=False)
        coord.tts.wait_until_idle(timeout_s=1.0)
        assert len(coord.tts.spoken_history) == 1
        assert coord.tts.is_in_echo_cooldown(0.55) is True
    finally:
        coord.shutdown()


def test_voice_first_bottle_search_guest_and_camera_orientation(tmp_path, sample_bgr_frame) -> None:
    from visionmate.ai.object_detector import ObjectDetector
    from visionmate.ai.types import BoundingBox, Detection
    from visionmate.services.assistant_coordinator import AssistantCoordinator

    parser = IntentParser()
    assert parser.parse("mera bottle khojo").intent == VoiceIntent.FIND_OBJECT
    assert parser.parse("मेरा बॉटल खोजो").intent == VoiceIntent.FIND_OBJECT
    assert parser.parse("guest").intent == VoiceIntent.GUEST_LOGIN
    assert parser.parse("switch to hindi").intent == VoiceIntent.LANGUAGE_SWITCH

    routed: list[str] = []
    mock_det = ObjectDetector(
        custom_infer_fn=lambda _f: [Detection("bottle", 0.91, BoundingBox(0.7, 0.3, 0.85, 0.7))]
    )
    coord = AssistantCoordinator(data_dir=tmp_path, headless_tts=True, custom_detector=mock_det)
    try:
        coord.on_screen_change_requested = routed.append
        coord.camera.set_orientation(mirror_horizontal=True, rotation_deg=180)
        oriented = coord.camera._orient_frame(sample_bgr_frame)
        assert oriented.shape == sample_bgr_frame.shape

        p_guest, _ = coord.handle_voice_command("guest")
        assert p_guest.intent == VoiceIntent.GUEST_LOGIN
        assert coord.settings_mgr.settings.active_user == "Guest"
        assert "home" in routed

        p_bottle, reply = coord.handle_voice_command("mera bottle khojo", frame=sample_bgr_frame)
        assert p_bottle.intent == VoiceIntent.FIND_OBJECT
        assert "bottle" in reply.lower()

        routed.clear()
        coord.camera.push_external_frame(sample_bgr_frame)
        coord.camera._running = True
        coord.camera._paused = False
        coord.camera._frame_count = 20
        p_cur, _ = coord.handle_voice_command("currency scan")
        assert p_cur.intent == VoiceIntent.NAVIGATE_SCREEN
        assert p_cur.target_screen == "currency"
        assert "currency" in routed
        assert "live_detection" not in routed

        routed.clear()
        p_note, _ = coord.handle_voice_command("what note is this")
        assert p_note.intent == VoiceIntent.RECOGNIZE_CURRENCY
        assert "currency" in routed
        assert "live_detection" not in routed

        for back_cmd in ("back", "go back", "बैक", "बेक", "गो बैक", "वापस"):
            routed.clear()
            p_back, _ = coord.handle_voice_command(back_cmd)
            assert p_back.intent == VoiceIntent.NAVIGATE_SCREEN
            assert p_back.target_screen == "home"
            assert "home" in routed

        hindi_modules = {
            "नेविगेशन": "navigation",
            "नेवीगेशन खोलो": "navigation",
            "सेटिंग्स पर जाओ": "settings",
            "लाइव विजन": "live_detection",
            "ओसीआर चालू करो": "ocr",
            "करंसी स्कैन": "currency",
            "ऑब्जेक्ट फाइंडर": "object_finder",
            "वॉयस असिस्टेंट": "voice_assistant",
            "इमरजेंसी": "emergency",
        }
        for spoken_hi, expected_scr in hindi_modules.items():
            routed.clear()
            p_mod, _ = coord.handle_voice_command(spoken_hi)
            assert p_mod.intent == VoiceIntent.NAVIGATE_SCREEN
            assert p_mod.target_screen == expected_scr
            assert expected_scr in routed

        # Google hi-IN Devanagari transliterations of spoken English commands
        routed.clear()
        p_pf, _ = coord.handle_voice_command("पीपल एंड फेस")
        assert p_pf.target_screen == "people"
        assert "people" in routed

        routed.clear()
        p_front, _ = coord.handle_voice_command("व्हाट इस इन फ्रंट ऑफ़ में")
        assert p_front.intent == VoiceIntent.DESCRIBE_SCENE
        assert "live_detection" in routed

        routed.clear()
        p_sp, _ = coord.handle_voice_command("कैन पीपल")
        assert p_sp.intent == VoiceIntent.FACE_AWARENESS
        assert "people" in routed
    finally:
        coord.shutdown()
