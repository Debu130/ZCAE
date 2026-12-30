"""Unit tests for SSRF URL validation, IP blocklist, and safe redirect checking."""

from __future__ import annotations

import httpx
import pytest
from app.security.ssrf import (
    SSRFError,
    is_ip_blocked,
    resolve_redirect_url,
    safe_fetch_text,
    validate_url,
)


@pytest.mark.parametrize(
    "ip",
    [
        "127.0.0.1",
        "10.0.0.1",
        "172.16.0.5",
        "192.168.1.10",
        "169.254.169.254",
        "0.0.0.0",
        "224.0.0.1",
        "::1",
        "::ffff:127.0.0.1",
        "::ffff:192.168.1.1",
        "fc00::1",
        "fe80::1",
        "not-an-ip",
    ],
)
def test_blocked_ips(ip: str) -> None:
    assert is_ip_blocked(ip) is True


@pytest.mark.parametrize("ip", ["93.184.216.34", "1.1.1.1", "8.8.8.8", "2606:2800:220:1:248:1893:25c8:1946"])
def test_public_ips_allowed(ip: str) -> None:
    assert is_ip_blocked(ip) is False


def test_validate_url_rejects_bad_schemes_creds_and_localhost() -> None:
    with pytest.raises(SSRFError):
        validate_url("file:///etc/passwd")
    with pytest.raises(SSRFError):
        validate_url("ftp://example.com/file")
    with pytest.raises(SSRFError):
        validate_url("https://user:pass@example.com")
    with pytest.raises(SSRFError):
        validate_url("http://localhost:8000/api/health")
    with pytest.raises(SSRFError):
        validate_url("http://127.0.0.1/secret")
    with pytest.raises(SSRFError):
        validate_url("http://[::ffff:127.0.0.1]/secret")


def test_validate_url_blocks_private_dns_resolution() -> None:
    def mixed_resolver(host: str, port: int) -> list[str]:
        return ["93.184.216.34", "10.0.0.2"]

    with pytest.raises(SSRFError, match="blocked IP"):
        validate_url("https://example.com", resolver=mixed_resolver)


def test_validate_url_allows_public_dns() -> None:
    def public_resolver(host: str, port: int) -> list[str]:
        return ["93.184.216.34"]

    url, ips = validate_url("https://example.com/about", resolver=public_resolver)
    assert url == "https://example.com/about"
    assert ips == ["93.184.216.34"]


def test_resolve_redirect_blocks_internal_target() -> None:
    def resolver(host: str, port: int) -> list[str]:
        return ["169.254.169.254"] if host == "meta.internal" else ["93.184.216.34"]

    with pytest.raises(SSRFError):
        resolve_redirect_url("https://example.com", "http://meta.internal/latest/meta-data", resolver=resolver)


@pytest.mark.asyncio
async def test_safe_fetch_text_follows_safe_redirect_and_blocks_unsafe() -> None:
    def resolver(host: str, port: int) -> list[str]:
        if host == "safe.example":
            return ["93.184.216.34"]
        if host == "internal.example":
            return ["127.0.0.1"]
        return ["93.184.216.34"]

    async def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/redirect-ok":
            return httpx.Response(302, headers={"location": "https://safe.example/final"})
        if request.url.path == "/redirect-ssrf":
            return httpx.Response(302, headers={"location": "http://internal.example/admin"})
        if request.url.path == "/final":
            return httpx.Response(200, text="hello public world")
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    final_url, body, status = await safe_fetch_text(
        "https://safe.example/redirect-ok",
        resolver=resolver,
        transport=transport,
    )
    assert status == 200
    assert final_url == "https://safe.example/final"
    assert body == "hello public world"

    with pytest.raises(SSRFError):
        await safe_fetch_text(
            "https://safe.example/redirect-ssrf",
            resolver=resolver,
            transport=transport,
        )


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1/",
        "http://10.0.0.1/admin",
        "http://169.254.169.254/latest/meta-data/",
        "http://[::1]:8000/",
        "http://[::ffff:127.0.0.1]/",
        "http://0.0.0.0/",
    ],
)
def test_validate_url_blocks_literal_ips_even_with_custom_resolver(url: str) -> None:
    def misleading_resolver(host: str, port: int) -> list[str]:
        return ["93.184.216.34"]

    with pytest.raises(SSRFError):
        validate_url(url, resolver=misleading_resolver)


@pytest.mark.asyncio
async def test_safe_fetch_blocks_redirect_to_literal_private_ip_with_custom_resolver() -> None:
    def misleading_resolver(host: str, port: int) -> list[str]:
        return ["93.184.216.34"]

    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(302, headers={"location": "http://127.0.0.1:8000/api/settings"})

    with pytest.raises(SSRFError):
        await safe_fetch_text(
            "https://public.example/start",
            resolver=misleading_resolver,
            transport=httpx.MockTransport(handler),
        )

