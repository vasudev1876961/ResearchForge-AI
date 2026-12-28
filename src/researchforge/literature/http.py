"""Shared reliable HTTP client with SSRF checks, retries, and rate limits (WP2.9, WP2.13)."""

from __future__ import annotations

import ipaddress
import random
import socket
import time
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any
from urllib.parse import urljoin, urlparse

import httpx

from researchforge.core.errors import ResearchForgeError
from researchforge.literature.contracts import LiteratureErrorCategory, LiteratureResourceLimits
from researchforge.security.redaction import redact_text

DEFAULT_USER_AGENT = "ResearchForge-AI/0.1.0 (https://github.com/researchforge-ai; local-research)"


class LiteratureHttpError(ResearchForgeError):
    """Structured HTTP retrieval error with retryability and category."""

    def __init__(
        self,
        message: str,
        *,
        category: LiteratureErrorCategory,
        status_code: int | None = None,
        retryable: bool = False,
    ) -> None:
        super().__init__(redact_text(message))
        self.category = category
        self.status_code = status_code
        self.retryable = retryable


def validate_external_url(url: str, *, resolve_dns: bool = False) -> str:
    """Reject unsafe schemes and private/loopback/link-local destinations."""
    parsed = urlparse(url.strip())
    if parsed.scheme not in {"http", "https"}:
        raise LiteratureHttpError(
            f"Unsupported URL scheme: {parsed.scheme!r}",
            category=LiteratureErrorCategory.SECURITY_BLOCKED,
        )
    hostname = parsed.hostname
    if not hostname:
        raise LiteratureHttpError(
            f"URL missing hostname: {url!r}",
            category=LiteratureErrorCategory.SECURITY_BLOCKED,
        )
    if hostname.lower() in {"localhost", "localhost.localdomain"}:
        raise LiteratureHttpError(
            f"Loopback hostname is blocked: {hostname!r}",
            category=LiteratureErrorCategory.SECURITY_BLOCKED,
        )
    try:
        ip = ipaddress.ip_address(hostname)
        _reject_private_ip(ip, hostname)
    except ValueError:
        if resolve_dns:
            try:
                infos = socket.getaddrinfo(hostname, None)
            except socket.gaierror as exc:
                raise LiteratureHttpError(
                    f"DNS resolution failed for {hostname!r}: {exc}",
                    category=LiteratureErrorCategory.NETWORK_ERROR,
                    retryable=True,
                ) from exc
            for info in infos:
                addr = info[4][0]
                try:
                    _reject_private_ip(ipaddress.ip_address(addr), hostname)
                except ValueError:
                    continue
    return url.strip()


def _reject_private_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address, hostname: str) -> None:
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        _reject_private_ip(ip.ipv4_mapped, hostname)
    if (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_reserved
        or ip.is_multicast
        or ip.is_unspecified
    ):
        raise LiteratureHttpError(
            f"Destination IP '{ip}' for host '{hostname}' is not allowed.",
            category=LiteratureErrorCategory.SECURITY_BLOCKED,
        )


@dataclass
class HttpFetchResponse:
    status_code: int
    headers: Mapping[str, str]
    content: bytes
    url: str
    latency_ms: float


