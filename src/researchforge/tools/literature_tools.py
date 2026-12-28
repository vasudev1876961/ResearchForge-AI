"""Typed deterministic research and literature tool wrappers (WP3.15, WP3.16)."""

from __future__ import annotations

from pydantic import BaseModel, Field

from researchforge.literature.query_builder import StructuredLiteratureQuery
from researchforge.literature.storage import LiteratureStore
from researchforge.tools.contracts import (
    RegisteredTool,
    ToolDefinition,
    ToolPermission,
    ToolRiskLevel,
)
from researchforge.tools.registry import ToolRegistry


class ObjectiveCheckInput(BaseModel):
    statement: str = Field(min_length=1, max_length=4000)


class ObjectiveCheckOutput(BaseModel):
    valid: bool
    word_count: int
    issues: list[str]
    ambiguous_terms: list[str]


class QueryBuildInput(BaseModel):
    text: str = Field(min_length=1, max_length=1000)
    domain: str | None = None
    phrases: list[str] = Field(default_factory=list)
    excluded_terms: list[str] = Field(default_factory=list)


class QueryBuildOutput(BaseModel):
    arxiv_query: str
    openalex_query: str
    crossref_query: str
    ambiguous_terms: list[str]


class LocalRetrieveInput(BaseModel):
    query: str = Field(min_length=1, max_length=500)
    limit: int = Field(default=5, ge=1, le=25)
    collection_id: str | None = None


class LocalRetrieveOutput(BaseModel):
    hit_count: int
    hits: list[dict[str, object]]


class ListCollectionsInput(BaseModel):
    pass


class ListCollectionsOutput(BaseModel):
    collections: list[dict[str, str]]


def register_default_tools(
    registry: ToolRegistry,
    *,
    literature_store: LiteratureStore | None = None,
) -> None:
    """Register core deterministic research tools and optional local literature tools."""

    def _check_objective(inp: ObjectiveCheckInput) -> ObjectiveCheckOutput:
        words = inp.statement.split()
        issues: list[str] = []
        if len(words) < 5:
            issues.append("Objective is very short; specify methods, target task, or metrics.")
        q = StructuredLiteratureQuery(raw_text=inp.statement)
        return ObjectiveCheckOutput(
            valid=len(issues) == 0,
            word_count=len(words),
            issues=issues,
            ambiguous_terms=list(q.ambiguous_terms_detected),
        )

    registry.register(
        RegisteredTool(
            definition=ToolDefinition(
                name="research.validate_objective",
                description=(
                    "Deterministically validate a research objective and detect ambiguous terms."
                ),
                permissions=(ToolPermission.READ_METADATA,),
                risk_level=ToolRiskLevel.LOW,
                is_read_only=True,
            ),
            input_schema=ObjectiveCheckInput,
            output_schema=ObjectiveCheckOutput,
            handler=_check_objective,
        )
    )

    def _build_query(inp: QueryBuildInput) -> QueryBuildOutput:
        sq = StructuredLiteratureQuery(
            raw_text=inp.text,
            domain=inp.domain,
            phrases=tuple(inp.phrases),
            excluded_terms=tuple(inp.excluded_terms),
        )
        return QueryBuildOutput(
            arxiv_query=sq.to_arxiv_query(),
            openalex_query=sq.to_openalex_query(),
            crossref_query=sq.to_crossref_query(),
            ambiguous_terms=list(sq.ambiguous_terms_detected),
        )

    registry.register(
        RegisteredTool(
            definition=ToolDefinition(
                name="literature.build_query",
                description="Construct domain-aware arXiv, OpenAlex, and Crossref search queries.",
                permissions=(ToolPermission.READ_METADATA,),
                risk_level=ToolRiskLevel.LOW,
                is_read_only=True,
            ),
            input_schema=QueryBuildInput,
            output_schema=QueryBuildOutput,
            handler=_build_query,
        )
    )

    if literature_store is not None:

        def _retrieve_local(inp: LocalRetrieveInput) -> LocalRetrieveOutput:
            hits = literature_store.search_papers_lexical(
                inp.query, limit=inp.limit, collection_id=inp.collection_id
            )
            return LocalRetrieveOutput(
                hit_count=len(hits),
                hits=[h.model_dump(mode="json") for h in hits],
            )

        def _list_collections(_inp: ListCollectionsInput) -> ListCollectionsOutput:
            cols = literature_store.list_collections()
            return ListCollectionsOutput(
                collections=[{"collection_id": c.collection_id, "name": c.name} for c in cols]
            )

        registry.register(
            RegisteredTool(
                definition=ToolDefinition(
                    name="literature.retrieve_local",
                    description="Run local SQLite FTS5/BM25 lexical search over indexed papers.",
                    permissions=(ToolPermission.READ_METADATA,),
                    risk_level=ToolRiskLevel.LOW,
                    is_read_only=True,
                ),
                input_schema=LocalRetrieveInput,
                output_schema=LocalRetrieveOutput,
                handler=_retrieve_local,
            )
        )
        registry.register(
            RegisteredTool(
                definition=ToolDefinition(
                    name="collection.list",
                    description="List local research collections.",
                    permissions=(ToolPermission.READ_METADATA,),
                    risk_level=ToolRiskLevel.LOW,
                    is_read_only=True,
                ),
                input_schema=ListCollectionsInput,
                output_schema=ListCollectionsOutput,
                handler=_list_collections,
            )
        )
