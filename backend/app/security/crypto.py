"""Fernet symmetric encryption vault for credentials at rest."""

from __future__ import annotations

import base64
import contextlib
import hashlib
import os
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken


class SecretVaultError(RuntimeError):
    """Raised when encrypting/decrypting secrets fails."""


def _normalize_fernet_key(raw_key: str) -> bytes:
    """Validate a Fernet key or deterministically derive a valid one from a passphrase."""
    candidate = raw_key.strip().encode("utf-8")
    try:
        Fernet(candidate)
        return candidate
    except Exception:
        digest = hashlib.sha256(candidate).digest()
        return base64.urlsafe_b64encode(digest)


def load_or_create_master_key(key_path: Path, env_secret_key: str = "") -> bytes:
    """Load master key from env or key_path, atomically creating a 0600 key file if missing."""
    if env_secret_key and env_secret_key.strip():
        return _normalize_fernet_key(env_secret_key)

    key_path.parent.mkdir(parents=True, exist_ok=True)
    if key_path.exists():
        content = key_path.read_text(encoding="utf-8").strip()
        if not content:
            raise SecretVaultError(f"Master key file at {key_path} is empty.")
        return _normalize_fernet_key(content)

    generated = Fernet.generate_key()
    try:
        fd = os.open(str(key_path), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(generated)
        except Exception:
            with contextlib.suppress(OSError):
                os.unlink(key_path)
            raise
    except FileExistsError:
        content = key_path.read_text(encoding="utf-8").strip()
        if not content:
            raise SecretVaultError(f"Master key file at {key_path} is empty.") from None
        return _normalize_fernet_key(content)

    # Ensure restrictive permissions even if umask altered them.
    with contextlib.suppress(OSError):
        os.chmod(key_path, 0o600)

    return generated


class SecretVault:
    """Fernet vault providing encrypt, decrypt, and non-leaking masking helpers."""

    def __init__(self, master_key: bytes) -> None:
        self._key = master_key
        self._fernet = Fernet(master_key)

    @classmethod
    def from_config(cls, key_path: Path, env_secret_key: str = "") -> SecretVault:
        return cls(load_or_create_master_key(key_path, env_secret_key))

    @property
    def raw_key_bytes(self) -> bytes:
        return self._key

    def encrypt(self, plaintext: str) -> str:
        """Encrypt plaintext string into a UTF-8 Fernet token."""
        if plaintext is None:
            raise ValueError("Cannot encrypt None value.")
        return self._fernet.encrypt(plaintext.encode("utf-8")).decode("utf-8")

    def decrypt(self, ciphertext: str) -> str:
        """Decrypt a UTF-8 Fernet token back into plaintext."""
        if not ciphertext:
            raise SecretVaultError("Ciphertext is empty.")
        try:
            return self._fernet.decrypt(ciphertext.encode("utf-8")).decode("utf-8")
        except InvalidToken as exc:
            raise SecretVaultError(
                "Failed to decrypt secret. Verify APP_SECRET_KEY / data/.master.key matches."
            ) from exc

    @staticmethod
    def mask(secret: str) -> str:
        """Return a safe last-4 hint without exposing the secret value."""
        if not secret:
            return ""
        if len(secret) <= 4:
            return "****"
        return f"****{secret[-4:]}"