class SafeHttpClient:
    """Rate-limited, bounded-retry HTTP client wrapping httpx.Client."""

    def __init__(
        self,
        *,
        limits: LiteratureResourceLimits | None = None,
        user_agent: str = DEFAULT_USER_AGENT,
        min_interval_seconds: float = 0.0,
        client: httpx.Client | None = None,
        resolve_dns_for_ssrf: bool = False,
        max_redirects: int = 5,
        trust_env: bool = False,
    ) -> None:
        self._limits = limits or LiteratureResourceLimits()
        self._user_agent = user_agent
        self._min_interval = min_interval_seconds
        self._last_request_ts = 0.0
        self._resolve_dns = resolve_dns_for_ssrf
        self._max_redirects = max_redirects
        self._owns_client = client is None
        self._client = client or httpx.Client(
            timeout=self._limits.http_timeout_seconds,
            follow_redirects=False,
            trust_env=trust_env,
            headers={"User-Agent": self._user_agent},
        )

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def _throttle(self) -> None:
        if self._min_interval <= 0:
            return
        elapsed = time.monotonic() - self._last_request_ts
        if elapsed < self._min_interval:
            time.sleep(self._min_interval - elapsed)
        self._last_request_ts = time.monotonic()

    def _parse_retry_after(self, value: str | None) -> float | None:
        if not value:
            return None
        try:
            return max(0.0, min(60.0, float(value)))
        except ValueError:
            return None

    def get(
        self,
        url: str,
        *,
        params: Mapping[str, Any] | None = None,
        headers: Mapping[str, str] | None = None,
        max_bytes: int | None = None,
        validate_url: bool = True,
    ) -> HttpFetchResponse:
        """Perform a GET with retry/backoff, redirect safety, and byte cap."""
        byte_limit = max_bytes or self._limits.max_json_response_bytes
        current_url = url
        req_headers = {"User-Agent": self._user_agent, **(dict(headers) if headers else {})}

        for attempt in range(self._limits.http_max_retries + 1):
            if validate_url:
                validate_external_url(current_url, resolve_dns=self._resolve_dns)
            self._throttle()
            start = time.monotonic()
            try:
                resp = self._send_following_safe_redirects(
                    current_url,
                    params=params if attempt == 0 or current_url == url else None,
                    headers=req_headers,
                    byte_limit=byte_limit,
                    validate_url=validate_url,
                )
            except httpx.TimeoutException as exc:
                if attempt < self._limits.http_max_retries:
                    self._backoff(attempt)
                    continue
                raise LiteratureHttpError(
                    f"Request timed out: {exc}",
                    category=LiteratureErrorCategory.NETWORK_ERROR,
                    retryable=True,
                ) from exc
            except httpx.RequestError as exc:
                if attempt < self._limits.http_max_retries:
                    self._backoff(attempt)
                    continue
                raise LiteratureHttpError(
                    f"Network error: {exc}",
                    category=LiteratureErrorCategory.NETWORK_ERROR,
                    retryable=True,
                ) from exc

            latency_ms = (time.monotonic() - start) * 1000.0
            status = resp.status_code

            if 200 <= status < 300:
                return HttpFetchResponse(
                    status_code=status,
                    headers=dict(resp.headers),
                    content=resp.content,
                    url=str(resp.url),
                    latency_ms=latency_ms,
                )

            if status in {401, 403}:
                raise LiteratureHttpError(
                    f"Provider authentication/access error (HTTP {status}).",
                    category=LiteratureErrorCategory.AUTH_FAILURE,
                    status_code=status,
                    retryable=False,
                )

            if status == 429:
                if attempt < self._limits.http_max_retries:
                    delay = self._parse_retry_after(resp.headers.get("Retry-After"))
                    self._backoff(attempt, override=delay)
                    continue
                raise LiteratureHttpError(
                    "Provider rate limit exceeded (HTTP 429).",
                    category=LiteratureErrorCategory.RATE_LIMITED,
                    status_code=status,
                    retryable=True,
                )

            if 500 <= status < 600:
                if attempt < self._limits.http_max_retries:
                    self._backoff(attempt)
                    continue
                raise LiteratureHttpError(
                    f"Provider outage (HTTP {status}).",
                    category=LiteratureErrorCategory.PROVIDER_OUTAGE,
                    status_code=status,
                    retryable=True,
                )

            raise LiteratureHttpError(
                f"HTTP request failed with status {status}.",
                category=LiteratureErrorCategory.INVALID_RESPONSE,
                status_code=status,
                retryable=False,
            )

        raise LiteratureHttpError(
            "Exhausted retry budget.",
            category=LiteratureErrorCategory.NETWORK_ERROR,
            retryable=True,
        )

    def _send_following_safe_redirects(
        self,
        url: str,
        *,
        params: Mapping[str, Any] | None,
        headers: Mapping[str, str],
        byte_limit: int,
        validate_url: bool,
    ) -> httpx.Response:
        current_url = url
        current_params = params
        for _ in range(self._max_redirects + 1):
            if validate_url:
                validate_external_url(current_url, resolve_dns=self._resolve_dns)
            with self._client.stream(
                "GET", current_url, params=current_params, headers=headers
            ) as stream:
                if stream.status_code in {301, 302, 303, 307, 308}:
                    loc = stream.headers.get("Location")
                    if not loc:
                        raise LiteratureHttpError(
                            "Redirect response missing Location header.",
                            category=LiteratureErrorCategory.INVALID_RESPONSE,
                            status_code=stream.status_code,
                        )
                    current_url = urljoin(current_url, loc)
                    current_params = None
                    continue

                content_len = stream.headers.get("Content-Length")
                if content_len:
                    try:
                        if int(content_len) > byte_limit:
                            raise LiteratureHttpError(
                                f"Response exceeds max byte limit ({content_len} > {byte_limit}).",
                                category=LiteratureErrorCategory.RESOURCE_LIMIT,
                                status_code=stream.status_code,
                            )
                    except ValueError:
                        pass

                chunks: list[bytes] = []
                total = 0
                for chunk in stream.iter_bytes():
                    total += len(chunk)
                    if total > byte_limit:
                        raise LiteratureHttpError(
                            f"Streamed response exceeded max byte limit ({byte_limit}).",
                            category=LiteratureErrorCategory.RESOURCE_LIMIT,
                            status_code=stream.status_code,
                        )
                    chunks.append(chunk)
                safe_headers = {
                    k: v
                    for k, v in stream.headers.items()
                    if k.lower() not in {"content-encoding", "content-length", "transfer-encoding"}
                }
                return httpx.Response(
                    status_code=stream.status_code,
                    headers=safe_headers,
                    content=b"".join(chunks),
                    request=stream.request,
                )

        raise LiteratureHttpError(
            f"Exceeded maximum redirects ({self._max_redirects}).",
            category=LiteratureErrorCategory.SECURITY_BLOCKED,
        )

    @staticmethod
    def _backoff(attempt: int, *, override: float | None = None) -> None:
        base = override if override is not None else min(16.0, 0.25 * (2**attempt))
        jitter = random.uniform(0.0, 0.05)
        time.sleep(base + jitter)
