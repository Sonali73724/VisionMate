"""All 11 accessible screens for VisionMate."""

from visionmate.ui.screens.splash_screen import SplashScreen
from visionmate.ui.screens.onboarding_screen import OnboardingScreen
from visionmate.ui.screens.login_screen import LoginScreen
from visionmate.ui.screens.home_screen import HomeDashboardScreen
from visionmate.ui.screens.live_detection_screen import LiveDetectionScreen
from visionmate.ui.screens.ocr_screen import OCRReadingScreen
from visionmate.ui.screens.voice_assistant_screen import VoiceAssistantScreen
from visionmate.ui.screens.object_finder_screen import ObjectFinderScreen
from visionmate.ui.screens.navigation_screen import NavigationScreen
from visionmate.ui.screens.currency_screen import CurrencyScanScreen
from visionmate.ui.screens.people_screen import PeopleFacesScreen
from visionmate.ui.screens.emergency_screen import EmergencyScreen
from visionmate.ui.screens.settings_screen import SettingsScreen

__all__ = [
    "SplashScreen",
    "OnboardingScreen",
    "LoginScreen",
    "HomeDashboardScreen",
    "LiveDetectionScreen",
    "OCRReadingScreen",
    "VoiceAssistantScreen",
    "ObjectFinderScreen",
    "NavigationScreen",
    "CurrencyScanScreen",
    "PeopleFacesScreen",
    "EmergencyScreen",
    "SettingsScreen",
]
