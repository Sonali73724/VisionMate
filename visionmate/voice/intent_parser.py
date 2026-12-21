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


_DEVA_CONSONANTS: dict[str, str] = {
    "क": "k", "ख": "kh", "ग": "g", "घ": "gh", "ङ": "n",
    "च": "ch", "छ": "chh", "ज": "j", "झ": "jh", "ञ": "n",
    "ट": "t", "ठ": "th", "ड": "d", "ढ": "dh", "ण": "n",
    "त": "t", "थ": "th", "द": "d", "ध": "dh", "न": "n",
    "प": "p", "फ": "ph", "ब": "b", "भ": "bh", "म": "m",
    "य": "y", "र": "r", "ल": "l", "व": "v", "श": "sh",
    "ष": "sh", "स": "s", "ह": "h",
    "क़": "q", "ख़": "kh", "ग़": "gh", "ज़": "z", "ड़": "r", "ढ़": "rh", "फ़": "f",
}

_DEVA_VOWELS: dict[str, str] = {
    "अ": "a", "आ": "a", "इ": "i", "ई": "i", "उ": "u", "ऊ": "u",
    "ऋ": "ri", "ए": "e", "ऐ": "ai", "ओ": "o", "औ": "au", "ऑ": "o", "ऍ": "e",
}

_DEVA_MATRAS: dict[str, str] = {
    "ा": "a", "ि": "i", "ी": "i", "ु": "u", "ू": "u", "ृ": "ri",
    "े": "e", "ै": "ai", "ो": "o", "ौ": "au", "ॉ": "o", "ॅ": "e",
    "ं": "n", "ँ": "n", "ः": "h", "्": "", "़": "",
}

_PHONETIC_WORD_MAP: dict[str, str] = {
    "pipal": "people", "pepal": "people", "peopl": "people",
    "phes": "face", "fes": "face", "pheses": "faces", "feses": "faces", "fase": "face",
    "kain": "scan", "skain": "scan", "sken": "scan", "skan": "scan",
    "vhat": "what", "vat": "what", "wat": "what", "vhaat": "what",
    "ij": "is", "iz": "is", "in": "in",
    "phrant": "front", "frant": "front", "phrnt": "front", "frnt": "front",
    "oph": "of", "af": "of", "of": "of",
    "mi": "me", "men": "me", "mai": "my",
    "imarjensi": "emergency", "imarajensi": "emergency", "emarjensi": "emergency", "emarajensi": "emergency",
    "esoes": "sos", "so": "sos", "es": "sos",
    "nevigeshan": "navigation", "neviget": "navigate", "navigeshan": "navigation",
    "rid": "read", "dis": "this", "tekst": "text", "dokyument": "document",
    "karensi": "currency", "karansi": "currency",
    "obajekt": "object", "objekt": "object", "phaindar": "finder", "faindar": "finder",
    "phaind": "find", "faind": "find",
    "obstekal": "obstacle", "obstekals": "obstacles", "ditekt": "detect",
    "diskraib": "describe", "saraunding": "surroundings", "saraundings": "surroundings",
    "laiv": "live", "vijan": "vision", "ditection": "detection", "ditekshan": "detection",
    "vois": "voice", "voyas": "voice", "asistent": "assistant",
    "seting": "settings", "setings": "settings", "siting": "settings",
    "hom": "home", "baik": "back", "bek": "back",
    "end": "and", "aind": "and", "tu": "to", "opan": "open",
    "spik": "speak", "istop": "stop", "stap": "stop",
    "cheyar": "chair", "botal": "bottle", "vatar": "water", "kempra": "camera", "kaimra": "camera",
    "phrant": "front", "frant": "front",
}


