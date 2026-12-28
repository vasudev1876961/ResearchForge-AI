"""arXiv Atom API provider adapter (WP2.5)."""

from __future__ import annotations

import xml.etree.ElementTree as ET

from researchforge.literature.contracts import (
    IdentifierScheme,
    LiteratureErrorCategory,
    LiteratureProvenance,
    LiteratureQuery,
    PaperAbstract,
    PaperAuthor,
    PaperIdentifier,
    ProviderResponseMetadata,
    PublicationType,
    ScientificPaper,
)
from researchforge.literature.http import LiteratureHttpError, SafeHttpClient
from researchforge.literature.normalization import (
    NORMALIZATION_VERSION,
    normalize_author_name,
    normalize_doi,
    normalize_publication_date,
    normalize_title,
    normalize_url,
    normalize_whitespace,
    parse_arxiv_id,
)
from researchforge.literature.providers.base import ProviderCapabilities

ARXIV_API_URL = "https://export.arxiv.org/api/query"
_NS = {
    "atom": "http://www.w3.org/2005/Atom",
    "arxiv": "http://arxiv.org/schemas/atom",
    "opensearch": "http://a9.com/-/spec/opensearch/1.1/",
}


class ArxivProvider:
    """arXiv provider respecting API rate limits (~3s recommended for live calls)."""

    name = "arxiv"

    def __init__(
        self,
        *,
        http_client: SafeHttpClient | None = None,
        min_interval_seconds: float = 3.0,
    ) -> None:
        self._owns_client = http_client is None
        self._http = http_client or SafeHttpClient(min_interval_seconds=min_interval_seconds)

    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            name=self.name,
            supports_search=True,
            supports_doi_lookup=False,
            supports_id_lookup=True,
            supports_year_filter=False,
            requires_auth=False,
        )

    def search(
        self, query: LiteratureQuery
    ) -> tuple[list[ScientificPaper], ProviderResponseMetadata]:
        params = {
            "search_query": f"all:{query.text}",
            "start": query.offset,
            "max_results": query.limit,
        }
        resp = self._http.get(ARXIV_API_URL, params=params)
        papers, total = self._parse_feed(resp.content, query=query.text)
        if query.year_from is not None or query.year_to is not None:
            papers = [
                p
                for p in papers
                if p.publication_date
                and p.publication_date.year is not None
                and (query.year_from is None or p.publication_date.year >= query.year_from)
                and (query.year_to is None or p.publication_date.year <= query.year_to)
            ]
        meta = ProviderResponseMetadata(
            provider=self.name,
            query=query.text,
            total_available=total,
            returned_count=len(papers),
            latency_ms=resp.latency_ms,
        )
        return papers, meta

    def lookup_by_doi(self, doi: str) -> ScientificPaper | None:
        _ = doi
        return None

    def lookup_by_id(self, identifier: str) -> ScientificPaper | None:
        base, version = parse_arxiv_id(identifier)
        if not base:
            return None
        id_query = f"{base}{version}" if version else base
        resp = self._http.get(ARXIV_API_URL, params={"id_list": id_query, "max_results": 1})
        papers, _ = self._parse_feed(resp.content, query=id_query)
        return papers[0] if papers else None

    def _parse_feed(
        self, raw_xml: bytes, *, query: str | None = None
    ) -> tuple[list[ScientificPaper], int | None]:
        try:
            root = ET.fromstring(raw_xml)
        except ET.ParseError as exc:
            raise LiteratureHttpError(
                f"Invalid arXiv Atom XML response: {exc}",
                category=LiteratureErrorCategory.INVALID_RESPONSE,
            ) from exc

        total_el = root.find("opensearch:totalResults", _NS)
        total: int | None = None
        if total_el is not None and total_el.text and total_el.text.strip().isdigit():
            total = int(total_el.text.strip())

        papers: list[ScientificPaper] = []
        for entry in root.findall("atom:entry", _NS):
            paper = self._parse_entry(entry, query=query)
            if paper is not None:
                papers.append(paper)
        return papers, total

    def _parse_entry(self, entry: ET.Element, *, query: str | None) -> ScientificPaper | None:
        title_el = entry.find("atom:title", _NS)
        id_el = entry.find("atom:id", _NS)
        if title_el is None or not title_el.text or id_el is None or not id_el.text:
            return None
        title = normalize_whitespace(title_el.text)
        if not title or title.lower() == "error":
            return None

        raw_id = id_el.text.strip()
        base_id, version = parse_arxiv_id(raw_id)
        identifiers: list[PaperIdentifier] = []
        if base_id:
            identifiers.append(
                PaperIdentifier(scheme=IdentifierScheme.ARXIV, value=base_id, version=version)
            )
        doi_el = entry.find("arxiv:doi", _NS)
        if doi_el is not None and doi_el.text:
            norm_doi = normalize_doi(doi_el.text)
            if norm_doi:
                identifiers.append(PaperIdentifier(scheme=IdentifierScheme.DOI, value=norm_doi))

        authors: list[PaperAuthor] = []
        for author_el in entry.findall("atom:author", _NS):
            name_el = author_el.find("atom:name", _NS)
            if name_el is not None and name_el.text:
                name = normalize_whitespace(name_el.text)
                if name:
                    authors.append(
                        PaperAuthor(name=name, normalized_name=normalize_author_name(name))
                    )

        summary_el = entry.find("atom:summary", _NS)
        abstract = (
            PaperAbstract(text=normalize_whitespace(summary_el.text), source_provider=self.name)
            if summary_el is not None and summary_el.text and summary_el.text.strip()
            else None
        )

        pub_el = entry.find("atom:published", _NS)
        pub_date = normalize_publication_date(
            iso=pub_el.text.strip() if pub_el is not None and pub_el.text else None
        )

        topics = tuple(
            cat.attrib["term"]
            for cat in entry.findall("atom:category", _NS)
            if "term" in cat.attrib and cat.attrib["term"].strip()
        )

        pdf_url: str | None = None
        for link in entry.findall("atom:link", _NS):
            if link.attrib.get("title") == "pdf" or link.attrib.get("type") == "application/pdf":
                pdf_url = normalize_url(link.attrib.get("href"))
                break

        prov = LiteratureProvenance(
            provider=self.name,
            provider_record_id=f"{base_id}{version or ''}" if base_id else raw_id,
            source_url=normalize_url(raw_id),
            query=query,
            normalization_version=NORMALIZATION_VERSION,
        )
        return ScientificPaper(
            title=title,
            normalized_title=normalize_title(title),
            publication_type=PublicationType.PREPRINT,
            version=version,
            identifiers=tuple(identifiers),
            authors=tuple(authors),
            publication_date=pub_date,
            abstract=abstract,
            topics=topics,
            is_open_access=True,
            open_access_pdf_url=pdf_url,
            source_url=normalize_url(raw_id),
            provenance=(prov,),
        )
