"""OpenAlex REST API provider adapter (WP2.6)."""

from __future__ import annotations

import json
import os
from typing import Any

from researchforge.literature.contracts import (
    AuthorAffiliation,
    IdentifierScheme,
    LiteratureErrorCategory,
    LiteratureProvenance,
    LiteratureQuery,
    PaperAbstract,
    PaperAuthor,
    PaperIdentifier,
    ProviderResponseMetadata,
    PublicationVenue,
    ScientificPaper,
)
from researchforge.literature.http import LiteratureHttpError, SafeHttpClient
from researchforge.literature.normalization import (
    NORMALIZATION_VERSION,
    map_publication_type,
    normalize_author_name,
    normalize_doi,
    normalize_openalex_id,
    normalize_publication_date,
    normalize_title,
    normalize_url,
    normalize_venue_name,
    parse_arxiv_id,
    reconstruct_openalex_abstract,
)
from researchforge.literature.providers.base import ProviderCapabilities

OPENALEX_API_URL = "https://api.openalex.org/works"


class OpenAlexProvider:
    """OpenAlex works provider supporting optional env-based API key."""

    name = "openalex"

    def __init__(
        self,
        *,
        http_client: SafeHttpClient | None = None,
        api_key: str | None = None,
        mailto: str | None = None,
    ) -> None:
        self._http = http_client or SafeHttpClient(min_interval_seconds=0.1)
        self._api_key = api_key if api_key is not None else os.getenv("RF_OPENALEX_API_KEY")
        self._mailto = mailto if mailto is not None else os.getenv("RF_OPENALEX_MAILTO")

    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            name=self.name,
            supports_search=True,
            supports_doi_lookup=True,
            supports_id_lookup=True,
            supports_year_filter=True,
            requires_auth=False,
        )

    def _base_params(self) -> dict[str, Any]:
        params: dict[str, Any] = {}
        if self._api_key:
            params["api_key"] = self._api_key
        if self._mailto:
            params["mailto"] = self._mailto
        return params

    def search(
        self, query: LiteratureQuery
    ) -> tuple[list[ScientificPaper], ProviderResponseMetadata]:
        params = self._base_params()
        params["search"] = query.text
        params["per-page"] = min(query.limit, 100)
        params["page"] = (query.offset // max(1, query.limit)) + 1
        filters: list[str] = []
        if query.year_from is not None:
            filters.append(f"from_publication_date:{query.year_from}-01-01")
        if query.year_to is not None:
            filters.append(f"to_publication_date:{query.year_to}-12-31")
        if filters:
            params["filter"] = ",".join(filters)

        resp = self._http.get(OPENALEX_API_URL, params=params)
        data = self._decode_json(resp.content)
        results = data.get("results", [])
        if not isinstance(results, list):
            raise LiteratureHttpError(
                "Invalid OpenAlex response: 'results' is not a list.",
                category=LiteratureErrorCategory.INVALID_RESPONSE,
            )
        papers = [
            p
            for item in results
            if isinstance(item, dict)
            and (p := self._parse_work(item, query=query.text)) is not None
        ]
        meta_raw = data.get("meta")
        meta_obj: dict[str, Any] = meta_raw if isinstance(meta_raw, dict) else {}
        total = meta_obj.get("count") if isinstance(meta_obj.get("count"), int) else None
        meta = ProviderResponseMetadata(
            provider=self.name,
            query=query.text,
            total_available=total,
            returned_count=len(papers),
            latency_ms=resp.latency_ms,
        )
        return papers, meta

    def lookup_by_doi(self, doi: str) -> ScientificPaper | None:
        norm = normalize_doi(doi)
        if not norm:
            return None
        try:
            resp = self._http.get(
                f"{OPENALEX_API_URL}/https://doi.org/{norm}", params=self._base_params()
            )
        except LiteratureHttpError as exc:
            if exc.status_code == 404:
                return None
            raise
        data = self._decode_json(resp.content)
        return self._parse_work(data, query=norm)

    def lookup_by_id(self, identifier: str) -> ScientificPaper | None:
        norm = normalize_openalex_id(identifier)
        if not norm:
            return None
        try:
            resp = self._http.get(f"{OPENALEX_API_URL}/{norm}", params=self._base_params())
        except LiteratureHttpError as exc:
            if exc.status_code == 404:
                return None
            raise
        data = self._decode_json(resp.content)
        return self._parse_work(data, query=norm)

    @staticmethod
    def _decode_json(raw: bytes) -> dict[str, Any]:
        try:
            obj = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise LiteratureHttpError(
                f"Invalid OpenAlex JSON response: {exc}",
                category=LiteratureErrorCategory.INVALID_RESPONSE,
            ) from exc
        if not isinstance(obj, dict):
            raise LiteratureHttpError(
                "Invalid OpenAlex JSON root: expected object.",
                category=LiteratureErrorCategory.INVALID_RESPONSE,
            )
        return obj

    def _parse_work(self, work: dict[str, Any], *, query: str | None) -> ScientificPaper | None:
        raw_title = work.get("title") or work.get("display_name")
        if not isinstance(raw_title, str) or not raw_title.strip():
            return None
        title = raw_title.strip()

        identifiers: list[PaperIdentifier] = []
        oa_id = normalize_openalex_id(work.get("id") if isinstance(work.get("id"), str) else None)
        if oa_id:
            identifiers.append(PaperIdentifier(scheme=IdentifierScheme.OPENALEX, value=oa_id))

        norm_doi = normalize_doi(work.get("doi") if isinstance(work.get("doi"), str) else None)
        if norm_doi:
            identifiers.append(PaperIdentifier(scheme=IdentifierScheme.DOI, value=norm_doi))
            if norm_doi.startswith("10.48550/arxiv."):
                ax_base, ax_ver = parse_arxiv_id(norm_doi.split("10.48550/arxiv.", 1)[1])
                if ax_base:
                    identifiers.append(
                        PaperIdentifier(
                            scheme=IdentifierScheme.ARXIV, value=ax_base, version=ax_ver
                        )
                    )

        authors: list[PaperAuthor] = []
        for auth in work.get("authorships", []) or []:
            if not isinstance(auth, dict):
                continue
            author_raw = auth.get("author")
            author_obj: dict[str, Any] = author_raw if isinstance(author_raw, dict) else {}
            name = author_obj.get("display_name")
            if not isinstance(name, str) or not name.strip():
                continue
            affs = tuple(
                AuthorAffiliation(
                    name=inst["display_name"].strip(),
                    ror_id=inst.get("ror") if isinstance(inst.get("ror"), str) else None,
                    country=inst.get("country_code")
                    if isinstance(inst.get("country_code"), str)
                    else None,
                )
                for inst in (auth.get("institutions") or [])
                if isinstance(inst, dict)
                and isinstance(inst.get("display_name"), str)
                and inst["display_name"].strip()
            )
            authors.append(
                PaperAuthor(
                    name=name.strip(),
                    normalized_name=normalize_author_name(name),
                    orcid=author_obj.get("orcid")
                    if isinstance(author_obj.get("orcid"), str)
                    else None,
                    affiliations=affs,
                )
            )

        primary_raw = work.get("primary_location")
        primary_loc: dict[str, Any] = primary_raw if isinstance(primary_raw, dict) else {}
        source_raw = primary_loc.get("source")
        source: dict[str, Any] = source_raw if isinstance(source_raw, dict) else {}
        venue_name = source.get("display_name")
        venue = (
            PublicationVenue(
                name=venue_name.strip(),
                normalized_name=normalize_venue_name(venue_name),
                venue_type=source.get("type") if isinstance(source.get("type"), str) else None,
                issn=source.get("issn_l") if isinstance(source.get("issn_l"), str) else None,
            )
            if isinstance(venue_name, str) and venue_name.strip()
            else None
        )

        pub_date = normalize_publication_date(
            iso=work.get("publication_date")
            if isinstance(work.get("publication_date"), str)
            else None,
            year=work.get("publication_year")
            if isinstance(work.get("publication_year"), int)
            else None,
        )

        inv_idx = work.get("abstract_inverted_index")
        abs_text = reconstruct_openalex_abstract(inv_idx) if isinstance(inv_idx, dict) else None
        abstract = (
            PaperAbstract(text=abs_text, source_provider=self.name, is_reconstructed=True)
            if abs_text
            else None
        )

        oa_raw = work.get("open_access")
        oa_info: dict[str, Any] = oa_raw if isinstance(oa_raw, dict) else {}
        is_oa = oa_info.get("is_oa") if isinstance(oa_info.get("is_oa"), bool) else None
        pdf_url = normalize_url(
            oa_info.get("oa_url") if isinstance(oa_info.get("oa_url"), str) else None
        )

        topics = tuple(
            t["display_name"].strip()
            for t in (work.get("concepts") or [])
            if isinstance(t, dict)
            and isinstance(t.get("display_name"), str)
            and t["display_name"].strip()
        )
        refs = tuple(
            norm_ref
            for ref in (work.get("referenced_works") or [])
            if isinstance(ref, str) and (norm_ref := normalize_openalex_id(ref))
        )
        cited_by = (
            work.get("cited_by_count") if isinstance(work.get("cited_by_count"), int) else None
        )

        prov = LiteratureProvenance(
            provider=self.name,
            provider_record_id=oa_id or norm_doi or title[:64],
            source_url=normalize_url(work.get("id") if isinstance(work.get("id"), str) else None),
            query=query,
            normalization_version=NORMALIZATION_VERSION,
            license_tag=primary_loc.get("license")
            if isinstance(primary_loc.get("license"), str)
            else None,
        )
        return ScientificPaper(
            title=title,
            normalized_title=normalize_title(title),
            publication_type=map_publication_type(
                work.get("type") if isinstance(work.get("type"), str) else None
            ),
            identifiers=tuple(identifiers),
            authors=tuple(authors),
            venue=venue,
            publication_date=pub_date,
            abstract=abstract,
            topics=topics,
            referenced_ids=refs,
            citation_count=cited_by,
            is_open_access=is_oa,
            open_access_pdf_url=pdf_url,
            source_url=normalize_url(work.get("id") if isinstance(work.get("id"), str) else None),
            provenance=(prov,),
        )