def devanagari_to_phonetic(text: str) -> str:
    """Convert Devanagari-transliterated English phrases (from Google hi-IN STT) to normalized ASCII."""
    if not text or not any("\u0900" <= ch <= "\u097f" for ch in text):
        return text.lower()
    out: list[str] = []
    n = len(text)
    i = 0
    while i < n:
        ch = text[i]
        # Handle nukta two-char sequences (e.g. फ़, ज़)
        if i + 1 < n and text[i + 1] == "़" and (ch + "़") in _DEVA_CONSONANTS:
            cons = _DEVA_CONSONANTS[ch + "़"]
            i += 2
            nxt = text[i] if i < n else ""
            if nxt in _DEVA_MATRAS:
                out.append(cons + _DEVA_MATRAS[nxt])
                i += 1
            else:
                out.append(cons + ("a" if i < n and "\u0900" <= nxt <= "\u097f" else ""))
            continue
        if ch in _DEVA_CONSONANTS:
            cons = _DEVA_CONSONANTS[ch]
            i += 1
            nxt = text[i] if i < n else ""
            if nxt in _DEVA_MATRAS:
                out.append(cons + _DEVA_MATRAS[nxt])
                i += 1
            else:
                out.append(cons + ("a" if i < n and "\u0900" <= nxt <= "\u097f" else ""))
            continue
        if ch in _DEVA_VOWELS:
            out.append(_DEVA_VOWELS[ch])
            i += 1
            if i < n and text[i] in _DEVA_MATRAS:
                out.append(_DEVA_MATRAS[text[i]])
                i += 1
            continue
        if ch in _DEVA_MATRAS:
            out.append(_DEVA_MATRAS[ch])
            i += 1
            continue
        out.append(ch.lower())
        i += 1

    raw_ascii = re.sub(r"\s+", " ", "".join(out)).strip()
    mapped = [_PHONETIC_WORD_MAP.get(tok, tok) for tok in raw_ascii.split(" ") if tok]
    return " ".join(mapped)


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
        ("face", "people"),
        ("पीपल एंड फेसेस", "people"),
        ("पीपल एंड फेस", "people"),
        ("पीपल", "people"),
        ("फेसेस", "people"),
        ("फेस", "people"),
        ("चेहरा", "people"),
        ("लोग", "people"),
        ("home dashboard", "home"),
        ("tap to continue", "home"),
        ("continue to dashboard", "home"),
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

        parsed = self._parse_normalized(low, cleaned)
        if parsed.intent != VoiceIntent.UNKNOWN:
            return parsed

        # If Hindi STT returned Devanagari transliteration of an English command
        # (e.g. "पीपल एंड फेस", "व्हाट इस इन फ्रंट ऑफ़ में", "इमरजेंसी सो"), parse phonetically
        if any("\u0900" <= ch <= "\u097f" for ch in low):
            phonetic = devanagari_to_phonetic(low)
            if phonetic and phonetic != low:
                alt = self._parse_normalized(phonetic, cleaned)
                if alt.intent != VoiceIntent.UNKNOWN:
                    return alt

        return parsed

    def _parse_normalized(self, low: str, cleaned: str) -> ParsedIntent:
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

        # 5. Face & Person Awareness & Bare "scan" command
        if low in (
            "scan",
            "scan now",
            "start scan",
            "scan please",
            "scan karo",
            "scan kro",
            "स्कैन",
            "स्कैन करो",
            "स्कैन करें",
        ):
            return ParsedIntent(VoiceIntent.FACE_AWARENESS, cleaned, setting_action="context_scan")

        if any(
            p in low
            for p in (
                "scan people",
                "scan person",
                "scan faces",
                "scan face",
                "recognize people",
                "recognize faces",
                "check people",
                "tell name",
                "say name",
                "who is this",
                "naam bolo",
                "naam batao",
                "नाम बोलो",
                "नाम बताओ",
                "इसका नाम क्या है",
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
                "लोगों को स्कैन",
                "चेहरा स्कैन",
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
                "व्हाट इस इन फ्रंट ऑफ़ में",
                "व्हाट इज इन फ्रंट ऑफ मी",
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
