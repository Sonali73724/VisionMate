"""Speech localization layer: keeps UI text in English while speaking Hindi when selected."""

from __future__ import annotations

import re

_OBJECT_HI: dict[str, str] = {
    "person": "व्यक्ति",
    "bicycle": "साइकिल",
    "car": "गाड़ी",
    "motorcycle": "मोटरसाइकिल",
    "bus": "बस",
    "train": "ट्रेन",
    "truck": "ट्रक",
    "traffic light": "ट्रैफ़िक लाइट",
    "stop sign": "स्टॉप साइन",
    "bench": "बेंच",
    "dog": "कुत्ता",
    "cat": "बिल्ली",
    "backpack": "बैग",
    "umbrella": "छाता",
    "handbag": "हैंडबैग",
    "suitcase": "सूटकेस",
    "bottle": "बोतल",
    "water bottle": "पानी की बोतल",
    "cup": "कप",
    "bowl": "कटोरी",
    "chair": "कुर्सी",
    "couch": "सोफ़ा",
    "bed": "बिस्तर",
    "dining table": "मेज़",
    "tv": "टीवी",
    "laptop": "लैपटॉप",
    "mouse": "माउस",
    "keyboard": "कीबोर्ड",
    "cell phone": "मोबाइल फ़ोन",
    "phone": "फ़ोन",
    "book": "किताब",
    "clock": "घड़ी",
    "refrigerator": "फ़्रिज",
    "door": "दरवाज़ा",
    "stairs": "सीढ़ियाँ",
    "wall or flat obstacle": "दीवार या समतल रुकावट",
    "stairs or uneven surface": "सीढ़ियाँ या ऊबड़-खाबड़ सतह",
}

_DIR_HI: dict[str, str] = {
    "left": "बायीं ओर",
    "right": "दायीं ओर",
    "center": "सामने",
    "in front of you": "आपके सामने",
    "on your left": "आपकी बायीं ओर",
    "on your right": "आपकी दायीं ओर",
    "on your center": "आपके सामने",
    "ahead": "आगे",
}

