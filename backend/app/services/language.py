"""Heuristic language detector supporting English, Hindi (Devanagari), and Hinglish."""

from __future__ import annotations

import re

_WORD_RE = re.compile(r"[a-zA-Z]+")

# Common romanized Hindi (Hinglish) markers with high precision and low English collision.
_HINGLISH_MARKERS = frozenset(
    {
        "aap",
        "aapka",
        "aapke",
        "aapki",
        "abhi",
        "acha",
        "accha",
        "agar",
        "bahut",
        "baat",
        "bataiye",
        "batao",
        "bhej",
        "bhejo",
        "chahiye",
        "chaiye",
        "dijiye",
        "dukaan",
        "dukan",
        "hai",
        "hain",
        "hamara",
        "hamare",
        "hum",
        "humko",
        "ji",
        "kaise",
        "karni",
        "karna",
        "karo",
        "kijiye",
        "kitna",
        "kitne",
        "koi",
        "kuch",
        "kya",
        "kyunki",
        "liye",
        "mein",
        "mera",
        "mere",
        "meri",
        "milega",
        "mil",
        "mujhe",
        "nahi",
        "nahin",
        "namaste",
        "paisa",
        "paise",
        "raha",
        "rahi",
        "rahe",
        "sakta",
        "sakti",
        "sakte",
        "samajh",
        "shukriya",
        "theek",
        "thik",
        "wala",
        "wali",
        "wale",
        "yaar",
        "zaroor",
        "zarurat",
    }
)

SUPPORTED_LANGUAGES = frozenset({"en", "hi", "hinglish"})


def detect_language(
    text: str | None,
    *,
    fallback: str = "en",
    manual_override: str | None = None,
) -> str:
    """Detect whether text is Hindi ('hi'), Hinglish ('hinglish'), or English ('en').

    If manual_override is provided and non-empty, it takes precedence.
    """
    if manual_override and manual_override.strip():
        return manual_override.strip().lower()

    if not text or not text.strip():
        return fallback

    stripped = text.strip()

    # Check Devanagari Unicode block (U+0900..U+097F)
    devanagari_chars = sum(1 for ch in stripped if "\u0900" <= ch <= "\u097f")
    alpha_chars = sum(1 for ch in stripped if ch.isalpha())
    if devanagari_chars >= 2 and alpha_chars > 0 and (devanagari_chars / alpha_chars) >= 0.12:
        return "hi"
    if devanagari_chars >= 5:
        return "hi"

    # Check romanized Hindi (Hinglish) markers
    tokens = [tok.lower() for tok in _WORD_RE.findall(stripped)]
    if not tokens:
        return fallback

    marker_hits = sum(1 for tok in tokens if tok in _HINGLISH_MARKERS)
    ratio = marker_hits / len(tokens)
    if marker_hits >= 2 and (ratio >= 0.12 or marker_hits >= 3):
        return "hinglish"

    return "en"


def resolve_lead_language(
    lead: dict,
    *,
    latest_text: str | None = None,
) -> str:
    """Resolve the effective language for a lead, respecting manual language_override."""
    current_lang = str(lead.get("language") or "en").strip().lower() or "en"
    if lead.get("language_override"):
        return current_lang
    if latest_text and latest_text.strip():
        return detect_language(latest_text, fallback=current_lang)
    return current_lang
