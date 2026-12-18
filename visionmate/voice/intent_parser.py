"""Natural language intent parser for VisionMate voice commands and module opening."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum


class VoiceIntent(str, Enum):
    DESCRIBE_SCENE = "describe_scene"
    DETECT_OBSTACLES = "detect_obstacles"
    READ_TEXT = "read_text"
    PAUSE_READING = "pause_reading"
    RESUME_READING = "resume_reading"
    REPEAT_LAST = "repeat_last"
    FIND_OBJECT = "find_object"
    RECOGNIZE_CURRENCY = "recognize_currency"
    FACE_AWARENESS = "face_awareness"
    NAVIGATE = "navigate"
    EMERGENCY_SOS = "emergency_sos"
    CONFIRM_SOS = "confirm_sos"
    CANCEL_SOS = "cancel_sos"
    NAVIGATE_SCREEN = "navigate_screen"
    SETTINGS_ADJUST = "settings_adjust"
    SWITCH_CAMERA = "switch_camera"
    STOP_VOICE = "stop_voice"
    LOGOUT = "logout"
    GUEST_LOGIN = "guest_login"
    LANGUAGE_SWITCH = "language_switch"
    HELP = "help"
    UNKNOWN = "unknown"


@dataclass
class ParsedIntent:
    intent: VoiceIntent
    raw_text: str
    target_object: str = ""
    target_screen: str = ""
    setting_action: str = ""
    confidence: float = 1.0
    entities: dict[str, str] = field(default_factory=dict)


class IntentParser:
    """Rule-based + pattern NLP parser supporting commands & direct module-name opening."""

    _FIND_PATTERNS = (
        re.compile(r"(?:find|locate|search\s+for|look\s+for|where\s+is|where's)\s+(?:my|the|a|an)?\s*(.+)", re.I),
        re.compile(r"(.+?)\s+(?:खोजें|खोजो|खोजिए|ढूंढो|ढूंढें|ढूंढिए|ढूँढो|ढूँढें|khojo|khoje|dhundo|dhundho)(?:\s+करो|\s+करें)?$", re.I),
        re.compile(r"^(?:खोजें|खोजो|ढूंढो|ढूंढें|khojo|khoje|dhundo)\s+(.+)", re.I),
    )

    # Longest phrases checked first so specific module names match accurately
    _MODULE_ALIASES: tuple[tuple[str, str], ...] = (
        ("emergency assistance", "emergency"),
        ("emergency screen", "emergency"),
        ("sos screen", "emergency"),
        ("emergency", "emergency"),
        ("इमरजेंसी असिस्टेंस", "emergency"),
        ("इमरजेंसी", "emergency"),
        ("एमरजेंसी", "emergency"),
        ("live detection", "live_detection"),
        ("live vision", "live_detection"),
        ("object detection", "live_detection"),
        ("obstacle detection", "live_detection"),
        ("camera screen", "live_detection"),
        ("camera", "live_detection"),
        ("लाइव डिटेक्शन", "live_detection"),
        ("लाइव विज़न", "live_detection"),
        ("लाइव विजन", "live_detection"),
        ("ऑब्जेक्ट डिटेक्शन", "live_detection"),
        ("ऑब्सटेकल डिटेक्शन", "live_detection"),
        ("कैमरा", "live_detection"),
        ("ocr reading", "ocr"),
        ("ocr reader", "ocr"),
        ("text reader", "ocr"),
        ("document reader", "ocr"),
        ("read text screen", "ocr"),
        ("ocr", "ocr"),
        ("ओसीआर", "ocr"),
        ("रीड टेक्स्ट", "ocr"),
        ("टेक्स्ट रीडर", "ocr"),
        ("डॉक्यूमेंट रीडर", "ocr"),
        ("voice assistant", "voice_assistant"),
        ("voice mode", "voice_assistant"),
        ("assistant", "voice_assistant"),
        ("वॉइस असिस्टेंट", "voice_assistant"),
        ("वॉयस असिस्टेंट", "voice_assistant"),
        ("असिस्टेंट", "voice_assistant"),
        ("object finder", "object_finder"),
        ("object search", "object_finder"),
        ("find object", "object_finder"),
        ("ऑब्जेक्ट फाइंडर", "object_finder"),
        ("ऑब्जेक्ट फ़ाइंडर", "object_finder"),
        ("फाइंड ऑब्जेक्ट", "object_finder"),
        ("smart navigation", "navigation"),
        ("navigation assistance", "navigation"),
        ("navigation", "navigation"),
        ("स्मार्ट नेविगेशन", "navigation"),
        ("नेविगेशन", "navigation"),
        ("नेवीगेशन", "navigation"),
        ("currency recognition", "currency"),
        ("currency scan", "currency"),
        ("currency screen", "currency"),
        ("करेंसी स्कैन", "currency"),
        ("करंसी स्कैन", "currency"),
        ("करेंसी", "currency"),
        ("करंसी", "currency"),
        ("people and faces", "people"),
        ("people & faces", "people"),
        ("people screen", "people"),
        ("face detection", "people"),
        ("face awareness", "people"),
        ("people", "people"),
        ("faces", "people"),
        ("पीपल", "people"),
        ("चेहरा", "people"),
        ("लोग", "people"),
        ("home dashboard", "home"),
        ("dashboard", "home"),
        ("main menu", "home"),
        ("back home", "home"),
        ("go back", "home"),
        ("back", "home"),
        ("wapas", "home"),
        ("waapas", "home"),
        ("गो बैक", "home"),
        ("बैक", "home"),
        ("बेक", "home"),
        ("वापस", "home"),
        ("पीछे", "home"),
        ("होम डैशबोर्ड", "home"),
        ("डैशबोर्ड", "home"),
        ("होम", "home"),
        ("home", "home"),
        ("accessibility settings", "settings"),
        ("settings", "settings"),
        ("setting", "settings"),
        ("सेटिंग्स", "settings"),
        ("सेटिंग", "settings"),
        ("onboarding", "onboarding"),
        ("welcome tour", "onboarding"),
        ("tutorial", "onboarding"),
        ("ऑनबोर्डिंग", "onboarding"),
        ("login", "login"),
        ("sign in", "login"),
        ("लॉगिन", "login"),
        ("लॉग इन", "login"),
        ("साइन इन", "login"),
        ("splash", "splash"),
    )

    _OPEN_PREFIXES = ("open ", "go to ", "show ", "launch ", "start ", "switch to ", "ओपन ", "खोलो ")
    _HINGLISH_OPEN_SUFFIXES = (
        " kholo", " khol", " open karo", " chalu karo", " dikhao",
        " खोलो", " खोलें", " ओपन करो", " चालू करो", " दिखाओ", " पर जाओ", " पे जाओ", " में जाओ",
    )

    def parse(self, text: str) -> ParsedIntent:
        cleaned = re.sub(r"\s+", " ", (text or "").strip())
        low = cleaned.lower().strip(" .!?।")
        if not low:
            return ParsedIntent(VoiceIntent.UNKNOWN, cleaned, confidence=0.0)

        # Strip optional leading "speak " / "स्पीक " if spoken inline
        for lead in ("speak ", "स्पीक ", "बोलो "):
            if low.startswith(lead) and len(low) > len(lead):
                low = low[len(lead):].strip()
                break

        # 1. Emergency SOS confirmation / cancellation / trigger
        if any(p in low for p in ("confirm sos", "confirm emergency", "yes send sos", "send emergency alert")):
            return ParsedIntent(VoiceIntent.CONFIRM_SOS, cleaned)
        if any(p in low for p in ("cancel sos", "cancel emergency", "false alarm", "stop sos")):
            return ParsedIntent(VoiceIntent.CANCEL_SOS, cleaned)

        if low in ("logout", "log out", "sign out", "लॉग आउट", "लॉगआउट"):
            return ParsedIntent(VoiceIntent.LOGOUT, cleaned)

        if low in ("guest", "guest mode", "continue as guest", "skip", "skip tour", "get started", "गेस्ट", "स्किप", "शुरू करो"):
            return ParsedIntent(VoiceIntent.GUEST_LOGIN, cleaned)

        if any(p in low for p in ("hindi mode", "switch to hindi", "speak in hindi", "language hindi", "हिन्दी", "हिंदी")):
            return ParsedIntent(VoiceIntent.LANGUAGE_SWITCH, cleaned, setting_action="hi-IN")
        if any(p in low for p in ("english mode", "switch to english", "speak in english", "language english", "अंग्रेजी", "अंग्रेज़ी")):
            return ParsedIntent(VoiceIntent.LANGUAGE_SWITCH, cleaned, setting_action="en-US")

        if low in (
            "back", "go back", "back home", "return home",
            "wapas", "waapas", "wapas jao", "piche", "peeche",
            "गो बैक", "बैक", "बेक", "बैक जाओ", "वापस", "वापस जाओ", "पीछे", "होम पर जाओ",
        ):
            return ParsedIntent(VoiceIntent.NAVIGATE_SCREEN, cleaned, target_screen="home")

        if any(p in low for p in ("front camera", "selfie camera", "फ्रंट कैमरा")):
            return ParsedIntent(VoiceIntent.SWITCH_CAMERA, cleaned, setting_action="front")
        if any(p in low for p in ("back camera", "rear camera", "बैक कैमरा")):
            return ParsedIntent(VoiceIntent.SWITCH_CAMERA, cleaned, setting_action="back")
        if any(p in low for p in ("switch camera", "flip camera", "change camera", "कैमरा बदलो", "कैमरा स्विच")):
            return ParsedIntent(VoiceIntent.SWITCH_CAMERA, cleaned, setting_action="toggle")

        # Explicit module-open phrasing (e.g., "open settings", "ocr kholo", or exact module name)
        matched_screen = self._match_module_screen(low)
        if matched_screen:
            return ParsedIntent(VoiceIntent.NAVIGATE_SCREEN, cleaned, target_screen=matched_screen)

        if any(p in low for p in ("emergency", "sos", "help me", "call for help", "i need help")):
            return ParsedIntent(VoiceIntent.EMERGENCY_SOS, cleaned)

        # 2. Repeat / Pause / Resume
        if any(p in low for p in ("repeat", "say again", "say that again", "last instruction")):
            return ParsedIntent(VoiceIntent.REPEAT_LAST, cleaned)
        if any(p in low for p in ("pause reading", "pause audio", "pause speech", "stop reading")):
            return ParsedIntent(VoiceIntent.PAUSE_READING, cleaned)
        if any(p in low for p in ("resume reading", "continue reading", "resume audio", "keep reading")):
            return ParsedIntent(VoiceIntent.RESUME_READING, cleaned)
        if low in (
            "stop",
            "stop voice",
            "stop assistant",
            "stop listening",
            "stop command",
            "disable",
            "disable voice",
            "disable assistant",
            "band karo",
            "voice band karo",
            "close voice",
            "स्टॉप",
            "रोको",
            "रुको",
            "बंद करो",
            "रुक जाओ",
            "आवाज़ बंद करो",
        ):
            return ParsedIntent(VoiceIntent.STOP_VOICE, cleaned)

        # 3. OCR Reading (English + Hindi: पढ़ें / पढ़ो / padhe / padho)
        if any(
            p in low
            for p in (
                "read this text",
                "read this document",
                "read text",
                "read document",
                "read label",
                "read this",
                "scan text",
                "what does it say",
                "what is written",
                "पढ़ें",
                "पढ़ो",
                "पढें",
                "पढो",
                "पढ़िए",
                "टेक्स्ट पढ़ो",
                "लिखा हुआ पढ़ो",
                "दस्तावेज़ पढ़ो",
                "padhe",
                "padho",
                "padhiye",
                "ise padho",
            )
        ):
            return ParsedIntent(VoiceIntent.READ_TEXT, cleaned)

        # 4. Currency Recognition
        if any(
            p in low
            for p in (
                "currency", "money", "banknote", "what note", "how much cash", "which bill", "rupees", "dollars",
                "करेंसी", "नोट", "रुपये", "पैसे", "मुद्रा", "कितने का नोट",
            )
        ):
            return ParsedIntent(VoiceIntent.RECOGNIZE_CURRENCY, cleaned)

        # 5. Face & Person Awareness
        if any(
            p in low
            for p in (
                "who is",
                "who's there",
                "anybody",
                "anyone here",
                "people around",
                "people and faces",
                "face detection",
                "face awareness",
                "detect face",
                "how many people",
                "कौन है",
                "कितने लोग",
                "चेहरा",
                "लोग हैं",
            )
        ):
            return ParsedIntent(VoiceIntent.FACE_AWARENESS, cleaned)

        # 6. Object Search Mode ("Find my water bottle", "मेरी कुर्सी खोजें", or bare "खोजें"/"khoje")
        if low in ("खोजें", "खोजो", "खोजिए", "ढूंढो", "ढूंढें", "khoje", "khojo", "dhundo"):
            return ParsedIntent(VoiceIntent.NAVIGATE_SCREEN, cleaned, target_screen="object_finder")

        for pat in self._FIND_PATTERNS:
            m = pat.match(low)
            if m:
                target = m.group(1).strip(" ?.!।").strip()
                if target in ("door", "exit", "stairs", "way out", "दरवाज़ा", "दरवाजा", "सीढ़ियाँ", "रास्ता"):
                    return ParsedIntent(VoiceIntent.NAVIGATE, cleaned, target_object=target)
                return ParsedIntent(VoiceIntent.FIND_OBJECT, cleaned, target_object=target)

        # 7. Obstacle Detection
        if any(
            p in low
            for p in (
                "detect obstacle", "obstacles", "is path clear", "anything blocking", "watch out", "hazards",
                "बाधा", "रुकावट", "रास्ता साफ", "आगे कोई रुकावट",
            )
        ):
            return ParsedIntent(VoiceIntent.DETECT_OBSTACLES, cleaned)

        # 8. Scene / Front Description (English + Hindi: मेरे सामने क्या है / आगे क्या है)
        if any(
            p in low
            for p in (
                "what is in front of me",
                "what's in front of me",
                "describe my surroundings",
                "describe surroundings",
                "what do you see",
                "scan surroundings",
                "around me",
                "मेरे सामने क्या है",
                "सामने क्या है",
                "आगे क्या है",
                "आसपास क्या है",
                "आस-पास क्या है",
                "क्या दिख रहा है",
                "mere samne kya hai",
                "samne kya hai",
                "aage kya hai",
            )
        ):
            return ParsedIntent(VoiceIntent.DESCRIBE_SCENE, cleaned)

        # 9. Navigation Assistance
        if any(
            p in low
            for p in (
                "navigate", "navigation", "guide me", "where am i", "directions", "find pathway",
                "रास्ता बताओ", "मार्गदर्शन", "किधर जाऊं", "नेविगेट",
            )
        ):
            return ParsedIntent(VoiceIntent.NAVIGATE, cleaned)

        # 10. Settings adjustments
        if any(p in low for p in ("speak faster", "faster voice", "increase speed")):
            return ParsedIntent(VoiceIntent.SETTINGS_ADJUST, cleaned, setting_action="speech_faster")
        if any(p in low for p in ("speak slower", "slower voice", "decrease speed")):
            return ParsedIntent(VoiceIntent.SETTINGS_ADJUST, cleaned, setting_action="speech_slower")
        if "battery saver" in low:
            return ParsedIntent(VoiceIntent.SETTINGS_ADJUST, cleaned, setting_action="toggle_battery_saver")

        # 11. Help
        if any(p in low for p in ("help", "commands", "what can you do")):
            return ParsedIntent(VoiceIntent.HELP, cleaned)

        return ParsedIntent(VoiceIntent.UNKNOWN, cleaned, confidence=0.2)

    def _match_module_screen(self, low: str) -> str:
        """Match either explicit 'open <module>' / '<module> kholo' or standalone module name."""
        candidate = low
        has_open_verb = False

        for prefix in self._OPEN_PREFIXES:
            if candidate.startswith(prefix):
                candidate = candidate[len(prefix) :].strip()
                has_open_verb = True
                break

        for suffix in self._HINGLISH_OPEN_SUFFIXES:
            if candidate.endswith(suffix):
                candidate = candidate[: -len(suffix)].strip()
                has_open_verb = True
                break

        candidate = re.sub(r"^(?:the|my)\s+", "", candidate)
        candidate = re.sub(r"\s+(?:module|screen|page)$", "", candidate).strip()

        for alias, screen in self._MODULE_ALIASES:
            if candidate == alias or (has_open_verb and alias in candidate):
                return screen

        # Also catch "read text" specifically when prefixed with open/kholo ("open read text")
        if has_open_verb and "read text" in candidate:
            return "ocr"

        return ""
