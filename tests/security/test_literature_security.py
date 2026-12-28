"""Security tests for SSRF, unsafe URLs, download approval, and bad PDFs (WP2.28)."""

from __future__ import annotations

from pathlib import Path

import httpx
import pytest

from researchforge.literature.acquisition import download_open_access_pdf, ingest_local_pdf
from researchforge.literature.contracts import LiteratureErrorCategory, LiteratureResourceLimits
from researchforge.literature.http import LiteratureHttpError, SafeHttpClient, validate_external_url
from researchforge.literature.parsing import parse_pdf_file
from researchforge.storage.artifacts import ContentAddressedStore

pytestmark = pytest.mark.security


@pytest.mark.parametrize(
    "bad_url",
    [
        "file:///etc/passwd",
        "ftp://example.org/paper.pdf",
        "javascript:alert(1)",
        "http://localhost:8000/secret",
        "http://127.0.0.1/admin",
        "http://169.254.169.254/latest/meta-data/",
        "http://10.0.0.1/internal",
        "http://192.168.1.1/router",
        "http://[::1]/secret",
        "https:///no-host",
    ],
)
def test_ssrf_and_unsafe_urls_blocked(bad_url: str) -> None:
    with pytest.raises(LiteratureHttpError) as exc:
        validate_external_url(bad_url)
    assert exc.value.category == LiteratureErrorCategory.SECURITY_BLOCKED


def test_redirect_to_private_ip_blocked() -> None:
    def _redir(_r: httpx.Request) -> httpx.Response:
        return httpx.Response(302, headers={"Location": "http://127.0.0.1/secret"})

    client = SafeHttpClient(
        limits=LiteratureResourceLimits(http_max_retries=0),
        client=httpx.Client(transport=httpx.MockTransport(_redir)),
    )
    with pytest.raises(LiteratureHttpError) as exc:
        client.get("https://example.org/paper.pdf")
    assert exc.value.category == LiteratureErrorCategory.SECURITY_BLOCKED


def test_pdf_acquisition_guards_and_corrupt_parse(tmp_path: Path) -> None:
    cas = ContentAddressedStore(tmp_path / "cas")

    # Unapproved download blocked
    with pytest.raises(LiteratureHttpError) as exc:
        download_open_access_pdf("https://example.org/a.pdf", cas, approved=False)
    assert exc.value.category == LiteratureErrorCategory.SECURITY_BLOCKED

    # Non-PDF magic header rejected
    fake = tmp_path / "fake.pdf"
    fake.write_bytes(b"NOT A PDF CONTENT")
    with pytest.raises(LiteratureHttpError) as bad_exc:
        ingest_local_pdf(fake, cas)
    assert bad_exc.value.category == LiteratureErrorCategory.INVALID_RESPONSE

    # Oversized PDF rejected
    big = tmp_path / "big.pdf"
    big.write_bytes(b"%PDF-1.4\n" + b"0" * 5000)
    with pytest.raises(LiteratureHttpError) as lim_exc:
        ingest_local_pdf(big, cas, limits=LiteratureResourceLimits(max_pdf_bytes=1024))
    assert lim_exc.value.category == LiteratureErrorCategory.RESOURCE_LIMIT

    # Corrupted PDF parse returns FAILED status cleanly
    parsed = parse_pdf_file(fake)
    assert parsed.status == "FAILED"
    assert parsed.errors