_EXACT_HI: dict[str, str] = {
    "Voice Assistant enabled. You can speak now.": "वॉइस असिस्टेंट चालू हो गया है। अब आप बोल सकते हैं।",
    "Voice Assistant enabled. You can speak.": "वॉइस असिस्टेंट चालू है। आप बोल सकते हैं।",
    "Voice Assistant disabled. Say Hey Vision or Speak to enable again.": "वॉइस असिस्टेंट बंद हो गया है। दोबारा चालू करने के लिए हे विज़न या स्पीक बोलें।",
    "Language changed to Hindi.": "भाषा हिन्दी में बदल दी गई है।",
    "Language changed to English (US).": "भाषा अंग्रेज़ी में बदल दी गई है।",
    "Language changed to English (IN).": "भाषा भारतीय अंग्रेज़ी में बदल दी गई है।",
    "Path ahead looks clear.": "आगे का रास्ता साफ़ लग रहा है।",
    "Path ahead appears clear.": "आगे का रास्ता साफ़ दिख रहा है।",
    "No specific objects clearly identified in front of you right now.": "अभी आपके सामने कोई विशेष वस्तु स्पष्ट रूप से नहीं दिखी।",
    "No people detected in front of the camera.": "कैमरे के सामने कोई व्यक्ति नहीं दिखा।",
    "Checking people around you.": "आस-पास लोगों की जाँच हो रही है।",
    "Scanning currency note. Hold steady.": "नोट की जाँच हो रही है। कृपया नोट को स्थिर रखें।",
    "I am not certain about this currency note. Please hold the note flat in good lighting and scan again.": "इस नोट की पहचान पक्की नहीं है। कृपया अच्छी रोशनी में नोट को सीधा रखकर फिर से स्कैन करें।",
    "Lighting is too dark to verify currency. Move to brighter light and scan again.": "रोशनी बहुत कम है। कृपया उजाले में जाकर फिर से स्कैन करें।",
    "Camera is not active yet. Starting camera or please allow camera access.": "कैमरा अभी चालू नहीं है। कैमरा चालू किया जा रहा है।",
    "Camera frame unavailable. Cannot check obstacles.": "कैमरा फ़्रेम उपलब्ध नहीं है। बाधाओं की जाँच नहीं हो सकी।",
    "Camera frame unavailable.": "कैमरा फ़्रेम उपलब्ध नहीं है।",
    "No clear text detected. Hold the camera steady about 25 centimeters away with good lighting.": "कोई स्पष्ट टेक्स्ट नहीं मिला। कृपया अच्छी रोशनी में कैमरे को लगभग 25 सेंटीमीटर दूर स्थिर रखें।",
    "Please tell me which object you want to find, such as bottle, chair, or phone.": "कृपया बताएं कि आप कौन-सी वस्तु खोजना चाहते हैं, जैसे बोतल, कुर्सी या फ़ोन।",
    "There is no previous instruction to repeat.": "दोहराने के लिए कोई पिछला निर्देश उपलब्ध नहीं है।",
    "Listening.": "सुन रही हूँ।",
    "Speak now.": "अब बोलिए।",
    "Reading paused.": "पढ़ना रोक दिया गया है।",
    "Resuming reading.": "फिर से पढ़ना शुरू किया जा रहा है।",
    "Returning to home screen.": "होम स्क्रीन पर वापस जा रहे हैं।",
    "You have been logged out.": "आप लॉग आउट हो गए हैं।",
    "Speaking faster now.": "अब तेज़ गति से बोला जाएगा।",
    "Speaking slower now.": "अब धीमी गति से बोला जाएगा।",
    "Settings reset to defaults.": "सेटिंग्स डिफ़ॉल्ट पर रीसेट कर दी गई हैं।",
    "All stored face data erased and face recognition consent revoked.": "सहेजा गया सारा चेहरा डेटा हटा दिया गया है।",
    "Home dashboard. Choose a feature card or tap Speak Command at the bottom.": "होम डैशबोर्ड। कोई विकल्प चुनें या हे विज़न बोलें।",
    "Live detection screen. Camera scanning objects and obstacles ahead.": "लाइव डिटेक्शन स्क्रीन। कैमरा आगे की वस्तुओं और बाधाओं को देख रहा है।",
    "Text reading screen. Point the camera at a document or label and tap Scan and Read.": "टेक्स्ट रीडिंग स्क्रीन। कैमरे को दस्तावेज़ या लेबल पर रखें।",
    "Voice assistant screen. Tap Speak Command or choose a quick command.": "वॉइस असिस्टेंट स्क्रीन। बोलकर कमांड दें या नीचे से विकल्प चुनें।",
    "Object finder screen. Enter or pick an object to search for.": "ऑब्जेक्ट फ़ाइंडर स्क्रीन। खोजने के लिए कोई वस्तु चुनें।",
    "Currency scan screen. Hold the note flat in good lighting and tap Scan Note.": "करेंसी स्कैन स्क्रीन। नोट को अच्छी रोशनी में सीधा रखें।",
    "Settings screen. Adjust speech speed, language, volume, vibration, privacy, or logout.": "सेटिंग्स स्क्रीन। आवाज़ की गति, भाषा, वॉल्यूम और अन्य विकल्प बदलें।",
    "Emergency SOS screen. Location alerts are only sent after your explicit confirmation.": "इमरजेंसी एसओएस स्क्रीन। आपकी पुष्टि के बाद ही लोकेशन अलर्ट भेजा जाएगा।",
    "Emergency SOS cancelled. No alerts were sent.": "इमरजेंसी एसओएस रद्द कर दिया गया है। कोई अलर्ट नहीं भेजा गया।",
    "Signed in with accessible Guest Mode.": "गेस्ट मोड में साइन इन हो गया है।",
}


def _tr_obj(label: str) -> str:
    return _OBJECT_HI.get(label.strip().lower(), label.strip())


def _tr_dir(d: str) -> str:
    return _DIR_HI.get(d.strip().lower(), d.strip())


