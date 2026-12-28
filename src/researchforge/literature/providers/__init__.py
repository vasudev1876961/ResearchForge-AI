"""Scientific literature provider adapters."""

from researchforge.literature.providers.arxiv import ArxivProvider
from researchforge.literature.providers.base import LiteratureProvider, ProviderCapabilities
from researchforge.literature.providers.crossref import CrossrefProvider
from researchforge.literature.providers.openalex import OpenAlexProvider

__all__ = [
    "ArxivProvider",
    "CrossrefProvider",
    "LiteratureProvider",
    "OpenAlexProvider",
    "ProviderCapabilities",
]
