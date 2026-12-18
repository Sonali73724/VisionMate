"""Emergency SOS service with trusted contacts and strict user authorization."""

from __future__ import annotations

import json
import logging
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Callable, Optional

from visionmate.core.platform_utils import has_android_permission, is_android, run_on_android_ui_thread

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
    call_initiated: bool = False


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
        call_sender: Optional[Callable[[str], bool]] = None,
    ) -> None:
        self.contacts_path = Path(contacts_path)
        self._sms_sender = sms_sender
        self._location_provider = location_provider
        self._call_sender = call_sender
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
                for provider in (
                    LocationManager.GPS_PROVIDER,
                    LocationManager.NETWORK_PROVIDER,
                    LocationManager.PASSIVE_PROVIDER,
                ):
                    try:
                        loc = lm.getLastKnownLocation(provider)
                        if loc is not None:
                            return (round(float(loc.getLatitude()), 6), round(float(loc.getLongitude()), 6))
                    except Exception:
                        continue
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
        opened_composer = False
        for contact in self._contacts:
            if self._send_sms(contact.phone, alert_body):
                notified.append(f"{contact.name} ({contact.phone})")

        primary_contact = self._contacts[0]
        call_initiated = self._place_emergency_call(primary_contact.phone)
        called_recipient = f"{primary_contact.name} ({primary_contact.phone})"

        if not notified and not call_initiated and is_android():
            phones = ";".join(c.phone for c in self._contacts if c.phone)
            opened_composer = self._open_android_sms_composer(phones, alert_body)

        if notified and call_initiated:
            summary = f"Calling {called_recipient} and SOS alert sent to {', '.join(notified)}."
        elif call_initiated:
            summary = f"Calling trusted contact {called_recipient} now with your SOS alert."
        elif notified:
            summary = f"SOS alert sent to {', '.join(notified)}."
        elif opened_composer:
            summary = "Opened SMS app with your SOS alert and location. Tap Send to alert your contacts."
        else:
            summary = (
                "Prepared SOS alert for your contacts, but SMS sending requires an active mobile cellular network "
                "or SMS permission on Android."
            )

        recipients = list(notified)
        if not recipients and call_initiated:
            recipients = [called_recipient]
        elif not recipients and opened_composer:
            recipients = [c.name for c in self._contacts]

        result = SOSDispatchResult(
            dispatched=bool(notified) or call_initiated or opened_composer,
            authorized=True,
            recipients_notified=recipients,
            location=coords,
            message=summary,
            call_initiated=call_initiated,
        )
        self.dispatch_log.append(result)
        return result

    def _place_emergency_call(self, phone: str) -> bool:
        """Automatically call the saved emergency contact after explicit SOS confirmation."""
        if not phone:
            return False
        if self._call_sender is not None:
            return bool(self._call_sender(phone))

        if is_android():
            try:
                from jnius import autoclass  # type: ignore

                Intent = autoclass("android.content.Intent")
                Uri = autoclass("android.net.Uri")
                PythonActivity = autoclass("org.kivy.android.PythonActivity")
                activity = PythonActivity.mActivity
                if activity is None:
                    return False

                action = Intent.ACTION_CALL if has_android_permission("CALL_PHONE") else Intent.ACTION_DIAL

                def _start_call() -> None:
                    call_intent = Intent(action, Uri.parse(f"tel:{phone}"))
                    call_intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                    activity.startActivity(call_intent)

                run_on_android_ui_thread(_start_call, wait=True, timeout=4.0)
                return True
            except Exception as exc:
                logger.debug("Android emergency call failed: %s", exc)
        return False

    def _send_sms(self, phone: str, message: str) -> bool:
        if self._sms_sender is not None:
            return bool(self._sms_sender(phone, message))

        if is_android():
            try:
                from android.permissions import Permission, check_permission  # type: ignore

                if not check_permission(Permission.SEND_SMS):
                    logger.debug("SEND_SMS permission not granted; falling back to composer.")
                    return False
            except Exception:
                pass

            try:
                from jnius import autoclass  # type: ignore

                PythonActivity = autoclass("org.kivy.android.PythonActivity")
                BuildVersion = autoclass("android.os.Build$VERSION")
                SmsManager = autoclass("android.telephony.SmsManager")
                mgr = None
                if BuildVersion.SDK_INT >= 31 and PythonActivity.mActivity is not None:
                    try:
                        mgr = PythonActivity.mActivity.getSystemService(SmsManager)
                    except Exception:
                        mgr = None
                if mgr is None:
                    mgr = SmsManager.getDefault()

                if len(message) > 155:
                    parts = mgr.divideMessage(message)
                    mgr.sendMultipartTextMessage(phone, None, parts, None, None)
                else:
                    mgr.sendTextMessage(phone, None, message, None, None)
                return True
            except Exception as exc:
                logger.debug("Android SmsManager failed: %s", exc)
        return False

    @staticmethod
    def _open_android_sms_composer(phones: str, message: str) -> bool:
        """Fallback: open pre-filled Android SMS composer when direct SmsManager is blocked."""
        if not phones:
            return False
        try:
            from urllib.parse import quote
            from jnius import autoclass  # type: ignore

            Intent = autoclass("android.content.Intent")
            Uri = autoclass("android.net.Uri")
            PythonActivity = autoclass("org.kivy.android.PythonActivity")
            activity = PythonActivity.mActivity
            if activity is None:
                return False

            intent = Intent(Intent.ACTION_SENDTO, Uri.parse(f"smsto:{phones}"))
            intent.putExtra("sms_body", message)
            activity.startActivity(intent)
            return True
        except Exception as exc:
            logger.debug("Android SMS composer fallback failed: %s", exc)
            return False
