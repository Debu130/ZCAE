"""Cryptographic OAuth 2.0 PKCE (S256), state, nonce, and strict redirect URI validation."""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import uuid
from urllib.parse import urlsplit


class RedirectURIError(ValueError):
    """Raised when an OAuth redirect URI violates security or protocol constraints."""


def _b64url_no_pad(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def generate_code_verifier(length: int = 64) -> str:
    """Generate an RFC 7636 compliant PKCE code_verifier (43..128 URL-safe chars)."""
    clamped = max(43, min(128, int(length)))
    # token_urlsafe produces ~4/3 chars per byte; trim to exact length.
    verifier = secrets.token_urlsafe(clamped)[:clamped]
    if len(verifier) < 43:
        verifier = (verifier + secrets.token_urlsafe(43))[:43]
    return verifier


def compute_code_challenge(code_verifier: str) -> str:
    """Compute RFC 7636 PKCE S256 code_challenge = BASE64URL(SHA256(code_verifier))."""
    if not code_verifier or len(code_verifier) < 43 or len(code_verifier) > 128:
        raise ValueError("PKCE code_verifier must be between 43 and 128 characters.")
    digest = hashlib.sha256(code_verifier.encode("ascii")).digest()
    return _b64url_no_pad(digest)


def verify_code_challenge(code_verifier: str, expected_challenge: str) -> bool:
    """Constant-time verification of a PKCE S256 code_verifier against its challenge."""
    if not code_verifier or not expected_challenge:
        return False
    try:
        actual = compute_code_challenge(code_verifier)
        return hmac.compare_digest(actual.encode("ascii"), expected_challenge.encode("ascii"))
    except Exception:
        return False


def generate_state(nbytes: int = 32) -> str:
    """Generate a cryptographically random OAuth CSRF state token."""
    return secrets.token_urlsafe(max(16, int(nbytes)))


def hash_state(state: str) -> str:
    """Return the SHA-256 hex digest of an OAuth state token for safe database indexing."""
    return hashlib.sha256(state.encode("utf-8")).hexdigest()


def verify_state(provided_state: str, expected_state: str) -> bool:
    """Constant-time comparison of OAuth state tokens."""
    if not provided_state or not expected_state:
        return False
    return hmac.compare_digest(provided_state.encode("utf-8"), expected_state.encode("utf-8"))


def generate_nonce(nbytes: int = 24) -> str:
    """Generate a cryptographically random OIDC nonce."""
    return secrets.token_urlsafe(max(16, int(nbytes)))


def generate_ext_agent_host_id() -> str:
    """Generate a persistent random host identifier for OpenAI dynamic client registration."""
    return f"zcae-{uuid.uuid4()}"


def validate_redirect_uri(
    uri: str,
    *,
    mode: str = "open_source_local",
    expected_uri: str | None = None,
) -> str:
    """Strictly validate an OAuth redirect URI.

    For `open_source_local` (official OpenAI open-source SIWC track):
    - MUST use scheme `http`
    - MUST use exact IPv4 loopback `127.0.0.1` (EXPLICITLY rejects `localhost`, `::1`, or foreign hosts)
    - MUST specify a valid port (1..65535)
    - MUST use path `/auth/callback` with no query string, fragment, or userinfo

    For `registered_client`:
    - If `expected_uri` is provided, requires exact match (constant-time comparison).
    - Requires `https` (unless exact-matching an explicitly configured loopback test URI).
    - Rejects fragments and userinfo.
    """
    raw = (uri or "").strip()
    if not raw:
        raise RedirectURIError("Redirect URI must not be empty.")

    parsed = urlsplit(raw)
    if parsed.fragment:
        raise RedirectURIError("Redirect URI must not contain a fragment.")
    if parsed.username or parsed.password:
        raise RedirectURIError("Redirect URI must not contain userinfo.")

    if expected_uri is not None:
        exp = expected_uri.strip()
        if not hmac.compare_digest(raw.encode("utf-8"), exp.encode("utf-8")):
            raise RedirectURIError("Redirect URI does not exactly match configured callback URI.")

    norm_mode = (mode or "open_source_local").strip().lower()
    hostname = (parsed.hostname or "").lower()

    if norm_mode == "open_source_local":
        if parsed.scheme != "http":
            raise RedirectURIError("open_source_local redirect URI must use http://127.0.0.1:<port>/auth/callback.")
        if hostname == "localhost":
            raise RedirectURIError(
                "Do not substitute 127.0.0.1 with 'localhost' in open_source_local SIWC redirect URI."
            )
        if hostname != "127.0.0.1":
            raise RedirectURIError(
                f"open_source_local redirect URI host must be 127.0.0.1, got '{hostname or '<empty>'}'."
            )
        try:
            port = parsed.port
        except ValueError as exc:
            raise RedirectURIError("Invalid port in redirect URI.") from exc
        if port is None or port < 1 or port > 65535:
            raise RedirectURIError("open_source_local redirect URI must include a valid explicit port.")
        if parsed.path != "/auth/callback":
            raise RedirectURIError(
                f"open_source_local redirect URI path must be '/auth/callback', got '{parsed.path}'."
            )
        if parsed.query:
            raise RedirectURIError("open_source_local redirect URI must not include query parameters.")
        return raw

    if norm_mode == "registered_client":
        if parsed.scheme not in {"https", "http"}:
            raise RedirectURIError("registered_client redirect URI must use https (or explicit loopback http).")
        if parsed.scheme == "http" and hostname != "127.0.0.1":
            raise RedirectURIError("registered_client redirect URI must use https:// for non-loopback hosts.")
        if not hostname:
            raise RedirectURIError("registered_client redirect URI must include a valid host.")
        return raw

    raise RedirectURIError(f"Unsupported SIWC mode '{mode}'.")
