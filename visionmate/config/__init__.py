"""Configuration package for VisionMate."""

from visionmate.config.constants import (
    APP_NAME,
    APP_TAGLINE,
    SAFETY_DISCLAIMER,
    HAZARD_CLASSES,
    NAVIGATION_LANDMARKS,
    OBJECT_SYNONYMS,
    KNOWN_OBJECT_HEIGHTS_M,
    SUPPORTED_CURRENCIES,
    SUPPORTED_LANGUAGES,
)
from visionmate.config.settings_manager import AppSettings, SettingsManager

__all__ = [
    "APP_NAME",
    "APP_TAGLINE",
    "SAFETY_DISCLAIMER",
    "HAZARD_CLASSES",
    "NAVIGATION_LANDMARKS",
    "OBJECT_SYNONYMS",
    "KNOWN_OBJECT_HEIGHTS_M",
    "SUPPORTED_CURRENCIES",
    "SUPPORTED_LANGUAGES",
    "AppSettings",
    "SettingsManager",
]