def localize_for_speech(text: str, language: str) -> str:
    """Return Hindi spoken phrasing when language starts with 'hi', keeping English unchanged."""
    cleaned = (text or "").strip()
    if not cleaned or not (language or "").lower().startswith("hi"):
        return cleaned

    if cleaned in _EXACT_HI:
        return _EXACT_HI[cleaned]

    # Split compound multi-sentence summaries and localize sentence by sentence
    if ". " in cleaned and not cleaned.startswith("Opening "):
        parts = [p.strip() + ("." if not p.strip().endswith((".", "!", "?")) else "") for p in cleaned.split(". ") if p.strip()]
        if len(parts) > 1:
            return " ".join(localize_for_speech(p, language) for p in parts)

    # Pattern 1: "A/An <obj> is <pos>, about <dist> meters away."
    m = re.match(
        r"^(?:A|An)\s+(.+?)\s+is\s+(in front of you|on your left|on your right)(?:,\s+about\s+([0-9.]+)\s+meters?\s+away)?\.?$",
        cleaned,
        re.I,
    )
    if m:
        obj_hi = _tr_obj(m.group(1))
        pos_hi = _tr_dir(m.group(2))
        dist = m.group(3)
        if dist:
            return f"{pos_hi} एक {obj_hi} है, लगभग {dist} मीटर दूर।"
        return f"{pos_hi} एक {obj_hi} है।"

    # Pattern 2: "Found <obj> on your <dir>." / "Found <obj> straight ahead."
    m = re.match(r"^Found\s+(.+?)\s+(?:on your\s+(left|right|center)|(straight ahead))\.?$", cleaned, re.I)
    if m:
        obj_hi = _tr_obj(m.group(1))
        pos = "सीधे आगे" if m.group(3) else _tr_dir(m.group(2))
        return f"{pos} {obj_hi} मिला है।"

    m = re.match(r"^Turn slightly to your (left|right)\.?$", cleaned, re.I)
    if m:
        return f"थोड़ा {_tr_dir(m.group(1))} मुड़ें।"

    m = re.match(r"^It is about ([0-9.]+) meters? away\.?$", cleaned, re.I)
    if m:
        return f"यह लगभग {m.group(1)} मीटर दूर है।"

    if cleaned == "It is within arm's reach.":
        return "यह आपके हाथ की पहुँच में है।"

    # Pattern 3: Scanning for <obj>
    m = re.match(r"^Scanning for (.+?)\. Not visible yet; slowly pan your phone left or right\.?$", cleaned, re.I)
    if m:
        return f"{_tr_obj(m.group(1))} खोजा जा रहा है। अभी नहीं दिखा, कृपया फ़ोन को धीरे-धीरे बाएँ या दाएँ घुमाएँ।"

    # Pattern 4: Obstacle warning / caution
    m = re.match(
        r"^(Warning!|Caution\.)\s+(.+?)\s+(ahead|on your left|on your right),\s+([0-9.]+)\s+meters?\s+away\.?$",
        cleaned,
        re.I,
    )
    if m:
        prefix = "सावधान!" if "warn" in m.group(1).lower() else "ध्यान दें।"
        obj_hi = _tr_obj(m.group(2))
        pos_hi = _tr_dir(m.group(3))
        return f"{prefix} {pos_hi} {obj_hi} है, {m.group(4)} मीटर दूर।"

    if cleaned == "Move slightly to your right.":
        return "थोड़ा दायीं ओर हटें।"
    if cleaned == "Move slightly to your left.":
        return "थोड़ा बायीं ओर हटें।"
    if cleaned == "Keep slightly to your right.":
        return "थोड़ा दायीं ओर चलें।"
    if cleaned == "Keep slightly to your left.":
        return "थोड़ा बायीं ओर चलें।"
    if cleaned == "Stop and check carefully before stepping forward.":
        return "रुकें और आगे बढ़ने से पहले ध्यान से जाँच करें।"

    # Pattern 5: Face / Person counts
    m = re.match(r"^(\d+)\s+(person|people)\s+detected\.?$", cleaned, re.I)
    if m:
        cnt = m.group(1)
        noun = "व्यक्ति दिखा" if cnt == "1" else "लोग दिखे"
        return f"{cnt} {noun}।"

    m = re.match(r"^Person\s+(\d+)\s+is\s+(in front of you|on your left|on your right),\s+about\s+([0-9.]+)\s+meters?\s+away\.?$", cleaned, re.I)
    if m:
        return f"व्यक्ति {m.group(1)} {_tr_dir(m.group(2))} है, लगभग {m.group(3)} मीटर दूर।"

    # Pattern 6: Screen opening
    m = re.match(r"^Opening (.+?) screen\.?$", cleaned, re.I)
    if m:
        return f"{m.group(1)} स्क्रीन खोली जा रही है।"

    # Pattern 7: Language / Currency / Speed confirmations
    m = re.match(r"^Language changed to (.+?)\.?$", cleaned, re.I)
    if m:
        return f"भाषा {m.group(1)} में बदल दी गई है।"

    m = re.match(r"^Preferred currency set to ([A-Z]+)\.?$", cleaned, re.I)
    if m:
        return f"पसंदीदा मुद्रा {m.group(1)} सेट कर दी गई है।"

    m = re.match(r"^Detected (\S+) ([A-Z]+) note.*", cleaned, re.I)
    if m:
        return f"यह {m.group(1)} {m.group(2)} का नोट है।"

    # Pattern 8: Personalized welcome greeting
    m = re.match(r"^Welcome\s+(.+?)\s+to\s+VisionMate\.\s+Tap to continue\.?$", cleaned, re.I)
    if m:
        return f"स्वागत है {m.group(1)}। विज़न मेट में आगे बढ़ने के लिए टैप टू कंटिन्यू पर टैप करें।"

    return cleaned
