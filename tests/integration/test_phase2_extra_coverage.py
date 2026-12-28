"""Focused behavioral tests improving Phase 2 coverage (PDF, citations, HTTP, CLI)."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pypdf
import pytest
from typer.testing import CliRunner

from researchforge.cli.main import app
from researchforge.literature.acquisition import download_open_access_pdf, ingest_local_pdf
from researchforge.literature.citations import resolve_citation
from researchforge.literature.contracts import (
    CitationReference,
    CitationResolutionStatus,
    ExtractionStatus,
    IdentifierScheme,
    LiteratureErrorCategory,
    LiteratureQuery,
    LiteratureResourceLimits,
    PaperIdentifier,
    PublicationDate,
    ScientificPaper,
)
from researchforge.literature.http import LiteratureHttpError, SafeHttpClient
from researchforge.literature.normalization import normalize_title
from researchforge.literature.parsing import parse_pdf_file
from researchforge.literature.providers import CrossrefProvider, OpenAlexProvider
from researchforge.literature.providers.base import ProviderCapabilities
from researchforge.literature.storage import LiteratureStore
from researchforge.storage.artifacts import ContentAddressedStore

pytestmark = pytest.mark.integration
runner = CliRunner()


def _make_blank_pdf(path: Path) -> None:
    writer = pypdf.PdfWriter()
    writer.add_blank_page(width=612, height=792)
    with path.open("wb") as fh:
        writer.write(fh)


def test_real_pdf_blank_detection_and_download_flow(tmp_path: Path) -> None:
    pdf_path = tmp_path / "blank.pdf"
    _make_blank_pdf(pdf_path)

    parsed = parse_pdf_file(pdf_path)
    assert parsed.page_count == 1
    assert parsed.status == ExtractionStatus.SCANNED_NO_TEXT

    cas = ContentAddressedStore(tmp_path / "cas")
    doc, dedup1 = ingest_local_pdf(pdf_path, cas)
    _, dedup2 = ingest_local_pdf(pdf_path, cas)
    assert dedup1 is False
    assert dedup2 is True
    assert doc.artifact_sha256

    pdf_bytes = pdf_path.read_bytes()
    client = SafeHttpClient(
        limits=LiteratureResourceLimits(http_max_retries=0),
        client=httpx.Client(
            transport=httpx.MockTransport(
                lambda _r: httpx.Response(
                    200, headers={"Content-Type": "application/pdf"}, content=pdf_bytes
                )
            )
        ),
    )
    dl_doc, _ = download_open_access_pdf(
        "https://example.org/paper.pdf", cas, http_client=client, approved=True
    )
    assert dl_doc.artifact_sha256 == doc.artifact_sha256

    bad_client = SafeHttpClient(
        limits=LiteratureResourceLimits(http_max_retries=0),
        client=httpx.Client(
            transport=httpx.MockTransport(
                lambda _r: httpx.Response(
                    200, headers={"Content-Type": "text/html"}, content=b"<html>nope</html>"
                )
            )
        ),
    )
    with pytest.raises(LiteratureHttpError) as exc:
        download_open_access_pdf(
            "https://example.org/paywall.html", cas, http_client=bad_client, approved=True
        )
    assert exc.value.category == LiteratureErrorCategory.INVALID_RESPONSE

    env = {
        "RF_DATA_DIR": str(tmp_path / "data"),
        "RF_CACHE_DIR": str(tmp_path / "cache"),
        "RF_LOG_DIR": str(tmp_path / "logs"),
        "RF_ARTIFACT_DIR": str(tmp_path / "artifacts"),
        "RF_CONFIG_DIR": str(tmp_path / "config"),
    }
    assert runner.invoke(app, ["init", "--json"], env=env).exit_code == 0
    ing = runner.invoke(app, ["literature", "ingest", str(pdf_path), "--json"], env=env)
    assert ing.exit_code == 0
    assert json.loads(ing.stdout)["status"] == "SCANNED_NO_TEXT"
    assert runner.invoke(app, ["status", "--json"], env=env).exit_code == 0


def test_citation_resolution_branches_and_openalex_lookups() -> None:
    p = ScientificPaper(
        title="Sample Paper Title",
        normalized_title=normalize_title("Sample Paper Title"),
        identifiers=(PaperIdentifier(scheme=IdentifierScheme.ARXIV, value="2409.11321"),),
        publication_date=PublicationDate(year=2024),
    )

    class _ArxivStub:
        def capabilities(self) -> ProviderCapabilities:
            return ProviderCapabilities(name="arxiv", supports_search=True, supports_id_lookup=True)

        def lookup_by_doi(self, doi: str) -> ScientificPaper | None:
            return None

        def lookup_by_id(self, identifier: str) -> ScientificPaper | None:
            return p if identifier.startswith("2409.11321") else None

        def search(self, query: LiteratureQuery):  # type: ignore[no-untyped-def]
            return [p, p], None

    res_ax = resolve_citation(
        CitationReference(raw_citation="ax", arxiv_id="2409.11321"), [_ArxivStub()]
    )
    assert res_ax.status == CitationResolutionStatus.PARTIALLY_RESOLVED

    res_amb = resolve_citation(
        CitationReference(raw_citation="title", title="Sample Paper Title"), [_ArxivStub()]
    )
    assert res_amb.status == CitationResolutionStatus.AMBIGUOUS

    class _DownStub:
        def capabilities(self) -> ProviderCapabilities:
            return ProviderCapabilities(name="crossref", supports_doi_lookup=True)

        def lookup_by_doi(self, doi: str) -> ScientificPaper | None:
            raise LiteratureHttpError("down", category=LiteratureErrorCategory.PROVIDER_OUTAGE)

        def lookup_by_id(self, identifier: str) -> ScientificPaper | None:
            return None

        def search(self, query: LiteratureQuery):  # type: ignore[no-untyped-def]
            raise LiteratureHttpError("down", category=LiteratureErrorCategory.PROVIDER_OUTAGE)

    res_down = resolve_citation(
        CitationReference(raw_citation="down", doi="10.1000/abc"), [_DownStub()]
    )
    assert res_down.status == CitationResolutionStatus.PROVIDER_UNAVAILABLE

    res_miss = resolve_citation(
        CitationReference(raw_citation="miss", doi="10.1000/missing"),
        [
            CrossrefProvider(
                http_client=SafeHttpClient(
                    limits=LiteratureResourceLimits(http_max_retries=0),
                    client=httpx.Client(
                        transport=httpx.MockTransport(lambda _r: httpx.Response(404))
                    ),
                )
            )
        ],
    )
    assert res_miss.status == CitationResolutionStatus.NOT_FOUND

    oa_404 = OpenAlexProvider(
        http_client=SafeHttpClient(
            limits=LiteratureResourceLimits(http_max_retries=0),
            client=httpx.Client(transport=httpx.MockTransport(lambda _r: httpx.Response(404))),
        )
    )
    assert oa_404.lookup_by_doi("10.1000/missing") is None
    assert oa_404.lookup_by_id("W123456") is None
    assert oa_404.lookup_by_id("invalid") is None


def test_storage_like_fallback_and_list_chunks(tmp_path: Path) -> None:
    store = LiteratureStore(tmp_path / "lit.sqlite")
    store.initialize()
    p = ScientificPaper(
        title="Gradient Clipping Analysis",
        normalized_title=normalize_title("Gradient Clipping Analysis"),
    )
    store.upsert_paper(p)
    assert len(store._fallback_like_papers("clipping", limit=5)) == 1
    assert store.list_chunks(paper_id=p.paper_id) == []
    assert store.list_chunks() == []
    store.close()
