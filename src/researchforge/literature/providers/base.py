"""Provider-independent scientific literature adapter protocol (WP2.4)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from researchforge.literature.contracts import (
    LiteratureQuery,
    ProviderResponseMetadata,
    ScientificPaper,
)


@dataclass(frozen=True, slots=True)
class ProviderCapabilities:
    name: str
    supports_search: bool = True
    supports_doi_lookup: bool = False
    supports_id_lookup: bool = True
    supports_year_filter: bool = False
    requires_auth: bool = False


class LiteratureProvider(Protocol):
    """Common contract for scientific publication metadata providers."""

    def capabilities(self) -> ProviderCapabilities: ...

    def search(
        self, query: LiteratureQuery
    ) -> tuple[list[ScientificPaper], ProviderResponseMetadata]: ...

    def lookup_by_doi(self, doi: str) -> ScientificPaper | None: ...

    def lookup_by_id(self, identifier: str) -> ScientificPaper | None: ...
