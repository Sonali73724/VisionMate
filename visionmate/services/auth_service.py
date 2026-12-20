"""Accessible local authentication service with salted PBKDF2 hashing."""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import threading
import webbrowser
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, HTTPServer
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

    def login_google(self, display_name: str, email: str = "") -> AuthResult:
        clean_name = (display_name or "").strip() or (email.split("@")[0] if email else "Google User")
        key = f"google:{email.strip().lower()}" if email.strip() else f"google:{clean_name.lower()}"
        self._users[key] = {
            "provider": "google",
            "email": email.strip(),
            "display_name": clean_name,
        }
        self._save()
        return AuthResult(True, clean_name, f"Signed in with Google as {clean_name}.")

    def authenticate_with_google_browser(self, timeout_sec: float = 120.0) -> AuthResult:
        """Open the system browser to complete Firebase Google Sign-In via localhost callback."""
        result_holder: dict[str, str | bool] = {}
        done_event = threading.Event()

        html_page = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <title>VisionMate — Google Sign-In</title>
  <style>
    body { background:#0a0f1a; color:#f8fafc; font-family:system-ui,sans-serif; display:flex; align-items:center; justify-content:center; min-height:100vh; margin:0; }
    .card { background:#141f30; border:1px solid #2e456b; border-radius:20px; padding:32px; max-width:420px; width:90%; text-align:center; }
    h1 { margin:0 0 10px; font-size:22px; }
    p { color:#cbd5e1; font-size:15px; line-height:1.5; }
    button { margin-top:16px; background:#38bdf8; color:#0a0f1a; border:none; border-radius:12px; padding:14px 22px; font-size:16px; font-weight:700; cursor:pointer; width:100%; }
    #status { margin-top:16px; color:#fbbf24; font-weight:600; }
  </style>
  <script src="https://www.gstatic.com/firebasejs/11.6.0/firebase-app-compat.js"></script>
  <script src="https://www.gstatic.com/firebasejs/11.6.0/firebase-auth-compat.js"></script>
</head>
<body>
  <div class="card">
    <h1>VisionMate Google Sign-In</h1>
    <p>Sign in with your Google account to continue to VisionMate.</p>
    <button id="btn" onclick="startGoogle()">Continue with Google</button>
    <div id="status">Starting Google Sign-In...</div>
  </div>
  <script>
    const firebaseConfig = {
      apiKey: "AIzaSyDcNUdjLSny-PEvIX8lXdSjquPxX80j0-s",
      authDomain: "visionaid-2e67b.firebaseapp.com",
      projectId: "visionaid-2e67b",
      storageBucket: "visionaid-2e67b.firebasestorage.app",
      messagingSenderId: "252239312829",
      appId: "1:252239312829:web:2b8240035002b2da4e44d4"
    };
    firebase.initializeApp(firebaseConfig);
    const auth = firebase.auth();
    const provider = new firebase.auth.GoogleAuthProvider();
    const statusEl = document.getElementById("status");

    async function sendResult(user) {
      statusEl.textContent = "Completing sign-in...";
      await fetch("/callback", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          displayName: user.displayName || "",
          email: user.email || ""
        })
      });
      statusEl.style.color = "#22c55e";
      statusEl.textContent = "Signed in as " + (user.displayName || user.email) + ". You can close this tab and return to VisionMate.";
      document.getElementById("btn").style.display = "none";
    }

    async function startGoogle() {
      try {
        statusEl.textContent = "Opening Google sign-in popup...";
        const res = await auth.signInWithPopup(provider);
        if (res && res.user) await sendResult(res.user);
      } catch (err) {
        if (err && (err.code === "auth/popup-blocked" || err.code === "auth/operation-not-supported-in-this-environment")) {
          statusEl.textContent = "Redirecting to Google sign-in...";
          await auth.signInWithRedirect(provider);
        } else {
          statusEl.style.color = "#ef4444";
          statusEl.textContent = "Sign-in error: " + (err && err.message ? err.message : err);
        }
      }
    }

    auth.getRedirectResult().then((res) => {
      if (res && res.user) {
        sendResult(res.user);
      } else {
        startGoogle();
      }
    }).catch(() => startGoogle());
  </script>
</body>
</html>"""

        class _Handler(BaseHTTPRequestHandler):
            def log_message(self, format, *args) -> None:
                return

            def do_GET(self) -> None:
                body = html_page.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_POST(self) -> None:
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length) if length > 0 else b"{}"
                try:
                    data = json.loads(raw.decode("utf-8"))
                    result_holder["ok"] = True
                    result_holder["displayName"] = str(data.get("displayName", ""))
                    result_holder["email"] = str(data.get("email", ""))
                except Exception as exc:
                    result_holder["ok"] = False
                    result_holder["error"] = str(exc)
                resp = b'{"ok":true}'
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(resp)))
                self.end_headers()
                self.wfile.write(resp)
                done_event.set()

        server = HTTPServer(("127.0.0.1", 0), _Handler)
        port = server.server_address[1]
        server_thread = threading.Thread(target=server.serve_forever, daemon=True)
        server_thread.start()
        try:
            webbrowser.open(f"http://localhost:{port}/")
            completed = done_event.wait(timeout=timeout_sec)
        finally:
            server.shutdown()
            server.server_close()

        if not completed:
            return AuthResult(False, "", "Google Sign-In timed out or was cancelled.")
        if not result_holder.get("ok"):
            return AuthResult(False, "", f"Google Sign-In failed: {result_holder.get('error', 'Unknown error')}")
        return self.login_google(
            str(result_holder.get("displayName", "")),
            str(result_holder.get("email", "")),
        )
