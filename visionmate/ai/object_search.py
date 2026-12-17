"""Object search mode: resolves natural-language queries and gives directional guidance."""

from __future__ import annotations

import re

from visionmate.ai.types import Detection, SearchGuidance
from visionmate.config.constants import COCO_CLASSES, OBJECT_SYNONYMS


class ObjectSearchEngine:
    """Finds user-requested objects and produces directional voice guidance."""

    _STOP_WORDS = frozenset({
        "my", "the", "a", "an", "find", "locate", "search", "for", "where", "is",
        "मेरा", "मेरी", "मेरे", "एक", "को", "का", "की", "के", "है", "कहाँ", "कहां",
        "खोजो", "खोजें", "खोजिए", "ढूंढो", "ढूंढें", "ढूंढिए", "ढूँढो", "ढूँढें",
        "meri", "mera", "mere", "khojo", "khoje", "dhundo", "dhundho", "kahan", "hai",
    })

    def resolve_target(self, query: str) -> str:
        """Map natural-language object requests (English or Hindi) to detector labels."""
        cleaned = re.sub(r"[^\w\s\u0900-\u097F]", " ", query.lower()).strip()
        words = [w for w in cleaned.split() if w not in self._STOP_WORDS]
        phrase = " ".join(words).strip()
        if not phrase:
            return ""

        if phrase in OBJECT_SYNONYMS:
            return OBJECT_SYNONYMS[phrase]
        if phrase in COCO_CLASSES:
            return phrase

        for syn, target in OBJECT_SYNONYMS.items():
            if syn in phrase:
                return target

        for cls_name in COCO_CLASSES:
            if cls_name in phrase or phrase in cls_name:
                return cls_name

        return phrase

    def search(self, query: str, detections: list[Detection]) -> SearchGuidance:
        """Find the best matching detection and produce step-by-step guidance."""
        resolved = self.resolve_target(query)
        if not resolved:
            return SearchGuidance(
                requested_query=query,
                resolved_label="",
                found=False,
                detection=None,
                spoken_guidance="Please tell me which object you want to find, such as bottle, chair, or phone.",
            )

        matches = [
            d for d in detections
            if d.label.lower() == resolved or resolved in d.label.lower()
        ]
        if not matches:
            return SearchGuidance(
                requested_query=query,
                resolved_label=resolved,
                found=False,
                detection=None,
                spoken_guidance=f"Scanning for {resolved}. Not visible yet; slowly pan your phone left or right.",
            )

        best = min(matches, key=lambda d: (d.distance_m, -d.confidence))
        if best.direction == "left":
            turn = "Turn slightly to your left"
        elif best.direction == "right":
            turn = "Turn slightly to your right"
        else:
            turn = "Keep walking straight ahead"

        if best.distance_m <= 0.8:
            reach = "It is within arm's reach."
        else:
            reach = f"It is about {best.distance_m:.1f} meters away."

        guidance = f"Found {best.label} on your {best.direction}. {turn}. {reach}"
        if best.direction == "center":
            guidance = f"Found {best.label} straight ahead. {reach}"

        return SearchGuidance(
            requested_query=query,
            resolved_label=resolved,
            found=True,
            detection=best,
            spoken_guidance=guidance,
        )
