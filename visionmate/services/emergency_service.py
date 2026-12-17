"""Emergency SOS service with trusted contacts and strict user authorization."""

from __future__ import annotations

import json
import logging
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Callable, Optional

from visionmate.core.platform_utils import is_android

logger = logging.getLogger(__name__)


@dataclass
class EmergencyContact:
    name: str
    phone: str
    relationship: str = "Trusted Contact"


@dataclass
class SOSDispatchResult:
    dispatched: bool
    authorized: bool
    recipients_notified: list[str]
    location: tuple[float, float] | None
    message: str


class EmergencyService:
    """Handles trusted emergency contacts, location lookup, and authorized SOS alerts.

    Safety policy: An SOS alert with user location is NEVER sent without explicit
    user authorization (confirm button or spoken 'Confirm SOS').
    """

    def __init__(
        self,
        contacts_path: Path | str,
        sms_sender: Optional[Callable[[str, str], bool]] = None,
        location_provider: Optional[Callable[[], tuple[float, float] | None]] = None,
    ) -> None:
        self.contacts_path = Path(contacts_path)
        self._sms_sender = sms_sender
        self._location_provider = location_provider
        self._contacts: list[EmergencyContact] = self._load_contacts()
        self._pending_authorization: bool = False
        self._pending_requested_at: float = 0.0
        self.dispatch_log: list[SOSDispatchResult] = []

    @property
    def is_pending_authorization(self) -> bool:
        # Expire pending SOS prompt after 45 seconds to avoid stale accidental confirmations
        if self._pending_authorization and (time.monotonic() - self._pending_requested_at > 45.0):
            self._pending_authorization = False
        return self._pending_authorization

    def _load_contacts(self) -> list[EmergencyContact]:
        if not self.contacts_path.exists():
            return []
        try:
            raw = json.loads(self.contacts_path.read_text(encoding="utf-8"))
            return [EmergencyContact(**item) for item in raw if isinstance(item, dict)]
        except Exception:
            return []

    def _save_contacts(self) -> None:
        self.contacts_path.parent.mkdir(parents=True, exist_ok=True)
        self.contacts_path.write_text(
            json.dumps([asdict(c) for c in self._contacts], indent=2),
            encoding="utf-8",
        )

    def list_contacts(self) -> list[EmergencyContact]:
        return list(self._contacts)

    def add_contact(self, name: str, phone: str, relationship: str = "Trusted Contact") -> tuple[bool, str]:
        clean_name = name.strip()
        clean_phone = "".join(ch for ch in phone.strip() if ch.isdigit() or ch == "+")
        if not clean_name or len(clean_phone) < 5:
            return False, "Please provide a valid contact name and phone number."
        self._contacts = [c for c in self._contacts if c.phone != clean_phone]
        self._contacts.append(EmergencyContact(clean_name, clean_phone, relationship.strip() or "Trusted Contact"))
        self._save_contacts()
        return True, f"Added {clean_name} as a trusted emergency contact."

    def remove_contact(self, phone: str) -> bool:
        before = len(self._contacts)
        self._contacts = [c for c in self._contacts if c.phone != phone]
        if len(self._contacts) != before:
            self._save_contacts()
            return True
        return False

    def request_sos(self) -> str:
        """Stage SOS and require explicit confirmation before dispatching location/messages."""
        if not self._contacts:
            return (
                "No trusted emergency contacts configured yet. "
                "Please add an emergency contact in the Emergency screen first."
            )
        self._pending_authorization = True
        self._pending_requested_at = time.monotonic()
        return (
            "Emergency SOS requested. For your safety, say Confirm SOS or tap Confirm Send SOS "
            "to share your location with your trusted contacts. Say Cancel SOS to abort."
        )

    def cancel_sos(self) -> str:
        self._pending_authorization = False
        return "Emergency SOS cancelled. No alerts were sent."

    def get_current_location(self) -> tuple[float, float] | None:
        if self._location_provider is not None:
            return self._location_provider()

        if is_android():
            try:
                from jnius import autoclass  # type: ignore

                PythonActivity = autoclass("org.kivy.android.PythonActivity")
                Context = autoclass("android.content.Context")
                LocationManager = autoclass("android.location.LocationManager")
                lm = PythonActivity.mActivity.getSystemService(Context.LOCATION_SERVICE)
                for provider in (LocationManager.GPS_PROVIDER, LocationManager.NETWORK_PROVIDER):
                    loc = lm.getLastKnownLocation(provider)
                    if loc is not None:
                        return (round(float(loc.getLatitude()), 6), round(float(loc.getLongitude()), 6))
            except Exception as exc:
                logger.debug("Android LocationManager lookup failed: %s", exc)

        return None

    def confirm_and_send_sos(self, user_authorized: bool, share_location: bool = True) -> SOSDispatchResult:
        """Send emergency SMS only when explicitly authorized by the user."""
        if not user_authorized:
            return SOSDispatchResult(
                dispatched=False,
                authorized=False,
                recipients_notified=[],
                location=None,
                message="SOS blocked: explicit user authorization is required before sending location alerts.",
            )

        self._pending_authorization = False
        if not self._contacts:
            return SOSDispatchResult(
                dispatched=False,
                authorized=True,
                recipients_notified=[],
                location=None,
                message="No emergency contacts configured. Unable to send alert.",
            )

        coords = self.get_current_location() if share_location else None
        loc_text = (
            f"Location: https://maps.google.com/?q={coords[0]},{coords[1]}"
            if coords
            else "Location unavailable (GPS permission or signal offline)."
        )
        alert_body = f"VISIONMATE EMERGENCY SOS: I need immediate assistance. {loc_text}"

        notified: list[str] = []
        for contact in self._contacts:
            if self._send_sms(contact.phone, alert_body):
                notified.append(f"{contact.name} ({contact.phone})")

        if notified:
            summary = f"SOS alert sent to {', '.join(notified)}."
        else:
            summary = (
                "Prepared SOS alert for your contacts, but SMS sending requires an active mobile cellular network "
                "or SMS permission on Android."
            )

        result = SOSDispatchResult(
            dispatched=bool(notified),
            authorized=True,
            recipients_notified=notified,
            location=coords,
            message=summary,
        )
        self.dispatch_log.append(result)
        return result

    def _send_sms(self, phone: str, message: str) -> bool:
        if self._sms_sender is not None:
            return bool(self._sms_sender(phone, message))

        if is_android():
            try:
                from plyer import sms  # type: ignore

                sms.send(recipient=phone, message=message)
                return True
            except Exception as exc:
                logger.debug("Plyer SMS failed, trying Android SmsManager: %s", exc)
            try:
                from jnius import autoclass  # type: ignore

                SmsManager = autoclass("android.telephony.SmsManager")
                mgr = SmsManager.getDefault()
                mgr.sendTextMessage(phone, None, message, None, None)
                return True
            except Exception as exc:
                logger.debug("Android SmsManager failed: %s", exc)
        return False
