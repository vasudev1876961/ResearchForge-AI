"""Versioned SQLite migration (1.0.0 -> 2.0.0) & literature repository (WP2.17, WP2.18)."""

from __future__ import annotations

import json
import re
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from researchforge.core.errors import DuplicateRecordError, RecordNotFoundError, StorageError
from researchforge.core.models import utc_now
from researchforge.literature.chunking import chunk_to_evidence
from researchforge.literature.contracts import (
    CitationResolutionResult,
    DocumentChunk,
    DocumentReference,
    DocumentSection,
    EdgeProvenanceKind,
    GraphEdgeType,
    GraphNodeType,
    IdentifierScheme,
    KnowledgeGraphEdge,
    KnowledgeGraphNode,
    LiteratureProvenance,
    PaperAbstract,
    PaperAuthor,
    PaperIdentifier,
    PublicationDate,
    PublicationType,
    PublicationVenue,
    ResearchCollection,
    RetrievalResult,
    RetrievalStrategy,
    ScientificPaper,
)

LITERATURE_SCHEMA_VERSION = "2.0.0"

_PHASE2_DDL: tuple[str, ...] = (
    """
    CREATE TABLE IF NOT EXISTS papers (
        paper_id TEXT PRIMARY KEY,
        title TEXT NOT NULL,
        normalized_title TEXT NOT NULL,
        publication_type TEXT NOT NULL,
        version TEXT,
        venue_json TEXT,
        pub_year INTEGER,
        pub_month INTEGER,
        pub_day INTEGER,
        pub_iso TEXT,
        abstract_text TEXT,
        abstract_provider TEXT,
        abstract_reconstructed INTEGER NOT NULL DEFAULT 0,
        authors_json TEXT NOT NULL DEFAULT '[]',
        topics_json TEXT NOT NULL DEFAULT '[]',
        referenced_ids_json TEXT NOT NULL DEFAULT '[]',
        citation_count INTEGER,
        is_open_access INTEGER,
        open_access_pdf_url TEXT,
        source_url TEXT,
        provenance_json TEXT NOT NULL DEFAULT '[]',
        schema_version TEXT NOT NULL,
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS paper_identifiers (
        paper_id TEXT NOT NULL,
        scheme TEXT NOT NULL,
        value TEXT NOT NULL,
        version TEXT,
        PRIMARY KEY (paper_id, scheme, value),
        FOREIGN KEY (paper_id) REFERENCES papers(paper_id) ON DELETE CASCADE
    )
    """,
    "CREATE INDEX IF NOT EXISTS ix_paper_ident_lookup ON paper_identifiers(scheme, value)",
    """
    CREATE TABLE IF NOT EXISTS documents (
        document_id TEXT PRIMARY KEY,
        paper_id TEXT,
        artifact_sha256 TEXT NOT NULL,
        size_bytes INTEGER NOT NULL,
        media_type TEXT NOT NULL,
        source_url TEXT,
        page_count INTEGER,
        extraction_status TEXT NOT NULL,
        parser_name TEXT NOT NULL,
        parser_version TEXT NOT NULL,
        extraction_errors_json TEXT NOT NULL DEFAULT '[]',
        acquired_at TEXT NOT NULL,
        FOREIGN KEY (paper_id) REFERENCES papers(paper_id) ON DELETE SET NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS document_sections (
        section_id TEXT PRIMARY KEY,
        document_id TEXT NOT NULL,
        heading TEXT NOT NULL,
        canonical_name TEXT,
        start_page INTEGER NOT NULL,
        end_page INTEGER NOT NULL,
        text TEXT NOT NULL,
        confidence REAL NOT NULL,
        FOREIGN KEY (document_id) REFERENCES documents(document_id) ON DELETE CASCADE
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS document_chunks (
        chunk_id TEXT PRIMARY KEY,
        document_id TEXT NOT NULL,
        paper_id TEXT,
        section_name TEXT,
        page_start INTEGER NOT NULL,
        page_end INTEGER NOT NULL,
        char_start INTEGER,
        char_end INTEGER,
        text TEXT NOT NULL,
        normalized_text TEXT NOT NULL,
        text_sha256 TEXT NOT NULL,
        chunk_strategy TEXT NOT NULL,
        FOREIGN KEY (document_id) REFERENCES documents(document_id) ON DELETE CASCADE
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS citation_resolutions (
        resolution_id TEXT PRIMARY KEY,
        raw_citation TEXT NOT NULL,
        status TEXT NOT NULL,
        matched_paper_id TEXT,
        providers_checked_json TEXT NOT NULL DEFAULT '[]',
        conflicts_json TEXT NOT NULL DEFAULT '[]',
        note TEXT NOT NULL DEFAULT '',
        resolved_at TEXT NOT NULL,
        FOREIGN KEY (matched_paper_id) REFERENCES papers(paper_id) ON DELETE SET NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS research_collections (
        collection_id TEXT PRIMARY KEY,
        name TEXT NOT NULL UNIQUE,
        description TEXT NOT NULL DEFAULT '',
        objective TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS collection_papers (
        collection_id TEXT NOT NULL,
        paper_id TEXT NOT NULL,
        added_at TEXT NOT NULL,
        PRIMARY KEY (collection_id, paper_id),
        FOREIGN KEY (collection_id)
            REFERENCES research_collections(collection_id) ON DELETE CASCADE,
        FOREIGN KEY (paper_id) REFERENCES papers(paper_id) ON DELETE RESTRICT
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS kg_nodes (
        node_id TEXT PRIMARY KEY,
        node_type TEXT NOT NULL,
        label TEXT NOT NULL,
        properties_json TEXT NOT NULL DEFAULT '{}'
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS kg_edges (
        source_id TEXT NOT NULL,
        target_id TEXT NOT NULL,
        edge_type TEXT NOT NULL,
        provenance_kind TEXT NOT NULL,
        source_provider TEXT NOT NULL,
        properties_json TEXT NOT NULL DEFAULT '{}',
        PRIMARY KEY (source_id, target_id, edge_type, source_provider),
        FOREIGN KEY (source_id) REFERENCES kg_nodes(node_id) ON DELETE CASCADE,
        FOREIGN KEY (target_id) REFERENCES kg_nodes(node_id) ON DELETE CASCADE
    )
    """,
)

