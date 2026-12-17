"""Application constants, safety policies, class mappings, and reference priors."""

from __future__ import annotations

APP_NAME = "VisionMate"
APP_TAGLINE = "Technology should make independence accessible to everyone."

SAFETY_DISCLAIMER = (
    "VisionMate is a supplementary assistive companion. Camera-based obstacle "
    "detection and navigation assistance do NOT replace a white cane, guide dog, "
    "or certified mobility equipment. Always stay alert to your surroundings."
)

# COCO 80-class labels (standard YOLOv8 / YOLOv5 order)
COCO_CLASSES: tuple[str, ...] = (
    "person", "bicycle", "car", "motorcycle", "airplane", "bus", "train", "truck",
    "boat", "traffic light", "fire hydrant", "stop sign", "parking meter", "bench",
    "bird", "cat", "dog", "horse", "sheep", "cow", "elephant", "bear", "zebra",
    "giraffe", "backpack", "umbrella", "handbag", "tie", "suitcase", "frisbee",
    "skis", "snowboard", "sports ball", "kite", "baseball bat", "baseball glove",
    "skateboard", "surfboard", "tennis racket", "bottle", "wine glass", "cup",
    "fork", "knife", "spoon", "bowl", "banana", "apple", "sandwich", "orange",
    "broccoli", "carrot", "hot dog", "pizza", "donut", "cake", "chair", "couch",
    "potted plant", "bed", "dining table", "toilet", "tv", "laptop", "mouse",
    "remote", "keyboard", "cell phone", "microwave", "oven", "toaster", "sink",
    "refrigerator", "book", "clock", "vase", "scissors", "teddy bear", "hair drier",
    "toothbrush",
)

# High-priority hazards for obstacle awareness
HAZARD_CLASSES: frozenset[str] = frozenset({
    "person", "bicycle", "car", "motorcycle", "bus", "train", "truck",
    "fire hydrant", "bench", "chair", "couch", "dining table", "bed",
    "potted plant", "suitcase", "stairs", "door", "wall", "pole", "curb",
})

# Landmarks relevant for indoor/outdoor navigation
NAVIGATION_LANDMARKS: frozenset[str] = frozenset({
    "door", "stairs", "chair", "bench", "traffic light", "stop sign",
    "car", "bus", "bicycle", "person", "dining table", "couch",
})

# Approximate real-world object heights (in meters) used for monocular distance estimation
KNOWN_OBJECT_HEIGHTS_M: dict[str, float] = {
    "person": 1.70,
    "car": 1.50,
    "bus": 3.00,
    "truck": 2.80,
    "bicycle": 1.05,
    "motorcycle": 1.15,
    "chair": 0.85,
    "couch": 0.85,
    "dining table": 0.75,
    "bed": 0.65,
    "bottle": 0.24,
    "cup": 0.12,
    "cell phone": 0.15,
    "laptop": 0.25,
    "book": 0.24,
    "backpack": 0.45,
    "handbag": 0.35,
    "suitcase": 0.65,
    "door": 2.05,
    "stairs": 1.20,
    "stop sign": 0.75,
    "traffic light": 0.90,
    "bench": 0.80,
    "dog": 0.55,
    "cat": 0.30,
    "tv": 0.60,
    "refrigerator": 1.75,
}

# Natural-language synonym mapping for Object Search Mode
OBJECT_SYNONYMS: dict[str, str] = {
    "water bottle": "bottle",
    "flask": "bottle",
    "drink": "bottle",
    "mug": "cup",
    "glass": "cup",
    "tea cup": "cup",
    "coffee cup": "cup",
    "sofa": "couch",
    "settee": "couch",
    "table": "dining table",
    "desk": "dining table",
    "phone": "cell phone",
    "smartphone": "cell phone",
    "mobile": "cell phone",
    "iphone": "cell phone",
    "android": "cell phone",
    "bag": "backpack",
    "purse": "handbag",
    "luggage": "suitcase",
    "spectacles": "glasses",
    "human": "person",
    "man": "person",
    "woman": "person",
    "people": "person",
    "bike": "bicycle",
    "motorbike": "motorcycle",
    "television": "tv",
    "monitor": "tv",
    "notebook": "book",
    "fridge": "refrigerator",
    "keys": "keys",
    "wallet": "wallet",
    "cane": "cane",
    "seat": "chair",
    "stool": "chair",
    # Hindi & Hinglish object names (including Google hi-IN transliterations)
    "कुर्सी": "chair",
    "चेयर": "chair",
    "kursi": "chair",
    "बोतल": "bottle",
    "बॉटल": "bottle",
    "बोटल": "bottle",
    "पानी की बोतल": "bottle",
    "botal": "bottle",
    "फ़ोन": "cell phone",
    "फोन": "cell phone",
    "मोबाइल": "cell phone",
    "मोबाइल फ़ोन": "cell phone",
    "कप": "cup",
    "गिलास": "cup",
    "ग्लास": "cup",
    "मेज़": "dining table",
    "मेज": "dining table",
    "टेबल": "dining table",
    "सोफ़ा": "couch",
    "सोफा": "couch",
    "किताब": "book",
    "पुस्तक": "book",
    "बुक": "book",
    "बैग": "backpack",
    "बस्ता": "backpack",
    "थैला": "backpack",
    "हैंडबैग": "handbag",
    "पर्स": "handbag",
    "बटुआ": "handbag",
    "वॉलेट": "handbag",
    "सूटकेस": "suitcase",
    "लैपटॉप": "laptop",
    "व्यक्ति": "person",
    "आदमी": "person",
    "इंसान": "person",
    "गाड़ी": "car",
    "कार": "car",
    "साइकिल": "bicycle",
    "दरवाज़ा": "door",
    "दरवाजा": "door",
    "सीढ़ियाँ": "stairs",
    "सीढ़ी": "stairs",
    "बिस्तर": "bed",
    "पलंग": "bed",
    "टीवी": "tv",
    "घड़ी": "clock",
    "चाबी": "keys",
    "चाबियाँ": "keys",
    "कीज़": "keys",
    "चश्मा": "glasses",
}

SUPPORTED_CURRENCIES: tuple[str, ...] = ("USD", "INR", "EUR", "GBP")

SUPPORTED_LANGUAGES: tuple[tuple[str, str], ...] = (
    ("English (US)", "en-US"),
    ("English (IN)", "en-IN"),
    ("Hindi", "hi-IN"),
)

PREDEFINED_WAKE_WORDS: tuple[str, ...] = (
    "hey vision",
    "visionmate",
    "vision mate",
    "speak",
    "हे विज़न",
    "हे विजन",
    "स्पीक",
    "बोलो",
)
