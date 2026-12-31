"""Single-user authentication using stdlib scrypt + HMAC-SHA256 tokens."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
from collections import defaultdict, deque

SESSION_COOKIE_NAME = "session_token"
SCRYPT_N = 2**14
SCRYPT_R = 8
SCRYPT_P = 1
SCRYPT_DKLEN = 32


def hash_password(password: str) -> str:
    """Hash a password with stdlib hashlib.scrypt and a random 16-byte salt."""
    if not password:
        raise ValueError("Password must not be empty.")
    salt = secrets.token_bytes(16)
    derived = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=SCRYPT_N,
        r=SCRYPT_R,
        p=SCRYPT_P,
        dklen=SCRYPT_DKLEN,
    )
    salt_b64 = base64.urlsafe_b64encode(salt).decode("ascii")
    dk_b64 = base64.urlsafe_b64encode(derived).decode("ascii")
    return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${salt_b64}${dk_b64}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Constant-time verification of a password against a stored scrypt hash."""
    if not password or not stored_hash:
        return False
    try:
        scheme, n_str, r_str, p_str, salt_b64, expected_b64 = stored_hash.split("$")
        if scheme != "scrypt":
            return False
        salt = base64.urlsafe_b64decode(salt_b64.encode("ascii"))
        expected = base64.urlsafe_b64decode(expected_b64.encode("ascii"))
        derived = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt,
            n=int(n_str),
            r=int(r_str),
            p=int(p_str),
            dklen=len(expected),
        )
        return hmac.compare_digest(derived, expected)
    except Exception:
        return False


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(data: str) -> bytes:
    padding = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode((data + padding).encode("ascii"))


def create_session_token(
    signing_key: bytes,
    ttl_hours: int = 24,
    subject: str = "admin",
    token_version: int = 0,
    user_id: str = "default-admin",
) -> tuple[str, int]:
    """Create an HMAC-SHA256 signed session token and return (token, expires_at_unix)."""
    now = int(time.time())
    exp = now + max(1, ttl_hours) * 3600
    payload = {
        "sub": subject,
        "uid": str(user_id or "default-admin"),
        "iat": now,
        "exp": exp,
        "jti": secrets.token_hex(8),
        "ver": int(token_version),
    }
    payload_bytes = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    payload_b64 = _b64url_encode(payload_bytes)
    sig = hmac.new(signing_key, payload_b64.encode("ascii"), hashlib.sha256).digest()
    token = f"{payload_b64}.{_b64url_encode(sig)}"
    return token, exp


def verify_session_token(
    token: str,
    signing_key: bytes,
    expected_version: int | None = None,
) -> dict | None:
    """Verify HMAC signature, expiry, and optional server-side token version."""
    if not token or "." not in token:
        return None
    try:
        payload_b64, sig_b64 = token.split(".", 1)
        expected_sig = hmac.new(signing_key, payload_b64.encode("ascii"), hashlib.sha256).digest()
        provided_sig = _b64url_decode(sig_b64)
        if not hmac.compare_digest(expected_sig, provided_sig):
            return None
        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
        if not isinstance(payload, dict):
            return None
        exp = int(payload.get("exp", 0))
        if exp <= int(time.time()):
            return None
        if expected_version is not None and int(payload.get("ver", 0)) != int(expected_version):
            return None
        return payload
    except Exception:
        return None


def derive_signing_key(master_key: bytes) -> bytes:
    """Derive a domain-separated HMAC signing key from the Fernet master key."""
    return hashlib.sha256(b"zero-cost-ai-exec:session-token:" + master_key).digest()


def extract_token_from_request(cookie_token: str | None, authorization_header: str | None) -> str | None:
    """Extract session token from Authorization: Bearer header or HttpOnly cookie."""
    if authorization_header:
        parts = authorization_header.strip().split(" ", 1)
        if len(parts) == 2 and parts[0].lower() == "bearer" and parts[1].strip():
            return parts[1].strip()
    if cookie_token and cookie_token.strip():
        return cookie_token.strip()
    return None


def is_loopback_host(host_header: str | None) -> bool:
    """Return True if the HTTP Host header points to a loopback address."""
    if not host_header:
        return True
    host = host_header.strip().lower()
    host = host.split("]", 1)[0].lstrip("[") if host.startswith("[") else host.split(":", 1)[0]
    return host in {"127.0.0.1", "localhost", "::1", "testserver", "test"}


class LoginRateLimiter:
    """In-memory sliding-window rate limiter for failed login attempts."""

    def __init__(self, max_attempts: int = 5, window_seconds: int = 60) -> None:
        self.max_attempts = max_attempts
        self.window_seconds = window_seconds
        self._failures: dict[str, deque[float]] = defaultdict(deque)

    def _prune(self, key: str, now: float) -> deque[float]:
        bucket = self._failures[key]
        cutoff = now - self.window_seconds
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()
        return bucket

    def is_limited(self, client_key: str) -> bool:
        """Return True if client_key has hit max_attempts failed logins within window."""
        now = time.monotonic()
        bucket = self._prune(client_key, now)
        return len(bucket) >= self.max_attempts

    def record_failure(self, client_key: str) -> None:
        now = time.monotonic()
        bucket = self._prune(client_key, now)
        bucket.append(now)

    def reset(self, client_key: str) -> None:
        self._failures.pop(client_key, None)

    def retry_after_seconds(self, client_key: str) -> int:
        now = time.monotonic()
        bucket = self._prune(client_key, now)
        if len(bucket) < self.max_attempts:
            return 0
        wait = int(self.window_seconds - (now - bucket[0])) + 1
        return max(1, wait)
