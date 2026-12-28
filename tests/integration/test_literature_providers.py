"""Offline provider tests using httpx.MockTransport (synthetic fixtures)."""

from __future__ import annotations

import json

import httpx
import pytest

from researchforge.literature.contracts import (
    IdentifierScheme,
    LiteratureErrorCategory,
    LiteratureQuery,
    LiteratureResourceLimits,
)
from researchforge.literature.http import LiteratureHttpError, SafeHttpClient
from researchforge.literature.providers import ArxivProvider, CrossrefProvider, OpenAlexProvider

pytestmark = pytest.mark.integration

_ARXIV_ATOM_FIXTURE = b"""<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom"
      xmlns:arxiv="http://arxiv.org/schemas/atom"
      xmlns:opensearch="http://a9.com/-/spec/opensearch/1.1/">
  <opensearch:totalResults>1</opensearch:totalResults>
  <entry>
    <id>http://arxiv.org/abs/2409.11321v2</id>
    <published>2024-09-17T00:00:00Z</published>
    <title>SOAP: Improving and Stabilizing Shampoo using Adam</title>
    <summary>We propose SOAP for deep neural network optimization.</summary>
    <author><name>Nikhil Vyas</name></author>
    <category term="cs.LG"/>
    <link title="pdf" type="application/pdf" href="https://arxiv.org/pdf/2409.11321v2"/>
  </entry>
</feed>
"""


def _mock_client(handler, *, retries: int = 1) -> SafeHttpClient:  # type: ignore[no-untyped-def]
    limits = LiteratureResourceLimits(http_max_retries=retries, http_timeout_seconds=5.0)
    return SafeHttpClient(
        limits=limits,
        min_interval_seconds=0.0,
        client=httpx.Client(transport=httpx.MockTransport(handler)),
    )


def test_arxiv_provider_parses_and_handles_invalid() -> None:
    prov = ArxivProvider(
        http_client=_mock_client(lambda _r: httpx.Response(200, content=_ARXIV_ATOM_FIXTURE))
    )
    papers, meta = prov.search(LiteratureQuery(text="SOAP", limit=5))
    assert meta.returned_count == 1
    assert papers[0].version == "v2"
    assert papers[0].get_identifier(IdentifierScheme.ARXIV) == "2409.11321"
    assert papers[0].get_identifier(IdentifierScheme.DOI) is None

    by_id = prov.lookup_by_id("2409.11321v2")
    assert by_id is not None
    assert prov.lookup_by_doi("10.1000/x") is None

    bad = ArxivProvider(
        http_client=_mock_client(lambda _r: httpx.Response(200, content=b"<not-xml"))
    )
    with pytest.raises(LiteratureHttpError) as exc:
        bad.search(LiteratureQuery(text="SOAP"))
    assert exc.value.category == LiteratureErrorCategory.INVALID_RESPONSE


def test_openalex_provider_parses_and_reconstructs_abstract() -> None:
    payload = {
        "meta": {"count": 1},
        "results": [
            {
                "id": "https://openalex.org/W999999",
                "title": "AdamW and Optimization",
                "doi": "https://doi.org/10.48550/arXiv.2409.11321",
                "publication_year": 2024,
                "publication_date": "2024-09-17",
                "type": "article",
                "cited_by_count": 12,
                "open_access": {"is_oa": True, "oa_url": "https://arxiv.org/pdf/2409.11321"},
                "abstract_inverted_index": {"Decoupled": [0], "weight": [1], "decay": [2]},
                "authorships": [
                    {
                        "author": {"display_name": "Jane Doe", "orcid": None},
                        "institutions": [{"display_name": "Test Lab", "country_code": "US"}],
                    }
                ],
                "concepts": [{"display_name": "Optimization"}],
                "referenced_works": ["https://openalex.org/W111111"],
            }
        ],
    }
    prov = OpenAlexProvider(
        http_client=_mock_client(
            lambda _r: httpx.Response(200, content=json.dumps(payload).encode())
        )
    )
    papers, meta = prov.search(LiteratureQuery(text="AdamW", year_from=2020))
    assert meta.total_available == 1
    assert papers[0].abstract is not None
    assert papers[0].abstract.text == "Decoupled weight decay"
    assert papers[0].abstract.is_reconstructed is True
    assert papers[0].referenced_ids == ("W111111",)
    assert papers[0].get_identifier(IdentifierScheme.ARXIV) == "2409.11321"


def test_crossref_provider_parses_and_handles_404() -> None:
    payload = {
        "message": {
            "total-results": 1,
            "items": [
                {
                    "DOI": "10.1000/test.1",
                    "title": ["Decoupled Weight Decay"],
                    "author": [{"given": "Ilya", "family": "Loshchilov"}],
                    "issued": {"date-parts": [[2019, 5, 1]]},
                    "container-title": ["ICLR"],
                    "type": "proceedings-article",
                    "is-referenced-by-count": 500,
                }
            ],
        }
    }
    prov = CrossrefProvider(
        http_client=_mock_client(
            lambda _r: httpx.Response(200, content=json.dumps(payload).encode())
        )
    )
    papers, _ = prov.search(LiteratureQuery(text="Decoupled Weight Decay"))
    assert papers[0].get_identifier(IdentifierScheme.DOI) == "10.1000/test.1"
    assert papers[0].venue is not None and papers[0].venue.name == "ICLR"

    miss = CrossrefProvider(http_client=_mock_client(lambda _r: httpx.Response(404)))
    assert miss.lookup_by_doi("10.1000/missing") is None


def test_http_errors_rate_limit_auth_and_outage() -> None:
    calls = {"n": 0}

    def _retry_429(_r: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(429, headers={"Retry-After": "0"})
        return httpx.Response(200, content=b"{}")

    ok = _mock_client(_retry_429, retries=2).get("https://api.openalex.org/works")
    assert ok.status_code == 200
    assert calls["n"] == 2

    with pytest.raises(LiteratureHttpError) as auth_exc:
        _mock_client(lambda _r: httpx.Response(401)).get("https://api.openalex.org/works")
    assert auth_exc.value.category == LiteratureErrorCategory.AUTH_FAILURE

    with pytest.raises(LiteratureHttpError) as out_exc:
        _mock_client(lambda _r: httpx.Response(503), retries=0).get(
            "https://api.openalex.org/works"
        )
    assert out_exc.value.category == LiteratureErrorCategory.PROVIDER_OUTAGE

    with pytest.raises(LiteratureHttpError) as size_exc:
        _mock_client(
            lambda _r: httpx.Response(200, headers={"Content-Length": "99999999"}, content=b"x")
        ).get("https://api.openalex.org/works", max_bytes=1024)
    assert size_exc.value.category == LiteratureErrorCategory.RESOURCE_LIMIT
