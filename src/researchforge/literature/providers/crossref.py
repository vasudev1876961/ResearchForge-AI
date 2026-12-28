"""Crossref REST API provider adapter (WP2.7)."""

from __future__ import annotations

import json
import os
from typing import Any
from urllib.parse import quote

from researchforge.literature.contracts import (
    IdentifierScheme,
    LiteratureErrorCategory,
    LiteratureProvenance,
    LiteratureQuery,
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
    normalize_publication_date,
    normalize_title,
    normalize_url,
    normalize_venue_name,
)
from researchforge.literature.providers.base import ProviderCapabilities

CROSSREF_API_URL = "https://api.crossref.org/works"


class CrossrefProvider:
    """Crossref bibliographic metadata provider (DOI resolution ≠ claim truth)."""

    name = "crossref"

    def __init__(
        self,
        *,
        http_client: SafeHttpClient | None = None,
        mailto: str | None = None,
    ) -> None:
        self._http = http_client or SafeHttpClient(min_interval_seconds=0.1)
        self._mailto = mailto if mailto is not None else os.getenv("RF_CROSSREF_MAILTO")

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
        return {"mailto": self._mailto} if self._mailto else {}

    def search(
        self, query: LiteratureQuery
    ) -> tuple[list[ScientificPaper], ProviderResponseMetadata]:
        params = self._base_params()
        params["query"] = query.text
        params["rows"] = min(query.limit, 100)
        params["offset"] = query.offset
        filters: list[str] = []
        if query.year_from is not None:
            filters.append(f"from-pub-date:{query.year_from}")
        if query.year_to is not None:
            filters.append(f"until-pub-date:{query.year_to}")
        if filters:
            params["filter"] = ",".join(filters)

        resp = self._http.get(CROSSREF_API_URL, params=params)
        msg = self._extract_message(resp.content)
        items = msg.get("items", [])
        if not isinstance(items, list):
            raise LiteratureHttpError(
                "Invalid Crossref response: 'items' is not a list.",
                category=LiteratureErrorCategory.INVALID_RESPONSE,
            )
        papers = [
            p
            for item in items
            if isinstance(item, dict)
            and (p := self._parse_item(item, query=query.text)) is not None
        ]
        total = msg.get("total-results") if isinstance(msg.get("total-results"), int) else None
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
                f"{CROSSREF_API_URL}/{quote(norm, safe='')}", params=self._base_params()
            )
        except LiteratureHttpError as exc:
            if exc.status_code == 404:
                return None
            raise
        msg = self._extract_message(resp.content)
        return self._parse_item(msg, query=norm)

    def lookup_by_id(self, identifier: str) -> ScientificPaper | None:
        return self.lookup_by_doi(identifier)

    @staticmethod
    def _extract_message(raw: bytes) -> dict[str, Any]:
        try:
            obj = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise LiteratureHttpError(
                f"Invalid Crossref JSON response: {exc}",
                category=LiteratureErrorCategory.INVALID_RESPONSE,
            ) from exc
        message = obj.get("message")
        if not isinstance(message, dict):
            raise LiteratureHttpError(
                "Invalid Crossref JSON envelope: missing 'message' object.",
                category=LiteratureErrorCategory.INVALID_RESPONSE,
            )
        return message

    def _parse_item(self, item: dict[str, Any], *, query: str | None) -> ScientificPaper | None:
        titles = item.get("title")
        title = (
            titles[0].strip()
            if isinstance(titles, list) and titles and isinstance(titles[0], str)
            else ""
        )
        if not title:
            return None

        norm_doi = normalize_doi(item.get("DOI") if isinstance(item.get("DOI"), str) else None)
        identifiers = (
            (PaperIdentifier(scheme=IdentifierScheme.DOI, value=norm_doi),) if norm_doi else ()
        )

        authors: list[PaperAuthor] = []
        for auth in item.get("author") or []:
            if not isinstance(auth, dict):
                continue
            parts = [
                str(auth.get(k)).strip()
                for k in ("given", "family")
                if isinstance(auth.get(k), str) and str(auth.get(k)).strip()
            ]
            name = " ".join(parts)
            if name:
                authors.append(
                    PaperAuthor(
                        name=name,
                        normalized_name=normalize_author_name(name),
                        orcid=auth.get("ORCID") if isinstance(auth.get("ORCID"), str) else None,
                    )
                )

        date_parts = None
        for key in ("published-print", "published-online", "issued", "created"):
            dobj = item.get(key)
            if isinstance(dobj, dict) and isinstance(dobj.get("date-parts"), list):
                dp = dobj["date-parts"]
                if dp and isinstance(dp[0], list) and dp[0]:
                    date_parts = dp[0]
                    break
        pub_date = None
        if date_parts:
            y = date_parts[0] if len(date_parts) > 0 and isinstance(date_parts[0], int) else None
            m = date_parts[1] if len(date_parts) > 1 and isinstance(date_parts[1], int) else None
            d = date_parts[2] if len(date_parts) > 2 and isinstance(date_parts[2], int) else None
            pub_date = normalize_publication_date(year=y, month=m, day=d)

        container = item.get("container-title")
        venue_name = (
            container[0].strip()
            if isinstance(container, list) and container and isinstance(container[0], str)
            else None
        )
        venue = (
            PublicationVenue(
                name=venue_name,
                normalized_name=normalize_venue_name(venue_name),
            )
            if venue_name
            else None
        )

        refs = tuple(
            ref_doi
            for ref in (item.get("reference") or [])
            if isinstance(ref, dict)
            and isinstance(ref.get("DOI"), str)
            and (ref_doi := normalize_doi(ref["DOI"]))
        )
        cited_by = (
            item.get("is-referenced-by-count")
            if isinstance(item.get("is-referenced-by-count"), int)
            else None
        )
        prov = LiteratureProvenance(
            provider=self.name,
            provider_record_id=norm_doi or title[:64],
            source_url=normalize_url(item.get("URL") if isinstance(item.get("URL"), str) else None),
            query=query,
            normalization_version=NORMALIZATION_VERSION,
        )
        return ScientificPaper(
            title=title,
            normalized_title=normalize_title(title),
            publication_type=map_publication_type(
                item.get("type") if isinstance(item.get("type"), str) else None
            ),
            identifiers=identifiers,
            authors=tuple(authors),
            venue=venue,
            publication_date=pub_date,
            referenced_ids=refs,
            citation_count=cited_by,
            source_url=normalize_url(item.get("URL") if isinstance(item.get("URL"), str) else None),
            provenance=(prov,),
        )
