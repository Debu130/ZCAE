"""Lead deduplication normalization and lookup helpers."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from typing import Any

from app.repositories.base import LeadRepository

_WHITESPACE_RE = re.compile(r"\s+")
_PUNCT_RE = re.compile(r"[^\w\s]", flags=re.UNICODE)


def normalize_email(email: str | None) -> str | None:
    """Normalize an email address (strip whitespace, lowercase)."""
    if not email or not isinstance(email, str):
        return None
    cleaned = email.strip().lower()
    if not cleaned or "@" not in cleaned:
        return None
    return cleaned


def normalize_phone(phone: str | None) -> str | None:
    """Normalize a phone number to digits-only if at least 7 digits exist."""
    if not phone or not isinstance(phone, str):
        return None
    digits = "".join(ch for ch in phone if ch.isdigit())
    return digits if len(digits) >= 7 else None


def phone_dedup_variants(phone_normalized: str | None) -> list[str]:
    """Return canonical + country-code folded variants for Indian 10-digit / 91XXXXXXXXXX dedup."""
    if not phone_normalized:
        return []
    variants = [phone_normalized]
    if len(phone_normalized) == 12 and phone_normalized.startswith("91"):
        variants.append(phone_normalized[2:])
    elif len(phone_normalized) == 10:
        variants.append(f"91{phone_normalized}")
    elif len(phone_normalized) == 11 and phone_normalized.startswith("0"):
        ten = phone_normalized[1:]
        variants.extend([ten, f"91{ten}"])
    return variants


def to_e164_hint(phone: str | None, default_country_code: str = "91") -> str | None:
    """Return a best-effort E.164 hint (e.g., '+919876543210') for a phone number."""
    if not phone or not isinstance(phone, str):
        return None
    stripped = phone.strip()
    digits = normalize_phone(stripped)
    if not digits:
        return None
    if stripped.startswith("+"):
        return f"+{digits}"
    if stripped.startswith("00") and len(digits) > 9:
        return f"+{digits[2:]}"
    if len(digits) == 10:
        return f"+{default_country_code}{digits}"
    if len(digits) == 11 and digits.startswith("0"):
        return f"+{default_country_code}{digits[1:]}"
    return f"+{digits}"


def normalize_text_key(value: str | None) -> str:
    """Lowercase, strip punctuation, and collapse whitespace for fuzzy key matching."""
    if not value or not isinstance(value, str):
        return ""
    cleaned = _PUNCT_RE.sub(" ", value.strip().lower())
    return _WHITESPACE_RE.sub(" ", cleaned).strip()


def compute_dedup_hash(business_name: str, city: str | None = None) -> str:
    """Compute a deterministic SHA-256 fingerprint for (business_name, city)."""
    name_norm = normalize_text_key(business_name)
    city_norm = normalize_text_key(city)
    raw = f"{name_norm}|{city_norm}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


@dataclass(slots=True)
class DedupKeys:
    email_normalized: str | None
    phone_normalized: str | None
    phone_e164_hint: str | None
    dedup_hash: str


def build_dedup_keys(
    *,
    business_name: str,
    city: str | None = None,
    email: str | None = None,
    phone: str | None = None,
) -> DedupKeys:
    """Compute all normalized dedup keys for a lead candidate."""
    return DedupKeys(
        email_normalized=normalize_email(email),
        phone_normalized=normalize_phone(phone),
        phone_e164_hint=to_e164_hint(phone),
        dedup_hash=compute_dedup_hash(business_name, city),
    )


async def find_existing_duplicate(
    lead_repo: LeadRepository,
    *,
    business_name: str,
    city: str | None = None,
    email: str | None = None,
    phone: str | None = None,
) -> tuple[dict[str, Any] | None, DedupKeys]:
    """Look up an existing duplicate lead by normalized email, phone, or (name, city) hash."""
    keys = build_dedup_keys(
        business_name=business_name,
        city=city,
        email=email,
        phone=phone,
    )
    existing = await lead_repo.find_duplicate(
        email_normalized=keys.email_normalized,
        phone_normalized=keys.phone_normalized,
        dedup_hash=keys.dedup_hash,
    )
    return existing, keys
