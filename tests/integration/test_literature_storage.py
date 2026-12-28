"""Integration tests for Phase 1->2 DB migration, FTS5 retrieval, collections, and CLI."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from researchforge.cli.main import app
from researchforge.core.models import ResearchProject
from researchforge.literature.chunking import chunk_sections
from researchforge.literature.contracts import (
    DocumentReference,
    DocumentSection,
    ExtractionStatus,
    IdentifierScheme,
    PaperAbstract,
    PaperIdentifier,
    PublicationDate,
    ResearchCollection,
    ScientificPaper,
)
from researchforge.literature.graph import ScientificKnowledgeGraph
from researchforge.literature.normalization import normalize_title
from researchforge.literature.storage import (
    LITERATURE_SCHEMA_VERSION,
    LiteratureStore,
    sanitize_fts_query,
)
from researchforge.storage.database import MetadataDatabase

pytestmark = pytest.mark.integration
runner = CliRunner()


def test_phase1_to_phase2_non_destructive_migration_and_search(tmp_path: Path) -> None:
    db_path = tmp_path / "db" / "researchforge.sqlite"

    # 1. Start with an actual Phase 1 database containing a project.
    db = MetadataDatabase(db_path)
    db.initialize()
    project = ResearchProject(name="Pre-Migration Project", domain="ml")
    db.create_project(project)
    assert db.get_schema_version() == "1.0.0"
    db.close()

    # 2. Apply Phase 2 migration.
    lit = LiteratureStore(db_path)
    lit.initialize()
    assert lit.get_schema_version() == LITERATURE_SCHEMA_VERSION

    # 3. Verify Phase 1 data survived intact.
    db2 = MetadataDatabase(db_path)
    db2.initialize()
    assert db2.get_project(project.project_id).name == "Pre-Migration Project"
    db2.close()

    # 4. Store papers, documents, chunks, collection & KG.
    p1 = ScientificPaper(
        title="SOAP Optimizer for ConvNeXt",
        normalized_title=normalize_title("SOAP Optimizer for ConvNeXt"),
        identifiers=(PaperIdentifier(scheme=IdentifierScheme.ARXIV, value="2409.11321"),),
        publication_date=PublicationDate(year=2024),
        abstract=PaperAbstract(
            text="SOAP improves convergence and calibration versus AdamW.",
            source_provider="fixture",
        ),
    )
    lit.upsert_paper(p1)
    doc = DocumentReference(
        paper_id=p1.paper_id,
        artifact_sha256="a" * 64,
        size_bytes=123,
        extraction_status=ExtractionStatus.EXTRACTED,
    )
    lit.save_document(doc)
    sec = DocumentSection(
        document_id=doc.document_id,
        heading="Results",
        canonical_name="results",
        start_page=3,
        end_page=4,
        text="SOAP achieved lower Brier score than AdamW across five random seeds.",
        confidence=0.85,
    )
    lit.save_sections([sec])
    chunks = chunk_sections([sec], paper_id=p1.paper_id)
    lit.save_chunks(chunks)

    col = lit.create_collection(ResearchCollection(name="Optimizers"))
    lit.add_paper_to_collection(col.collection_id, p1.paper_id)
    assert len(lit.list_collection_papers(col.collection_id)) == 1

    # Lexical retrieval & SQL-injection safety
    hits = lit.search_papers_lexical("SOAP calibration", collection_id=col.collection_id)
    assert len(hits) == 1
    assert hits[0].paper_id == p1.paper_id
    assert lit.search_chunks_lexical("Brier score")[0].evidence is not None
    assert sanitize_fts_query("'; DROP TABLE papers; --") == '"DROP" "TABLE" "papers"'
    assert lit.search_papers_lexical("'; DROP TABLE papers; --") == []
    assert len(lit.list_papers()) == 1  # table untouched!

    # Removing from collection does NOT delete shared paper
    lit.remove_paper_from_collection(col.collection_id, p1.paper_id)
    assert lit.list_collection_papers(col.collection_id) == []
    assert lit.get_paper(p1.paper_id).title == p1.title

    # Knowledge graph persistence round-trip
    kg = ScientificKnowledgeGraph()
    kg.ingest_papers([p1])
    nodes, edges = kg.to_records()
    lit.save_graph(nodes, edges)
    lnodes, ledges = lit.load_graph()
    assert len(lnodes) == len(nodes)
    assert len(ledges) == len(edges)
    lit.close()


def test_phase2_cli_commands_offline(tmp_path: Path) -> None:
    env = {
        "RF_DATA_DIR": str(tmp_path / "data"),
        "RF_CACHE_DIR": str(tmp_path / "cache"),
        "RF_LOG_DIR": str(tmp_path / "logs"),
        "RF_ARTIFACT_DIR": str(tmp_path / "artifacts"),
        "RF_CONFIG_DIR": str(tmp_path / "config"),
    }
    assert runner.invoke(app, ["init", "--json"], env=env).exit_code == 0

    prov = runner.invoke(app, ["literature", "providers", "--json"], env=env)
    assert prov.exit_code == 0
    assert len(json.loads(prov.stdout)) == 3

    col = runner.invoke(app, ["collection", "create", "DemoCol", "--json"], env=env)
    assert col.exit_code == 0
    cid = json.loads(col.stdout)["collection_id"]

    assert runner.invoke(app, ["collection", "list", "--json"], env=env).exit_code == 0
    assert runner.invoke(app, ["collection", "show", cid, "--json"], env=env).exit_code == 0
    assert runner.invoke(app, ["graph", "build", "--json"], env=env).exit_code == 0
    assert runner.invoke(app, ["graph", "stats", "--json"], env=env).exit_code == 0
    out_kg = tmp_path / "kg.json"
    assert runner.invoke(app, ["graph", "export", str(out_kg)], env=env).exit_code == 0
    assert out_kg.exists()
    assert runner.invoke(app, ["citation", "export", "--format", "bibtex"], env=env).exit_code == 0
    assert runner.invoke(app, ["literature", "retrieve", "SOAP", "--json"], env=env).exit_code == 0
