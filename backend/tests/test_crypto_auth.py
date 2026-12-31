"""Unit tests for Fernet SecretVault, scrypt password hashing, HMAC tokens, and rate limiter."""

from __future__ import annotations

import os
import stat
import time
from pathlib import Path

import pytest
from app.security.auth import (
    LoginRateLimiter,
    create_session_token,
    derive_signing_key,
    extract_token_from_request,
    hash_password,
    is_loopback_host,
    verify_password,
    verify_session_token,
)
from app.security.crypto import SecretVault, SecretVaultError, load_or_create_master_key


def test_master_key_created_with_0600_permissions(tmp_path: Path) -> None:
    key_path = tmp_path / ".master.key"
    key = load_or_create_master_key(key_path)
    assert key_path.exists()
    mode = stat.S_IMODE(os.stat(key_path).st_mode)
    assert mode == 0o600

    # Subsequent call returns the exact same key
    assert load_or_create_master_key(key_path) == key


def test_vault_encrypt_decrypt_and_mask(tmp_path: Path) -> None:
    vault = SecretVault.from_config(tmp_path / ".master.key")
    plaintext = "AIzaSy-super-secret-value-9876"
    ciphertext = vault.encrypt(plaintext)
    assert ciphertext != plaintext
    assert plaintext not in ciphertext
    assert vault.decrypt(ciphertext) == plaintext
    assert vault.mask(plaintext) == "****9876"
    assert vault.mask("abc") == "****"
    assert vault.mask("") == ""


def test_vault_decrypt_wrong_key_raises(tmp_path: Path) -> None:
    vault_a = SecretVault.from_config(tmp_path / "a.key")
    vault_b = SecretVault.from_config(tmp_path / "b.key")
    ciphertext = vault_a.encrypt("secret-token-value")
    with pytest.raises(SecretVaultError):
        vault_b.decrypt(ciphertext)


def test_scrypt_hash_and_verify() -> None:
    stored = hash_password("correct-horse-battery-staple")
    assert stored.startswith("scrypt$")
    assert verify_password("correct-horse-battery-staple", stored) is True
    assert verify_password("wrong-password", stored) is False
    assert verify_password("", stored) is False
    assert verify_password("anything", "invalid$hash") is False


def test_hmac_session_token_roundtrip_and_tamper(tmp_path: Path) -> None:
    vault = SecretVault.from_config(tmp_path / ".master.key")
    signing_key = derive_signing_key(vault.raw_key_bytes)
    token, exp = create_session_token(signing_key, ttl_hours=1, subject="admin")
    assert exp > int(time.time())

    payload = verify_session_token(token, signing_key)
    assert payload is not None
    assert payload["sub"] == "admin"

    # Tampered signature fails verification (flip a non-padding base64url character)
    tampered = token[:-2] + ("A" if token[-2] != "A" else "B") + token[-1]
    assert verify_session_token(tampered, signing_key) is None

    # Wrong signing key fails verification
    assert verify_session_token(token, b"wrong-key" * 4) is None


def test_extract_token_prefers_bearer_over_cookie() -> None:
    assert extract_token_from_request("cookie-tok", "Bearer header-tok") == "header-tok"
    assert extract_token_from_request("cookie-tok", None) == "cookie-tok"
    assert extract_token_from_request(None, None) is None


def test_is_loopback_host() -> None:
    assert is_loopback_host("127.0.0.1:8000") is True
    assert is_loopback_host("localhost:5173") is True
    assert is_loopback_host("[::1]:8000") is True
    assert is_loopback_host("example.trycloudflare.com") is False
    assert is_loopback_host("192.168.1.50:8000") is False


def test_login_rate_limiter_blocks_after_five_failures() -> None:
    limiter = LoginRateLimiter(max_attempts=5, window_seconds=60)
    client = "127.0.0.1"
    for _ in range(4):
        limiter.record_failure(client)
        assert limiter.is_limited(client) is False
    limiter.record_failure(client)
    assert limiter.is_limited(client) is True
    assert limiter.retry_after_seconds(client) >= 1

    limiter.reset(client)
    assert limiter.is_limited(client) is False
