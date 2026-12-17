"""Accessible local authentication service with salted PBKDF2 hashing."""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
from dataclasses import dataclass
from pathlib import Path


@dataclass
class AuthResult:
    success: bool
    username: str
    message: str


class AuthService:
    """Manages simple local login, registration, and accessible guest mode."""

    def __init__(self, users_path: Path | str) -> None:
        self.users_path = Path(users_path)
        self._users: dict[str, dict[str, str]] = self._load()

    def _load(self) -> dict[str, dict[str, str]]:
        if not self.users_path.exists():
            return {}
        try:
            data = json.loads(self.users_path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def _save(self) -> None:
        self.users_path.parent.mkdir(parents=True, exist_ok=True)
        self.users_path.write_text(json.dumps(self._users, indent=2), encoding="utf-8")

    @staticmethod
    def _hash_secret(secret: str, salt_hex: str) -> str:
        dk = hashlib.pbkdf2_hmac(
            "sha256",
            secret.encode("utf-8"),
            bytes.fromhex(salt_hex),
            120_000,
        )
        return dk.hex()

    def register(self, username: str, pin_or_password: str) -> AuthResult:
        clean_user = username.strip().lower()
        if len(clean_user) < 2:
            return AuthResult(False, "", "Please enter a name with at least 2 characters.")
        if len(pin_or_password.strip()) < 4:
            return AuthResult(False, "", "Please enter a PIN or password with at least 4 characters.")
        if clean_user in self._users:
            return AuthResult(False, "", "An account with this name already exists. Please sign in.")

        salt = secrets.token_hex(16)
        digest = self._hash_secret(pin_or_password.strip(), salt)
        self._users[clean_user] = {"salt": salt, "hash": digest, "display_name": username.strip()}
        self._save()
        return AuthResult(True, username.strip(), f"Welcome to VisionMate, {username.strip()}. Account created.")

    def login(self, username: str, pin_or_password: str) -> AuthResult:
        clean_user = username.strip().lower()
        record = self._users.get(clean_user)
        if not record:
            return AuthResult(False, "", "Account not found. Please register or continue as guest.")

        candidate = self._hash_secret(pin_or_password.strip(), record["salt"])
        if hmac.compare_digest(candidate, record["hash"]):
            display = record.get("display_name", username.strip())
            return AuthResult(True, display, f"Signed in as {display}.")
        return AuthResult(False, "", "Incorrect PIN or password. Please try again.")

    def login_guest(self) -> AuthResult:
        return AuthResult(True, "Guest", "Signed in with accessible Guest Mode.")
