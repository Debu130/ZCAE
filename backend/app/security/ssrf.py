"""SSRF protection: strict URL validation, DNS IP blocklist, safe redirect helper."""

from __future__ import annotations

import ipaddress
import socket
from collections.abc import Callable
from urllib.parse import urljoin, urlparse

import httpx

ALLOWED_SCHEMES = {"http", "https"}
DEFAULT_MAX_REDIRECTS = 3
DEFAULT_MAX_BYTES = 512 * 1024  # 512 KB

IPAddress = ipaddress.IPv4Address | ipaddress.IPv6Address
ResolverFunc = Callable[[str, int], list[str]]


class SSRFError(ValueError):
    """Raised when a URL fails SSRF safety validation."""


def is_ip_blocked(ip_str: str) -> bool:
    """Return True if the IP is non-global/unsafe (private, loopback, link-local, etc.)."""
    try:
        addr: IPAddress = ipaddress.ip_address(ip_str)
    except ValueError:
        return True

    # Unwrap IPv6-mapped IPv4 addresses (e.g., ::ffff:127.0.0.1)
    if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped is not None:
        addr = addr.ipv4_mapped

    return (
        addr.is_private
        or addr.is_loopback
        or addr.is_link_local
        or addr.is_multicast
        or addr.is_reserved
        or addr.is_unspecified
        or not addr.is_global
    )


def default_dns_resolver(hostname: str, port: int) -> list[str]:
    """Resolve hostname to all IPv4/IPv6 addresses using socket.getaddrinfo."""
    try:
        infos = socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise SSRFError(f"DNS resolution failed for host '{hostname}': {exc}") from exc

    ips: list[str] = []
    seen: set[str] = set()
    for info in infos:
        sockaddr = info[4]
        if not sockaddr:
            continue
        ip = str(sockaddr[0])
        if ip not in seen:
            seen.add(ip)
            ips.append(ip)
    if not ips:
        raise SSRFError(f"Hostname '{hostname}' resolved to no IP addresses.")
    return ips


def validate_url(
    url: str,
    resolver: ResolverFunc | None = None,
) -> tuple[str, list[str]]:
    """Validate URL scheme, credentials, hostname, and all resolved IP addresses.

    Returns (normalized_url, resolved_ips) if safe; otherwise raises SSRFError.
    """
    if not url or not isinstance(url, str):
        raise SSRFError("URL must be a non-empty string.")

    cleaned = url.strip()
    parsed = urlparse(cleaned)

    if parsed.scheme.lower() not in ALLOWED_SCHEMES:
        raise SSRFError(f"Unsupported URL scheme '{parsed.scheme}'. Only http and https are allowed.")

    if parsed.username is not None or parsed.password is not None:
        raise SSRFError("URLs containing embedded credentials are not allowed.")

    hostname = parsed.hostname
    if not hostname:
        raise SSRFError("URL must contain a valid hostname.")

    lower_host = hostname.lower().rstrip(".")
    if lower_host in {"localhost", "localhost.localdomain"} or lower_host.endswith(".local"):
        raise SSRFError(f"Hostname '{hostname}' is blocked.")

    port = parsed.port or (443 if parsed.scheme.lower() == "https" else 80)

    # Check literal IP directly first
    literal: IPAddress | None = None
    try:
        literal = ipaddress.ip_address(lower_host)
    except ValueError:
        literal = None
    if literal is not None:
        if is_ip_blocked(str(literal)):
            raise SSRFError(f"IP address '{lower_host}' is not allowed.")
        return cleaned, [str(literal)]

    resolve_fn = resolver or default_dns_resolver
    resolved_ips = resolve_fn(hostname, port)
    if not resolved_ips:
        raise SSRFError(f"Hostname '{hostname}' resolved to no IP addresses.")

    for ip in resolved_ips:
        if is_ip_blocked(ip):
            raise SSRFError(f"Hostname '{hostname}' resolved to blocked IP address '{ip}'.")

    return cleaned, resolved_ips


_BLOCKED_METADATA_HOSTS = {
    "metadata.google.internal",
    "metadata.goog",
    "metadata",
    "169.254.169.254",
    "fd00:ec2::254",
}

_LOOPBACK_HOSTS = {"localhost", "localhost.localdomain", "127.0.0.1", "::1"}


