"""SSRF-safe public website and social HTML enrichment service."""

from __future__ import annotations

from typing import Any
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

from app.security.ssrf import (
    DEFAULT_MAX_BYTES,
    DEFAULT_MAX_REDIRECTS,
    ResolverFunc,
    SSRFError,
    safe_fetch_text,
)

_SOCIAL_HOSTS = {
    "linkedin.com": "linkedin",
    "instagram.com": "instagram",
    "facebook.com": "facebook",
    "fb.com": "facebook",
    "wa.me": "whatsapp",
    "api.whatsapp.com": "whatsapp",
}

_CHAT_WIDGET_HINTS = (
    "intercom",
    "tawk.to",
    "crisp.chat",
    "tidio",
    "drift",
    "zendesk",
    "livechat",
    "whatsapp",
    "wa.me",
    "chatbot",
)

_BOOKING_HINTS = (
    "calendly",
    "cal.com",
    "book now",
    "book a call",
    "book appointment",
    "schedule a",
    "appointment",
)


def parse_enrichment_html(final_url: str, html: str, status_code: int) -> dict[str, Any]:
    """Extract SEO, mobile, SSL, social links, and sales pain-point signals from HTML."""
    soup = BeautifulSoup(html, "html.parser")
    parsed = urlparse(final_url)
    has_ssl = parsed.scheme.lower() == "https"

    title = soup.title.get_text(" ", strip=True)[:200] if soup.title else ""

    meta_desc = ""
    meta_desc_tag = soup.find("meta", attrs={"name": lambda v: isinstance(v, str) and v.lower() == "description"})
    if meta_desc_tag and meta_desc_tag.get("content"):
        meta_desc = str(meta_desc_tag["content"]).strip()[:400]

    viewport_tag = soup.find("meta", attrs={"name": lambda v: isinstance(v, str) and v.lower() == "viewport"})
    has_viewport = viewport_tag is not None

    social_links: dict[str, str] = {}
    for anchor in soup.find_all("a", href=True):
        href = str(anchor["href"]).strip()
        if not href:
            continue
        abs_url = urljoin(final_url, href)
        lower_url = abs_url.lower()
        for host, key in _SOCIAL_HOSTS.items():
            if host in lower_url and key not in social_links:
                social_links[key] = abs_url
                break

    lower_html = html.lower()
    has_chat_widget = any(hint in lower_html for hint in _CHAT_WIDGET_HINTS)
    has_booking_widget = any(hint in lower_html for hint in _BOOKING_HINTS)
    has_form = soup.find("form") is not None

    pain_points: list[str] = []
    if not has_ssl:
        pain_points.append("Website does not use HTTPS/SSL, reducing buyer trust and search ranking.")
    if not has_viewport:
        pain_points.append("Missing mobile viewport tag — site may not render cleanly on smartphones.")
    if not meta_desc:
        pain_points.append("Missing SEO meta description on the homepage.")
    if not has_chat_widget:
        pain_points.append("No live chat or WhatsApp widget detected for instant lead capture.")
    if not has_booking_widget:
        pain_points.append("No online appointment/booking call-to-action found.")
    if not has_form:
        pain_points.append("No inquiry/lead-capture form detected on the homepage.")

    return {
        "final_url": final_url,
        "status_code": status_code,
        "title": title,
        "meta_description": meta_desc,
        "has_ssl": has_ssl,
        "has_viewport": has_viewport,
        "has_chat_widget": has_chat_widget,
        "has_booking_widget": has_booking_widget,
        "has_form": has_form,
        "social_links": social_links,
        "pain_points": pain_points,
    }


async def enrich_website(
    url: str,
    *,
    max_redirects: int = DEFAULT_MAX_REDIRECTS,
    max_bytes: int = DEFAULT_MAX_BYTES,
    connect_timeout: float = 3.0,
    read_timeout: float = 5.0,
    resolver: ResolverFunc | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> tuple[str, dict[str, Any]]:
    """Fetch a public website safely (SSRF-guarded) and parse enrichment signals.

    Returns (enrichment_status, enrichment_dict).
    """
    normalized = (url or "").strip()
    if not normalized:
        return "none", {"reason": "no_website"}

    if not normalized.lower().startswith(("http://", "https://")):
        normalized = f"https://{normalized}"

    try:
        final_url, body, status_code = await safe_fetch_text(
            normalized,
            max_redirects=max_redirects,
            max_bytes=max_bytes,
            connect_timeout=connect_timeout,
            read_timeout=read_timeout,
            resolver=resolver,
            transport=transport,
        )
    except SSRFError as exc:
        return "blocked_ssrf", {
            "error": str(exc),
            "attempted_url": normalized,
            "pain_points": [],
        }
    except httpx.TimeoutException as exc:
        return "failed", {
            "error": f"Request timed out: {exc}",
            "attempted_url": normalized,
            "pain_points": [],
        }
    except httpx.HTTPError as exc:
        return "failed", {
            "error": f"HTTP error: {exc}",
            "attempted_url": normalized,
            "pain_points": [],
        }

    data = parse_enrichment_html(final_url, body, status_code)
    status = "success" if 200 <= status_code < 400 else "partial"
    return status, data