_FTS_TOKEN_RE = re.compile(r"[A-Za-z0-9_]+")


def sanitize_fts_query(query: str) -> str:
    """Convert arbitrary text into a safe FTS5 MATCH query preventing syntax/SQL errors."""
    tokens = _FTS_TOKEN_RE.findall(query)
    if not tokens:
        return ""
    return " ".join(f'"{tok}"' for tok in tokens[:32])


def _configure_pragmas(dbapi_connection: object, _conn_record: object) -> None:
    if isinstance(dbapi_connection, sqlite3.Connection):
        cur = dbapi_connection.cursor()
        cur.execute("PRAGMA foreign_keys=ON;")
        cur.execute("PRAGMA journal_mode=WAL;")
        cur.execute("PRAGMA busy_timeout=5000;")
        cur.close()


def _parse_iso_utc(raw: str) -> datetime:
    dt = datetime.fromisoformat(raw)
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


class LiteratureStore:
    """Non-destructive Phase 2 extension over the Phase 1 SQLite database."""

    def __init__(self, db_path: Path) -> None:
        self._db_path = db_path
        self._engine: Engine | None = None
        self._fts5_available = False

    @property
    def fts5_available(self) -> bool:
        return self._fts5_available

    def initialize(self) -> None:
        """Apply additive v2.0.0 schema migration preserving existing Phase 1 tables."""
        try:
            self._db_path.parent.mkdir(parents=True, exist_ok=True)
            url = f"sqlite:///{self._db_path.resolve().as_posix()}"
            self._engine = create_engine(url, future=True, pool_pre_ping=True)
            event.listen(self._engine, "connect", _configure_pragmas)
            with self._engine.begin() as conn:
                conn.execute(
                    text(
                        "CREATE TABLE IF NOT EXISTS schema_meta ("
                        "key TEXT PRIMARY KEY, value TEXT NOT NULL, updated_at TEXT NOT NULL)"
                    )
                )
                for ddl in _PHASE2_DDL:
                    conn.execute(text(ddl))
                # Probe SQLite FTS5 availability and create lexical index tables.
                try:
                    conn.execute(
                        text(
                            "CREATE VIRTUAL TABLE IF NOT EXISTS papers_fts USING fts5("
                            "paper_id UNINDEXED, title, abstract, authors, topics)"
                        )
                    )
                    conn.execute(
                        text(
                            "CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5("
                            "chunk_id UNINDEXED, document_id UNINDEXED, paper_id UNINDEXED, "
                            "section_name, content)"
                        )
                    )
                    self._fts5_available = True
                except SQLAlchemyError:
                    self._fts5_available = False

                conn.execute(
                    text(
                        "INSERT INTO schema_meta(key, value, updated_at) "
                        "VALUES ('schema_version', :ver, :ts) "
                        "ON CONFLICT(key) DO UPDATE SET value = :ver, updated_at = :ts"
                    ),
                    {"ver": LITERATURE_SCHEMA_VERSION, "ts": utc_now().isoformat()},
                )
        except (OSError, SQLAlchemyError) as exc:
            raise StorageError(f"Literature schema migration failed: {exc}") from exc

    def close(self) -> None:
        if self._engine is not None:
            self._engine.dispose()
            self._engine = None

    def _require_engine(self) -> Engine:
        if self._engine is None:
            raise StorageError("LiteratureStore is not initialized.")
        return self._engine

    def get_schema_version(self) -> str:
        with self._require_engine().connect() as conn:
            row = conn.execute(
                text("SELECT value FROM schema_meta WHERE key = 'schema_version'")
            ).fetchone()
            return str(row[0]) if row else "unknown"

    # --- Papers ---

    def upsert_paper(self, paper: ScientificPaper) -> ScientificPaper:
        eng = self._require_engine()
        with eng.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO papers("
                    "paper_id, title, normalized_title, publication_type, version, venue_json, "
                    "pub_year, pub_month, pub_day, pub_iso, abstract_text, abstract_provider, "
                    "abstract_reconstructed, authors_json, topics_json, referenced_ids_json, "
                    "citation_count, is_open_access, open_access_pdf_url, source_url, "
                    "provenance_json, schema_version, created_at"
                    ") VALUES ("
                    ":paper_id, :title, :normalized_title, :publication_type, :version, "
                    ":venue_json, :pub_year, :pub_month, :pub_day, :pub_iso, :abstract_text, "
                    ":abstract_provider, :abstract_reconstructed, :authors_json, :topics_json, "
                    ":referenced_ids_json, :citation_count, :is_open_access, :open_access_pdf_url, "
                    ":source_url, :provenance_json, :schema_version, :created_at"
                    ") ON CONFLICT(paper_id) DO UPDATE SET "
                    "title=excluded.title, venue_json=excluded.venue_json, "
                    "abstract_text=excluded.abstract_text, authors_json=excluded.authors_json, "
                    "topics_json=excluded.topics_json, citation_count=excluded.citation_count, "
                    "provenance_json=excluded.provenance_json"
                ),
                {
                    "paper_id": paper.paper_id,
                    "title": paper.title,
                    "normalized_title": paper.normalized_title,
                    "publication_type": str(paper.publication_type),
                    "version": paper.version,
                    "venue_json": json.dumps(paper.venue.model_dump(mode="json"))
                    if paper.venue
                    else None,
                    "pub_year": paper.publication_date.year if paper.publication_date else None,
                    "pub_month": paper.publication_date.month if paper.publication_date else None,
                    "pub_day": paper.publication_date.day if paper.publication_date else None,
                    "pub_iso": paper.publication_date.iso if paper.publication_date else None,
                    "abstract_text": paper.abstract.text if paper.abstract else None,
                    "abstract_provider": paper.abstract.source_provider if paper.abstract else None,
                    "abstract_reconstructed": int(paper.abstract.is_reconstructed)
                    if paper.abstract
                    else 0,
                    "authors_json": json.dumps([a.model_dump(mode="json") for a in paper.authors]),
                    "topics_json": json.dumps(list(paper.topics)),
                    "referenced_ids_json": json.dumps(list(paper.referenced_ids)),
                    "citation_count": paper.citation_count,
                    "is_open_access": int(paper.is_open_access)
                    if paper.is_open_access is not None
                    else None,
                    "open_access_pdf_url": paper.open_access_pdf_url,
                    "source_url": paper.source_url,
                    "provenance_json": json.dumps(
                        [p.model_dump(mode="json") for p in paper.provenance]
                    ),
                    "schema_version": paper.schema_version,
                    "created_at": utc_now().isoformat(),
                },
            )
            conn.execute(
                text("DELETE FROM paper_identifiers WHERE paper_id = :pid"),
                {"pid": paper.paper_id},
            )
            for ident in paper.identifiers:
                conn.execute(
                    text(
                        "INSERT OR IGNORE INTO paper_identifiers(paper_id, scheme, value, version) "
                        "VALUES (:pid, :scheme, :value, :version)"
                    ),
                    {
                        "pid": paper.paper_id,
                        "scheme": str(ident.scheme),
                        "value": ident.value,
                        "version": ident.version,
                    },
                )
            if self._fts5_available:
                conn.execute(
                    text("DELETE FROM papers_fts WHERE paper_id = :pid"),
                    {"pid": paper.paper_id},
                )
                conn.execute(
                    text(
                        "INSERT INTO papers_fts(paper_id, title, abstract, authors, topics) "
                        "VALUES (:pid, :title, :abstract, :authors, :topics)"
                    ),
                    {
                        "pid": paper.paper_id,
                        "title": paper.title,
                        "abstract": paper.abstract.text if paper.abstract else "",
                        "authors": " ".join(a.name for a in paper.authors),
                        "topics": " ".join(paper.topics),
                    },
                )
        return paper

    def get_paper(self, paper_id: str) -> ScientificPaper:
        with self._require_engine().connect() as conn:
            row = (
                conn.execute(text("SELECT * FROM papers WHERE paper_id = :pid"), {"pid": paper_id})
                .mappings()
                .fetchone()
            )
            if row is None:
                raise RecordNotFoundError(f"Paper not found: {paper_id}")
            ids = (
                conn.execute(
                    text(
                        "SELECT scheme, value, version FROM paper_identifiers WHERE paper_id = :pid"
                    ),
                    {"pid": paper_id},
                )
                .mappings()
                .all()
            )
            return self._row_to_paper(dict(row), [dict(i) for i in ids])

    def list_papers(self, *, limit: int = 100) -> list[ScientificPaper]:
        with self._require_engine().connect() as conn:
            rows = (
                conn.execute(
                    text("SELECT * FROM papers ORDER BY created_at DESC LIMIT :lim"), {"lim": limit}
                )
                .mappings()
                .all()
            )
            papers: list[ScientificPaper] = []
            for r in rows:
                ids = (
                    conn.execute(
                        text(
                            "SELECT scheme, value, version FROM paper_identifiers "
                            "WHERE paper_id = :pid"
                        ),
                        {"pid": r["paper_id"]},
                    )
                    .mappings()
                    .all()
                )
                papers.append(self._row_to_paper(dict(r), [dict(i) for i in ids]))
            return papers

    @staticmethod
    def _row_to_paper(row: dict[str, object], id_rows: list[dict[str, object]]) -> ScientificPaper:
        venue = (
            PublicationVenue.model_validate(json.loads(str(row["venue_json"])))
            if row.get("venue_json")
            else None
        )
        pub_year_raw = row.get("pub_year")
        pub_month_raw = row.get("pub_month")
        pub_day_raw = row.get("pub_day")
        pub_date = (
            PublicationDate(
                year=pub_year_raw if isinstance(pub_year_raw, int) else None,
                month=pub_month_raw if isinstance(pub_month_raw, int) else None,
                day=pub_day_raw if isinstance(pub_day_raw, int) else None,
                iso=str(row["pub_iso"]) if row.get("pub_iso") else None,
            )
            if pub_year_raw is not None or row.get("pub_iso")
            else None
        )
        abstract = (
            PaperAbstract(
                text=str(row["abstract_text"]),
                source_provider=str(row.get("abstract_provider") or "unknown"),
                is_reconstructed=bool(row.get("abstract_reconstructed")),
            )
            if row.get("abstract_text")
            else None
        )
        identifiers = tuple(
            PaperIdentifier(
                scheme=IdentifierScheme(str(i["scheme"])),
                value=str(i["value"]),
                version=str(i["version"]) if i.get("version") else None,
            )
            for i in id_rows
        )
        authors = tuple(
            PaperAuthor.model_validate(a) for a in json.loads(str(row.get("authors_json") or "[]"))
        )
        provenance = tuple(
            LiteratureProvenance.model_validate(p)
            for p in json.loads(str(row.get("provenance_json") or "[]"))
        )
        is_oa_raw = row.get("is_open_access")
        cited_raw = row.get("citation_count")
        return ScientificPaper(
            paper_id=str(row["paper_id"]),
            title=str(row["title"]),
            normalized_title=str(row["normalized_title"]),
            publication_type=PublicationType(str(row["publication_type"])),
            version=str(row["version"]) if row.get("version") else None,
            identifiers=identifiers,
            authors=authors,
            venue=venue,
            publication_date=pub_date,
            abstract=abstract,
            topics=tuple(json.loads(str(row.get("topics_json") or "[]"))),
            referenced_ids=tuple(json.loads(str(row.get("referenced_ids_json") or "[]"))),
            citation_count=cited_raw if isinstance(cited_raw, int) else None,
            is_open_access=bool(is_oa_raw) if is_oa_raw is not None else None,
            open_access_pdf_url=str(row["open_access_pdf_url"])
            if row.get("open_access_pdf_url")
            else None,
            source_url=str(row["source_url"]) if row.get("source_url") else None,
            provenance=provenance,
            schema_version=str(row["schema_version"]),
        )

    # --- Documents, Sections & Chunks ---

    def save_document(self, doc: DocumentReference) -> DocumentReference:
        with self._require_engine().begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO documents("
                    "document_id, paper_id, artifact_sha256, size_bytes, media_type, source_url, "
                    "page_count, extraction_status, parser_name, parser_version, "
                    "extraction_errors_json, acquired_at"
                    ") VALUES ("
                    ":document_id, :paper_id, :artifact_sha256, :size_bytes, :media_type, "
                    ":source_url, :page_count, :extraction_status, :parser_name, :parser_version, "
                    ":extraction_errors_json, :acquired_at)"
                ),
                {
                    "document_id": doc.document_id,
                    "paper_id": doc.paper_id,
                    "artifact_sha256": doc.artifact_sha256,
                    "size_bytes": doc.size_bytes,
                    "media_type": doc.media_type,
                    "source_url": doc.source_url,
                    "page_count": doc.page_count,
                    "extraction_status": str(doc.extraction_status),
                    "parser_name": doc.parser_name,
                    "parser_version": doc.parser_version,
                    "extraction_errors_json": json.dumps(list(doc.extraction_errors)),
                    "acquired_at": doc.acquired_at.isoformat(),
                },
            )
        return doc

    def save_sections(self, sections: list[DocumentSection]) -> None:
        if not sections:
            return
        with self._require_engine().begin() as conn:
            for s in sections:
                conn.execute(
                    text(
                        "INSERT INTO document_sections("
                        "section_id, document_id, heading, canonical_name, start_page, end_page, "
                        "text, confidence) VALUES ("
                        ":section_id, :document_id, :heading, :canonical_name, :start_page, "
                        ":end_page, :text, :confidence)"
                    ),
                    {
                        "section_id": s.section_id,
                        "document_id": s.document_id,
                        "heading": s.heading,
                        "canonical_name": s.canonical_name,
                        "start_page": s.start_page,
                        "end_page": s.end_page,
                        "text": s.text,
                        "confidence": s.confidence,
                    },
                )

    def save_chunks(self, chunks: list[DocumentChunk]) -> None:
        if not chunks:
            return
        with self._require_engine().begin() as conn:
            for c in chunks:
                conn.execute(
                    text(
                        "INSERT INTO document_chunks("
                        "chunk_id, document_id, paper_id, section_name, page_start, page_end, "
                        "char_start, char_end, text, normalized_text, text_sha256, chunk_strategy"
                        ") VALUES ("
                        ":chunk_id, :document_id, :paper_id, :section_name, :page_start, "
                        ":page_end, :char_start, :char_end, :text, :normalized_text, "
                        ":text_sha256, :chunk_strategy)"
                    ),
                    {
                        "chunk_id": c.chunk_id,
                        "document_id": c.document_id,
                        "paper_id": c.paper_id,
                        "section_name": c.section_name,
                        "page_start": c.page_start,
                        "page_end": c.page_end,
                        "char_start": c.char_start,
                        "char_end": c.char_end,
                        "text": c.text,
                        "normalized_text": c.normalized_text,
                        "text_sha256": c.text_sha256,
                        "chunk_strategy": c.chunk_strategy,
                    },
                )
                if self._fts5_available:
                    conn.execute(
                        text(
                            "INSERT INTO chunks_fts("
                            "chunk_id, document_id, paper_id, section_name, content) "
                            "VALUES (:chunk_id, :document_id, :paper_id, :section_name, :content)"
                        ),
                        {
                            "chunk_id": c.chunk_id,
                            "document_id": c.document_id,
                            "paper_id": c.paper_id or "",
                            "section_name": c.section_name or "",
                            "content": c.text,
                        },
                    )

    def list_chunks(self, *, paper_id: str | None = None) -> list[DocumentChunk]:
        with self._require_engine().connect() as conn:
            if paper_id is not None:
                rows = (
                    conn.execute(
                        text("SELECT * FROM document_chunks WHERE paper_id = :pid"),
                        {"pid": paper_id},
                    )
                    .mappings()
                    .all()
                )
            else:
                rows = conn.execute(text("SELECT * FROM document_chunks")).mappings().all()
            return [
                DocumentChunk(
                    chunk_id=str(r["chunk_id"]),
                    document_id=str(r["document_id"]),
                    paper_id=str(r["paper_id"]) if r.get("paper_id") else None,
                    section_name=str(r["section_name"]) if r.get("section_name") else None,
                    page_start=int(r["page_start"]),
                    page_end=int(r["page_end"]),
                    char_start=int(r["char_start"])
                    if isinstance(r.get("char_start"), int)
                    else None,
                    char_end=int(r["char_end"]) if isinstance(r.get("char_end"), int) else None,
                    text=str(r["text"]),
                    normalized_text=str(r["normalized_text"]),
                    text_sha256=str(r["text_sha256"]),
                    chunk_strategy=str(r["chunk_strategy"]),
                )
                for r in rows
            ]

    # --- Lexical Search (FTS5 + BM25) ---

    def search_papers_lexical(
        self,
        query: str,
        *,
        limit: int = 10,
        year_from: int | None = None,
        year_to: int | None = None,
        collection_id: str | None = None,
    ) -> list[RetrievalResult]:
        safe_q = sanitize_fts_query(query)
        if not safe_q:
            return []
        if not self._fts5_available:
            return self._fallback_like_papers(query, limit=limit)
        sql = (
            "SELECT p.paper_id, p.title, p.abstract_text, bm25(papers_fts) AS rank_score "
            "FROM papers_fts JOIN papers p ON p.paper_id = papers_fts.paper_id "
        )
        params: dict[str, object] = {"q": safe_q, "lim": limit}
        wheres = ["papers_fts MATCH :q"]
        if collection_id is not None:
            sql += "JOIN collection_papers cp ON cp.paper_id = p.paper_id "
            wheres.append("cp.collection_id = :cid")
            params["cid"] = collection_id
        if year_from is not None:
            wheres.append("p.pub_year >= :yfrom")
            params["yfrom"] = year_from
        if year_to is not None:
            wheres.append("p.pub_year <= :yto")
            params["yto"] = year_to
        sql += "WHERE " + " AND ".join(wheres) + " ORDER BY rank_score ASC LIMIT :lim"

        with self._require_engine().connect() as conn:
            rows = conn.execute(text(sql), params).mappings().all()
        results: list[RetrievalResult] = []
        for idx, r in enumerate(rows, start=1):
            # SQLite bm25() returns smaller (more negative) for better matches; negate for display.
            score = -float(r["rank_score"])
            results.append(
                RetrievalResult(
                    rank=idx,
                    strategy=RetrievalStrategy.LEXICAL,
                    score=score,
                    lexical_score=score,
                    paper_id=str(r["paper_id"]),
                    title=str(r["title"]),
                    snippet=str(r["abstract_text"] or "")[:280],
                )
            )
        return results

    def search_chunks_lexical(self, query: str, *, limit: int = 10) -> list[RetrievalResult]:
        safe_q = sanitize_fts_query(query)
        if not safe_q or not self._fts5_available:
            return []
        sql = (
            "SELECT c.*, bm25(chunks_fts) AS rank_score "
            "FROM chunks_fts JOIN document_chunks c ON c.chunk_id = chunks_fts.chunk_id "
            "WHERE chunks_fts MATCH :q ORDER BY rank_score ASC LIMIT :lim"
        )
        with self._require_engine().connect() as conn:
            rows = conn.execute(text(sql), {"q": safe_q, "lim": limit}).mappings().all()
        results: list[RetrievalResult] = []
        for idx, r in enumerate(rows, start=1):
            chunk = DocumentChunk(
                chunk_id=str(r["chunk_id"]),
                document_id=str(r["document_id"]),
                paper_id=str(r["paper_id"]) if r.get("paper_id") else None,
                section_name=str(r["section_name"]) if r.get("section_name") else None,
                page_start=int(r["page_start"]),
                page_end=int(r["page_end"]),
                char_start=int(r["char_start"]) if isinstance(r.get("char_start"), int) else None,
                char_end=int(r["char_end"]) if isinstance(r.get("char_end"), int) else None,
                text=str(r["text"]),
                normalized_text=str(r["normalized_text"]),
                text_sha256=str(r["text_sha256"]),
                chunk_strategy=str(r["chunk_strategy"]),
            )
            score = -float(r["rank_score"])
            results.append(
                RetrievalResult(
                    rank=idx,
                    strategy=RetrievalStrategy.LEXICAL,
                    score=score,
                    lexical_score=score,
                    paper_id=chunk.paper_id,
                    chunk_id=chunk.chunk_id,
                    document_id=chunk.document_id,
                    snippet=chunk.text[:280],
                    evidence=chunk_to_evidence(chunk),
                )
            )
        return results

    def _fallback_like_papers(self, query: str, *, limit: int) -> list[RetrievalResult]:
        pattern = f"%{query.strip().lower()}%"
        with self._require_engine().connect() as conn:
            rows = (
                conn.execute(
                    text(
                        "SELECT paper_id, title, abstract_text FROM papers "
                        "WHERE lower(title) LIKE :pat "
                        "OR lower(coalesce(abstract_text, '')) LIKE :pat "
                        "LIMIT :lim"
                    ),
                    {"pat": pattern, "lim": limit},
                )
                .mappings()
                .all()
            )
        return [
            RetrievalResult(
                rank=idx,
                strategy=RetrievalStrategy.LEXICAL,
                score=1.0,
                lexical_score=1.0,
                paper_id=str(r["paper_id"]),
                title=str(r["title"]),
                snippet=str(r["abstract_text"] or "")[:280],
            )
            for idx, r in enumerate(rows, start=1)
        ]

    # --- Citations ---

    def save_citation_resolution(self, res: CitationResolutionResult) -> CitationResolutionResult:
        with self._require_engine().begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO citation_resolutions("
                    "resolution_id, raw_citation, status, matched_paper_id, "
                    "providers_checked_json, conflicts_json, note, resolved_at"
                    ") VALUES ("
                    ":rid, :raw, :status, :pid, :checked, :conflicts, :note, :ts)"
                ),
                {
                    "rid": res.resolution_id,
                    "raw": res.citation.raw_citation,
                    "status": str(res.status),
                    "pid": res.matched_paper.paper_id if res.matched_paper else None,
                    "checked": json.dumps(list(res.providers_checked)),
                    "conflicts": json.dumps(list(res.conflicts)),
                    "note": res.note,
                    "ts": res.resolved_at.isoformat(),
                },
            )
        return res

    # --- Collections ---

    def create_collection(self, collection: ResearchCollection) -> ResearchCollection:
        try:
            with self._require_engine().begin() as conn:
                conn.execute(
                    text(
                        "INSERT INTO research_collections("
                        "collection_id, name, description, objective, created_at) "
                        "VALUES (:cid, :name, :desc, :obj, :ts)"
                    ),
                    {
                        "cid": collection.collection_id,
                        "name": collection.name,
                        "desc": collection.description,
                        "obj": collection.objective,
                        "ts": collection.created_at.isoformat(),
                    },
                )
        except IntegrityError as exc:
            raise DuplicateRecordError(f"Collection already exists: {collection.name}") from exc
        return collection

    def list_collections(self) -> list[ResearchCollection]:
        with self._require_engine().connect() as conn:
            rows = (
                conn.execute(text("SELECT * FROM research_collections ORDER BY created_at DESC"))
                .mappings()
                .all()
            )
            return [
                ResearchCollection(
                    collection_id=str(r["collection_id"]),
                    name=str(r["name"]),
                    description=str(r["description"]),
                    objective=str(r["objective"]),
                    created_at=_parse_iso_utc(str(r["created_at"])),
                )
                for r in rows
            ]

    def get_collection(self, collection_id: str) -> ResearchCollection:
        with self._require_engine().connect() as conn:
            r = (
                conn.execute(
                    text("SELECT * FROM research_collections WHERE collection_id = :cid"),
                    {"cid": collection_id},
                )
                .mappings()
                .fetchone()
            )
            if r is None:
                raise RecordNotFoundError(f"Collection not found: {collection_id}")
            return ResearchCollection(
                collection_id=str(r["collection_id"]),
                name=str(r["name"]),
                description=str(r["description"]),
                objective=str(r["objective"]),
                created_at=_parse_iso_utc(str(r["created_at"])),
            )

    def add_paper_to_collection(self, collection_id: str, paper_id: str) -> None:
        with self._require_engine().begin() as conn:
            conn.execute(
                text(
                    "INSERT OR IGNORE INTO collection_papers(collection_id, paper_id, added_at) "
                    "VALUES (:cid, :pid, :ts)"
                ),
                {"cid": collection_id, "pid": paper_id, "ts": utc_now().isoformat()},
            )

    def remove_paper_from_collection(self, collection_id: str, paper_id: str) -> None:
        """Remove membership link only; never deletes shared paper or document artifacts."""
        with self._require_engine().begin() as conn:
            conn.execute(
                text(
                    "DELETE FROM collection_papers WHERE collection_id = :cid AND paper_id = :pid"
                ),
                {"cid": collection_id, "pid": paper_id},
            )

    def list_collection_papers(self, collection_id: str) -> list[ScientificPaper]:
        with self._require_engine().connect() as conn:
            rows = conn.execute(
                text(
                    "SELECT paper_id FROM collection_papers WHERE collection_id = :cid "
                    "ORDER BY added_at DESC"
                ),
                {"cid": collection_id},
            ).fetchall()
        return [self.get_paper(str(r[0])) for r in rows]

    # --- Knowledge Graph persistence ---

    def save_graph(self, nodes: list[KnowledgeGraphNode], edges: list[KnowledgeGraphEdge]) -> None:
        with self._require_engine().begin() as conn:
            for n in nodes:
                conn.execute(
                    text(
                        "INSERT OR REPLACE INTO kg_nodes("
                        "node_id, node_type, label, properties_json) "
                        "VALUES (:id, :ntype, :label, :props)"
                    ),
                    {
                        "id": n.node_id,
                        "ntype": str(n.node_type),
                        "label": n.label,
                        "props": json.dumps(n.properties),
                    },
                )
            for e in edges:
                conn.execute(
                    text(
                        "INSERT OR REPLACE INTO kg_edges("
                        "source_id, target_id, edge_type, provenance_kind, "
                        "source_provider, properties_json) "
                        "VALUES (:src, :dst, :etype, :prov, :sp, :props)"
                    ),
                    {
                        "src": e.source_id,
                        "dst": e.target_id,
                        "etype": str(e.edge_type),
                        "prov": str(e.provenance_kind),
                        "sp": e.source_provider,
                        "props": json.dumps(e.properties),
                    },
                )

    def load_graph(self) -> tuple[list[KnowledgeGraphNode], list[KnowledgeGraphEdge]]:
        with self._require_engine().connect() as conn:
            n_rows = conn.execute(text("SELECT * FROM kg_nodes")).mappings().all()
            e_rows = conn.execute(text("SELECT * FROM kg_edges")).mappings().all()
        nodes = [
            KnowledgeGraphNode(
                node_id=str(r["node_id"]),
                node_type=GraphNodeType(str(r["node_type"])),
                label=str(r["label"]),
                properties=json.loads(str(r["properties_json"])),
            )
            for r in n_rows
        ]
        edges = [
            KnowledgeGraphEdge(
                source_id=str(r["source_id"]),
                target_id=str(r["target_id"]),
                edge_type=GraphEdgeType(str(r["edge_type"])),
                provenance_kind=EdgeProvenanceKind(str(r["provenance_kind"])),
                source_provider=str(r["source_provider"]),
                properties=json.loads(str(r["properties_json"])),
            )
            for r in e_rows
        ]
        return nodes, edges