def validate_ai_base_url(
    url: str,
    *,
    allow_loopback: bool = True,
    resolve_dns: bool = False,
    resolver: ResolverFunc | None = None,
) -> str:
    """Validate a user-configured AI provider base URL against SSRF risks.

    Allows explicit loopback URLs (e.g. Ollama/LM Studio) when allow_loopback=True,
    while blocking non-HTTP(S) schemes, embedded credentials, cloud metadata endpoints,
    and private/link-local/reserved IP literals (or resolved IPs when resolve_dns=True).
    """
    if not url or not isinstance(url, str):
        raise SSRFError("AI base URL must be a non-empty string.")

    cleaned = url.strip().rstrip("/")
    parsed = urlparse(cleaned)

    if parsed.scheme.lower() not in ALLOWED_SCHEMES:
        raise SSRFError(f"Unsupported URL scheme '{parsed.scheme}'. Only http and https are allowed.")
    if parsed.username is not None or parsed.password is not None:
        raise SSRFError("URLs containing embedded credentials are not allowed.")

    hostname = parsed.hostname
    if not hostname:
        raise SSRFError("AI base URL must contain a valid hostname.")

    lower_host = hostname.lower().rstrip(".")
    if lower_host in _BLOCKED_METADATA_HOSTS:
        raise SSRFError(f"Hostname '{hostname}' is blocked.")

    if lower_host in _LOOPBACK_HOSTS:
        if allow_loopback:
            return cleaned
        raise SSRFError(f"Loopback hostname '{hostname}' is not allowed.")

    if lower_host.endswith(".local"):
        raise SSRFError(f"Hostname '{hostname}' is blocked.")

    try:
        literal: IPAddress | None = ipaddress.ip_address(lower_host)
    except ValueError:
        literal = None

    if literal is not None:
        check_addr = (
            literal.ipv4_mapped
            if isinstance(literal, ipaddress.IPv6Address) and literal.ipv4_mapped is not None
            else literal
        )
        if allow_loopback and check_addr.is_loopback:
            return cleaned
        if is_ip_blocked(str(literal)):
            raise SSRFError(f"IP address '{lower_host}' is not allowed for AI base URL.")
        return cleaned

    if resolve_dns:
        port = parsed.port or (443 if parsed.scheme.lower() == "https" else 80)
        resolve_fn = resolver or default_dns_resolver
        for ip in resolve_fn(hostname, port):
            try:
                addr = ipaddress.ip_address(ip)
                check_addr = (
                    addr.ipv4_mapped
                    if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped is not None
                    else addr
                )
                if allow_loopback and check_addr.is_loopback:
                    continue
            except ValueError:
                pass
            if is_ip_blocked(ip):
                raise SSRFError(f"Hostname '{hostname}' resolved to blocked IP '{ip}'.")

    return cleaned


def resolve_redirect_url(
    current_url: str,
    location_header: str,
    resolver: ResolverFunc | None = None,
) -> str:
    """Resolve and SSRF-validate a redirect Location header."""
    if not location_header or not location_header.strip():
        raise SSRFError("Redirect response contained an empty Location header.")
    next_url = urljoin(current_url, location_header.strip())
    validated_url, _ = validate_url(next_url, resolver=resolver)
    return validated_url


async def safe_fetch_text(
    url: str,
    *,
    max_redirects: int = DEFAULT_MAX_REDIRECTS,
    max_bytes: int = DEFAULT_MAX_BYTES,
    connect_timeout: float = 3.0,
    read_timeout: float = 5.0,
    user_agent: str = "ZeroCostAIExecutive/0.1 (+public-enrichment)",
    resolver: ResolverFunc | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> tuple[str, str, int]:
    """Fetch a public URL safely with IP validation, manual redirect checks, and byte cap.

    Returns (final_url, text_body, status_code).
    """
    current_url, _ = validate_url(url, resolver=resolver)
    timeout = httpx.Timeout(connect=connect_timeout, read=read_timeout, write=3.0, pool=3.0)
    headers = {"User-Agent": user_agent, "Accept": "text/html,application/xhtml+xml,text/plain;q=0.8"}

    async with httpx.AsyncClient(
        timeout=timeout,
        follow_redirects=False,
        transport=transport,
    ) as client:
        for _ in range(max_redirects + 1):
            async with client.stream("GET", current_url, headers=headers) as response:
                if response.status_code in {301, 302, 303, 307, 308}:
                    location = response.headers.get("location", "")
                    current_url = resolve_redirect_url(current_url, location, resolver=resolver)
                    continue

                chunks: list[bytes] = []
                total = 0
                async for chunk in response.aiter_bytes():
                    total += len(chunk)
                    if total > max_bytes:
                        remaining = max_bytes - (total - len(chunk))
                        if remaining > 0:
                            chunks.append(chunk[:remaining])
                        break
                    chunks.append(chunk)

                encoding = response.encoding or "utf-8"
                body = b"".join(chunks).decode(encoding, errors="replace")
                return current_url, body, response.status_code

    raise SSRFError(f"Exceeded maximum redirect limit ({max_redirects}).")
