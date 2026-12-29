"""ResearchForge AI CLI (Phase 1 + Phase 2 literature/citation/collection/graph)."""

from __future__ import annotations

import json
import platform
import shutil
import sys
from dataclasses import asdict
from pathlib import Path
from typing import Any

import typer
from rich.console import Console
from rich.table import Table

from researchforge import __version__
from researchforge.codegen import GeneratedProject, validate_generated_project
from researchforge.core.config import AppConfig, load_config
from researchforge.core.errors import ResearchForgeError
from researchforge.core.logging import AuditLogWriter, configure_logging
from researchforge.core.models import AuditEvent, ResearchProject
from researchforge.debugging import (
    DebuggingStore,
    diagnose_failure,
    evaluate_diagnosis_benchmark,
)
from researchforge.evaluation import (
    CorrectionMethod,
    EvaluationStore,
    apply_multiple_comparison_correction,
    audit_scientific_integrity,
    compute_descriptive_stats,
    evaluate_verifier_benchmark,
)
from researchforge.execution import DockerExecutionBackend, ExecutionStore, MockExecutionBackend
from researchforge.execution.readiness import load_readiness
from researchforge.execution.wsl import WslDockerRunner
from researchforge.experiments import (
    APPROVED_IMAGE_ID,
    BUILTIN_DATASETS,
    MVP_BENCHMARK_DATASETS,
    MVP_BENCHMARK_MODELS,
    MVP_BENCHMARK_SEEDS,
    SCIENTIFIC_ALGORITHMS,
    ExperimentRunner,
    ExperimentStatus,
    ExperimentStore,
    SequentialScheduler,
    aggregate_experiment_runs,
    create_group_approval,
    expand_experiment_matrix,
    get_algorithm,
    get_dataset,
    template_sha256,
    validate_model_config,
)
from researchforge.literature.acquisition import download_open_access_pdf, ingest_local_pdf
from researchforge.literature.chunking import chunk_sections
from researchforge.literature.citations import export_citations, resolve_citation
from researchforge.literature.contracts import (
    CitationReference,
    LiteratureQuery,
    ResearchCollection,
    ScientificPaper,
)
from researchforge.literature.deduplication import deduplicate_papers
from researchforge.literature.graph import ScientificKnowledgeGraph
from researchforge.literature.http import LiteratureHttpError
from researchforge.literature.parsing import extract_sections, parse_pdf_file
from researchforge.literature.providers import ArxivProvider, CrossrefProvider, OpenAlexProvider
from researchforge.literature.providers.base import LiteratureProvider
from researchforge.literature.storage import LiteratureStore
from researchforge.llm import (
    ChatMessage,
    LLMRequest,
    MessageRole,
    MockLLMProvider,
    OpenAICompatibleProvider,
    ProviderRegistry,
    build_ollama_provider,
)
from researchforge.memory import (
    MemoryQuery,
    MemoryStore,
    create_project_snapshot,
    evaluate_memory_benchmark,
    retrieve_memories,
)
from researchforge.optimization import (
    APPROVED_SEARCH_SPACES,
    AVAILABLE_STRATEGIES,
    OptimizationStore,
    StudyStatus,
    create_optimization_approval,
    prepare_optimization_study,
    select_best_trial,
)
from researchforge.orchestration import OrchestrationStore, ResearchOrchestrator
from researchforge.storage.artifacts import ContentAddressedStore
from researchforge.storage.database import MetadataDatabase
from researchforge.tools import ToolRegistry, register_default_tools
from researchforge.training_data import (
    PUBLIC_DATASET_CATALOG,
    AnnotationReview,
    AnnotationStatus,
    IntelligenceComponent,
    TrainingDataStore,
    assess_component_readiness,
    evaluate_training_data_benchmark,
)

app = typer.Typer(
    name="researchforge",
    help="ResearchForge AI — Local-first scientific research platform (Phase 2 CLI).",
    no_args_is_help=True,
)
config_app = typer.Typer(help="Inspect validated configuration.")
project_app = typer.Typer(help="Manage research projects.")
artifact_app = typer.Typer(help="Manage content-addressed artifacts.")
literature_app = typer.Typer(help="Search, ingest, and retrieve scientific literature.")
citation_app = typer.Typer(help="Resolve and export scientific citations.")
collection_app = typer.Typer(help="Organize papers into research collections.")
graph_app = typer.Typer(help="Build, inspect, and export the scientific knowledge graph.")
llm_app = typer.Typer(help="Inspect and test configured LLM providers (offline/mock default).")
tool_app = typer.Typer(help="Inspect registered tools and permissions.")
research_app = typer.Typer(help="Create, inspect, approve, and export research workflows.")
sandbox_app = typer.Typer(help="Inspect sandbox backend availability and isolation status.")
code_app = typer.Typer(help="Validate and inspect structured generated Python projects.")
execution_app = typer.Typer(help="Inspect execution runs and readiness status.")
dataset_app = typer.Typer(help="Inspect built-in scientific datasets.")
model_app = typer.Typer(help="Inspect scientific experiment algorithms (not LLMs).")
benchmark_app = typer.Typer(help="Prepare, approve, run, and inspect MVP benchmark groups.")
experiment_app = typer.Typer(help="Inspect individual experiment runs, metrics, and history.")
debug_app = typer.Typer(help="Diagnose failures and inspect synthetic diagnosis benchmarks.")
optimize_app = typer.Typer(
    help="Prepare, approve, inspect, and manage hyperparameter optimization studies."
)
stats_app = typer.Typer(help="Descriptive statistics, CIs, hypothesis tests, and corrections.")
verify_app = typer.Typer(help="Deterministic scientific claim verification & frozen benchmark.")
integrity_app = typer.Typer(
    help="Audit scientific integrity findings (leakage, baselines, uncertainty)."
)
memory_app = typer.Typer(help="Inspect, search, verify, and benchmark persistent research memory.")
snapshot_app = typer.Typer(help="Create, list, and inspect immutable project snapshots.")
reproduce_app = typer.Typer(help="Inspect and verify reproducibility manifests.")
training_data_app = typer.Typer(
    help="Inspect sources, validate records, and assess training data readiness."
)
annotation_app = typer.Typer(help="Record human annotation reviews for training candidates.")

app.add_typer(config_app, name="config")
app.add_typer(project_app, name="project")
app.add_typer(artifact_app, name="artifact")
app.add_typer(literature_app, name="literature")
app.add_typer(citation_app, name="citation")
app.add_typer(collection_app, name="collection")
app.add_typer(graph_app, name="graph")
app.add_typer(llm_app, name="llm")
app.add_typer(tool_app, name="tool")
app.add_typer(research_app, name="research")
app.add_typer(sandbox_app, name="sandbox")
app.add_typer(code_app, name="code")
app.add_typer(execution_app, name="execution")
app.add_typer(dataset_app, name="dataset")
app.add_typer(model_app, name="model")
app.add_typer(benchmark_app, name="benchmark")
app.add_typer(experiment_app, name="experiment")
app.add_typer(debug_app, name="debug")
app.add_typer(optimize_app, name="optimize")
app.add_typer(stats_app, name="stats")
app.add_typer(verify_app, name="verify")
app.add_typer(integrity_app, name="integrity")
app.add_typer(memory_app, name="memory")
app.add_typer(snapshot_app, name="snapshot")
app.add_typer(reproduce_app, name="reproduce")
app.add_typer(training_data_app, name="training-data")
app.add_typer(annotation_app, name="annotation")

console = Console()


def _version_callback(value: bool) -> None:
    if value:
        typer.echo(f"researchforge {__version__}")
        raise typer.Exit(0)


@app.callback()
def main(
    version: bool | None = typer.Option(
        None,
        "--version",
        callback=_version_callback,
        is_eager=True,
        help="Show ResearchForge AI version and exit.",
    ),
) -> None:
    """ResearchForge AI command-line interface."""


def _load_runtime(config_file: Path | None = None) -> AppConfig:
    try:
        return load_config(config_file=config_file)
    except ResearchForgeError as exc:
        console.print(f"[red]Configuration error:[/red] {exc}")
        raise typer.Exit(2) from exc


def _emit_json(data: Any) -> None:
    typer.echo(json.dumps(data, indent=2, sort_keys=True, default=str))


def _record_audit(cfg: AppConfig, db: MetadataDatabase, event: AuditEvent) -> None:
    db.record_audit_event(event)
    AuditLogWriter(cfg.paths.audit_log_path, enabled=cfg.enable_audit_log).write(event)


def _get_providers(selected: list[str] | None = None) -> list[LiteratureProvider]:
    registry: dict[str, LiteratureProvider] = {
        "arxiv": ArxivProvider(),
        "openalex": OpenAlexProvider(),
        "crossref": CrossrefProvider(),
    }
    if not selected:
        return [registry["arxiv"], registry["openalex"]]
    providers: list[LiteratureProvider] = []
    for name in selected:
        key = name.strip().lower()
        if key not in registry:
            console.print(f"[red]Unknown provider:[/red] {name}")
            raise typer.Exit(2)
        providers.append(registry[key])
    return providers


def _inspect_environment(cfg: AppConfig) -> dict[str, Any]:
    disk = shutil.disk_usage(cfg.paths.data_dir if cfg.paths.data_dir.exists() else Path.cwd())
    free_gb = round(disk.free / (1024**3), 2)
    mandatory = {
        "python": {
            "status": "available" if sys.version_info >= (3, 12) else "unsupported",
            "version": platform.python_version(),
        },
    }
    optional = {
        "git": {"status": "available" if shutil.which("git") else "missing"},
        "uv": {"status": "available" if shutil.which("uv") else "missing"},
        "docker": {"status": "available" if shutil.which("docker") else "missing"},
        "ollama": {"status": "available" if shutil.which("ollama") else "missing"},
        "nvidia_smi": {"status": "available" if shutil.which("nvidia-smi") else "missing"},
        "wsl": {"status": "available" if shutil.which("wsl") else "missing"},
    }
    return {
        "os": f"{platform.system()} {platform.release()}",
        "machine": platform.machine(),
        "free_disk_gb": free_gb,
        "data_dir": str(cfg.paths.data_dir),
        "database_initialized": cfg.paths.database_path.exists(),
        "mandatory": mandatory,
        "optional": optional,
        "unsupported_in_phase2": [
            "untrusted_code_execution",
            "gpu_llm_fine_tuning",
            "pretrained_neural_embeddings_without_approval",
        ],
        "unverified": ["wsl_internal_packages", "live_provider_quotas"],
        "phase1_usable": sys.version_info >= (3, 12),
    }


@app.command()
def init(
    config_file: Path | None = typer.Option(None, "--config", help="Optional TOML config file."),
    json_output: bool = typer.Option(False, "--json", help="Emit JSON output."),
) -> None:
    """Idempotently initialize local runtime directories, SQLite DB (v2), and CAS store."""
    cfg = _load_runtime(config_file)
    already_initialized = cfg.paths.database_path.exists()
    cfg.paths.ensure_directories()
    configure_logging(
        log_path=cfg.paths.app_log_path,
        level=cfg.log_level,
        max_bytes=cfg.log_max_bytes,
        backup_count=cfg.log_backup_count,
    )
    db = MetadataDatabase(cfg.paths.database_path)
    lit = LiteratureStore(cfg.paths.database_path)
    cas = ContentAddressedStore(cfg.paths.artifact_dir)
    try:
        db.initialize()
        lit.initialize()
        cas.initialize()
        if not already_initialized:
            _record_audit(
                cfg,
                db,
                AuditEvent(
                    event_type="workspace.initialized",
                    actor="cli",
                    action="init",
                    outcome="success",
                    details={"data_dir": str(cfg.paths.data_dir)},
                ),
            )
        schema_version = lit.get_schema_version()
    except ResearchForgeError as exc:
        console.print(f"[red]Initialization failed:[/red] {exc}")
        raise typer.Exit(1) from exc
    finally:
        lit.close()
        db.close()

    status_str = "already_initialized" if already_initialized else "initialized"
    result: dict[str, Any] = {
        "status": status_str,
        "version": __version__,
        "schema_version": schema_version,
        "fts5_available": lit.fts5_available,
        "data_dir": str(cfg.paths.data_dir),
        "database_path": str(cfg.paths.database_path),
        "artifact_dir": str(cfg.paths.artifact_dir),
        "log_dir": str(cfg.paths.log_dir),
    }
    if json_output:
        _emit_json(result)
    else:
        console.print(
            f"[green]{status_str.replace('_', ' ').title()}[/green] ResearchForge AI "
            f"v{__version__} (schema {schema_version}) at [bold]{cfg.paths.data_dir}[/bold]"
        )


@app.command()
def status(
    config_file: Path | None = typer.Option(None, "--config", help="Optional TOML config file."),
    json_output: bool = typer.Option(False, "--json", help="Emit JSON output."),
) -> None:
    """Show local ResearchForge AI runtime status."""
    cfg = _load_runtime(config_file)
    initialized = cfg.paths.database_path.exists()
    project_count = 0
    artifact_count = 0
    paper_count = 0
    schema_version: str | None = None
    if initialized:
        db = MetadataDatabase(cfg.paths.database_path)
        lit = LiteratureStore(cfg.paths.database_path)
        try:
            db.initialize()
            lit.initialize()
            schema_version = lit.get_schema_version()
            project_count = len(db.list_projects())
            artifact_count = len(db.list_artifacts())
            paper_count = len(lit.list_papers(limit=1000))
        finally:
            lit.close()
            db.close()

    payload = {
        "version": __version__,
        "initialized": initialized,
        "schema_version": schema_version,
        "data_dir": str(cfg.paths.data_dir),
        "database_path": str(cfg.paths.database_path),
        "artifact_dir": str(cfg.paths.artifact_dir),
        "projects": project_count,
        "artifacts": artifact_count,
        "papers": paper_count,
    }
    if json_output:
        _emit_json(payload)
        return

    table = Table(title="ResearchForge AI Status")
    table.add_column("Field", style="cyan")
    table.add_column("Value")
    for k, v in payload.items():
        table.add_row(k, str(v))
    console.print(table)


@app.command("verify-env")
def verify_env(
    config_file: Path | None = typer.Option(None, "--config", help="Optional TOML config file."),
    json_output: bool = typer.Option(False, "--json", help="Emit JSON output."),
) -> None:
    """Inspect mandatory, optional, unsupported, and unverified capabilities."""
    cfg = _load_runtime(config_file)
    report = _inspect_environment(cfg)
    if json_output:
        _emit_json(report)
    else:
        table = Table(title="ResearchForge AI Environment Verification")
        table.add_column("Check", style="cyan")
        table.add_column("Category")
        table.add_column("Status")
        for name, info in report["mandatory"].items():
            table.add_row(name, "mandatory", f"{info['status']} ({info['version']})")
        for name, info in report["optional"].items():
            table.add_row(name, "optional", info["status"])
        table.add_row("free_disk_gb", "host", str(report["free_disk_gb"]))
        table.add_row("phase1_usable", "summary", str(report["phase1_usable"]))
        console.print(table)
    if not report["phase1_usable"]:
        raise typer.Exit(1)


@config_app.command("show")
def config_show(
    config_file: Path | None = typer.Option(None, "--config", help="Optional TOML config file."),
    json_output: bool = typer.Option(True, "--json/--text", help="Emit redacted JSON output."),
) -> None:
    """Display active redacted configuration."""
    cfg = _load_runtime(config_file)
    redacted = cfg.to_redacted_dict()
    if json_output:
        _emit_json(redacted)
    else:
        console.print(redacted)


@project_app.command("create")
def project_create(
    name: str = typer.Argument(..., help="Project name."),
    description: str = typer.Option("", "--description", "-d", help="Project description."),
    domain: str = typer.Option("general", "--domain", help="Research domain."),
    config_file: Path | None = typer.Option(None, "--config", help="Optional TOML config file."),
    json_output: bool = typer.Option(False, "--json", help="Emit JSON output."),
) -> None:
    """Create and persist a new research project."""
    cfg = _load_runtime(config_file)
    db = MetadataDatabase(cfg.paths.database_path)
    try:
        db.initialize()
        project = ResearchProject(name=name, description=description, domain=domain)
        db.create_project(project)
        _record_audit(
            cfg,
            db,
            AuditEvent(
                event_type="project.created",
                actor="cli",
                action="project create",
                outcome="success",
                project_id=project.project_id,
                details={"name": project.name, "domain": project.domain},
            ),
        )
    except ResearchForgeError as exc:
        console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(1) from exc
    finally:
        db.close()

    if json_output:
        _emit_json(project.model_dump(mode="json"))
    else:
        console.print(f"[green]Created project[/green] {project.project_id} ({project.name})")


@project_app.command("list")
def project_list(
    config_file: Path | None = typer.Option(None, "--config", help="Optional TOML config file."),
    json_output: bool = typer.Option(False, "--json", help="Emit JSON output."),
) -> None:
    """List persisted research projects."""
    cfg = _load_runtime(config_file)
    db = MetadataDatabase(cfg.paths.database_path)
    try:
        db.initialize()
        projects = db.list_projects()
    finally:
        db.close()

    if json_output:
        _emit_json([p.model_dump(mode="json") for p in projects])
        return

    table = Table(title="Research Projects")
    table.add_column("ID", style="cyan")
    table.add_column("Name")
    table.add_column("Domain")
    for p in projects:
        table.add_row(p.project_id, p.name, p.domain)
    console.print(table)


@project_app.command("show")
def project_show(
    project_id: str = typer.Argument(..., help="Project ID."),
    config_file: Path | None = typer.Option(None, "--config", help="Optional TOML config file."),
    json_output: bool = typer.Option(False, "--json", help="Emit JSON output."),
) -> None:
    """Show metadata for a single project."""
    cfg = _load_runtime(config_file)
    db = MetadataDatabase(cfg.paths.database_path)
    try:
        db.initialize()
        project = db.get_project(project_id)
    except ResearchForgeError as exc:
        console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(1) from exc
    finally:
        db.close()

    if json_output:
        _emit_json(project.model_dump(mode="json"))
    else:
        console.print(project.model_dump(mode="json"))


@artifact_app.command("add")
def artifact_add(
    file_path: Path = typer.Argument(..., help="Path to local file to ingest."),
    kind: str = typer.Option("generic", "--kind", help="Artifact category label."),
    project_id: str | None = typer.Option(None, "--project-id", help="Optional project ID."),
    config_file: Path | None = typer.Option(None, "--config", help="Optional TOML config file."),
    json_output: bool = typer.Option(False, "--json", help="Emit JSON output."),
) -> None:
    """Ingest a local file into SHA-256 content-addressed storage."""
    cfg = _load_runtime(config_file)
    db = MetadataDatabase(cfg.paths.database_path)
    cas = ContentAddressedStore(cfg.paths.artifact_dir)
    try:
        db.initialize()
        ref, deduplicated = cas.ingest_file(file_path, kind=kind, project_id=project_id)
        db.register_artifact(ref)
        _record_audit(
            cfg,
            db,
            AuditEvent(
                event_type="artifact.registered",
                actor="cli",
                action="artifact add",
                outcome="success",
                project_id=project_id,
                details={
                    "artifact_id": ref.artifact_id,
                    "sha256": ref.sha256,
                    "deduplicated": deduplicated,
                },
            ),
        )
    except ResearchForgeError as exc:
        console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(1) from exc
    finally:
        db.close()

    payload = {**ref.model_dump(mode="json"), "deduplicated": deduplicated}
    if json_output:
        _emit_json(payload)
    else:
        tag = "deduplicated" if deduplicated else "stored"
        console.print(f"[green]Artifact {tag}[/green] sha256={ref.sha256} ({ref.size_bytes} B)")


@artifact_app.command("list")
def artifact_list(
    project_id: str | None = typer.Option(None, "--project-id", help="Filter by project ID."),
    config_file: Path | None = typer.Option(None, "--config", help="Optional TOML config file."),
    json_output: bool = typer.Option(False, "--json", help="Emit JSON output."),
) -> None:
    """List registered artifact metadata records."""
    cfg = _load_runtime(config_file)
    db = MetadataDatabase(cfg.paths.database_path)
    try:
        db.initialize()
        items = db.list_artifacts(project_id=project_id)
    finally:
        db.close()

    if json_output:
        _emit_json([a.model_dump(mode="json") for a in items])
        return

    table = Table(title="Artifacts")
    table.add_column("SHA-256", style="cyan")
    table.add_column("Name")
    table.add_column("Kind")
    table.add_column("Bytes")
    for a in items:
        table.add_row(a.sha256[:16] + "...", a.original_name, a.kind, str(a.size_bytes))
    console.print(table)


@artifact_app.command("verify")
def artifact_verify(
    sha256: str = typer.Argument(..., help="SHA-256 digest to verify."),
    config_file: Path | None = typer.Option(None, "--config", help="Optional TOML config file."),
    json_output: bool = typer.Option(False, "--json", help="Emit JSON output."),
) -> None:
    """Re-compute and verify SHA-256 integrity of a stored artifact."""
    cfg = _load_runtime(config_file)
    cas = ContentAddressedStore(cfg.paths.artifact_dir)
    try:
        cas.verify_digest(sha256)
    except ResearchForgeError as exc:
        if json_output:
            _emit_json({"sha256": sha256, "valid": False, "error": str(exc)})
        else:
            console.print(f"[red]Verification FAILED:[/red] {exc}")
        raise typer.Exit(1) from exc

    if json_output:
        _emit_json({"sha256": sha256.lower(), "valid": True})
    else:
        console.print(f"[green]OK[/green] SHA-256 verified: {sha256.lower()}")


# --- Phase 2: Literature Commands ---


@literature_app.command("providers")
def literature_providers(
    json_output: bool = typer.Option(False, "--json", help="Emit JSON output."),
) -> None:
    """List supported literature metadata providers and capabilities."""
    caps = [p.capabilities() for p in _get_providers(["arxiv", "openalex", "crossref"])]
    if json_output:
        _emit_json([asdict(c) for c in caps])
        return
    table = Table(title="Literature Providers")
    table.add_column("Provider", style="cyan")
    table.add_column("Search")
    table.add_column("DOI Lookup")
    table.add_column("ID Lookup")
    table.add_column("Auth Required")
    for c in caps:
        table.add_row(
            c.name,
            str(c.supports_search),
            str(c.supports_doi_lookup),
            str(c.supports_id_lookup),
            str(c.requires_auth),
        )
    console.print(table)


@literature_app.command("search")
def literature_search(
    query: str = typer.Argument(..., help="Search query text."),
    provider: list[str] = typer.Option(
        ["arxiv", "openalex"], "--provider", "-p", help="Providers to query."
    ),
    limit: int = typer.Option(5, "--limit", "-n", min=1, max=50),
    save: bool = typer.Option(True, "--save/--no-save", help="Persist results locally."),
    config_file: Path | None = typer.Option(None, "--config", help="Optional TOML config file."),
    json_output: bool = typer.Option(False, "--json", help="Emit JSON output."),
) -> None:
    """Search scientific providers, deduplicate, and optionally persist papers."""
    cfg = _load_runtime(config_file)
    all_papers: list[ScientificPaper] = []
    errors: list[dict[str, str]] = []
    lit_query = LiteratureQuery(text=query, limit=limit)
    for prov in _get_providers(provider):
        try:
            papers, _ = prov.search(lit_query)
            all_papers.extend(papers)
        except LiteratureHttpError as exc:
            errors.append({"provider": prov.capabilities().name, "error": str(exc)})

    canonical, decisions = deduplicate_papers(all_papers)
    if save and canonical:
        lit = LiteratureStore(cfg.paths.database_path)
        try:
            lit.initialize()
            for p in canonical:
                lit.upsert_paper(p)
        finally:
            lit.close()

    payload = {
        "query": query,
        "count": len(canonical),
        "dedup_events": len(decisions),
        "errors": errors,
        "papers": [p.model_dump(mode="json") for p in canonical],
    }
    if json_output:
        _emit_json(payload)
        return
    table = Table(title=f"Search Results ({len(canonical)} deduplicated)")
    table.add_column("Paper ID", style="cyan")
    table.add_column("Title")
    table.add_column("Year")
    for p in canonical:
        yr = str(p.publication_date.year) if p.publication_date and p.publication_date.year else ""
        table.add_row(p.paper_id[:12], p.title[:70], yr)
    console.print(table)
    if errors:
        console.print(f"[yellow]Provider warnings:[/yellow] {errors}")


@literature_app.command("show")
def literature_show(
    paper_id: str = typer.Argument(..., help="Persisted paper ID."),
    config_file: Path | None = typer.Option(None, "--config", help="Optional TOML config file."),
    json_output: bool = typer.Option(False, "--json", help="Emit JSON output."),
) -> None:
    """Show metadata for a locally stored paper."""
    cfg = _load_runtime(config_file)
    lit = LiteratureStore(cfg.paths.database_path)
    try:
        lit.initialize()
        paper = lit.get_paper(paper_id)
    except ResearchForgeError as exc:
        console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(1) from exc
    finally:
        lit.close()
    if json_output:
        _emit_json(paper.model_dump(mode="json"))
    else:
        console.print(paper.model_dump(mode="json"))


@literature_app.command("ingest")
def literature_ingest(
    pdf_path: Path = typer.Argument(..., help="Path to local PDF file."),
    paper_id: str | None = typer.Option(None, "--paper-id", help="Optional linked paper ID."),
    config_file: Path | None = typer.Option(None, "--config", help="Optional TOML config file."),
    json_output: bool = typer.Option(False, "--json", help="Emit JSON output."),
) -> None:
    """Ingest, parse, section-extract, chunk, and FTS-index a local PDF."""
    cfg = _load_runtime(config_file)
    cas = ContentAddressedStore(cfg.paths.artifact_dir)
    lit = LiteratureStore(cfg.paths.database_path)
    try:
        lit.initialize()
        doc, dedup = ingest_local_pdf(pdf_path, cas, paper_id=paper_id)
        parsed = parse_pdf_file(pdf_path)
        doc = doc.model_copy(
            update={
                "page_count": parsed.page_count,
                "extraction_status": parsed.status,
                "parser_name": parsed.parser_name,
                "parser_version": parsed.parser_version,
                "extraction_errors": parsed.errors,
            }
        )
        sections = extract_sections(doc.document_id, parsed)
        chunks = chunk_sections(sections, paper_id=paper_id)
        lit.save_document(doc)
        lit.save_sections(sections)
        lit.save_chunks(chunks)
    except ResearchForgeError as exc:
        console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(1) from exc
    finally:
        lit.close()

    payload = {
        "document_id": doc.document_id,
        "artifact_sha256": doc.artifact_sha256,
        "deduplicated": dedup,
        "status": str(doc.extraction_status),
        "pages": doc.page_count,
        "sections": len(sections),
        "chunks": len(chunks),
    }
    if json_output:
        _emit_json(payload)
    else:
        console.print(
            f"[green]Ingested PDF[/green] doc={doc.document_id} "
            f"status={doc.extraction_status} pages={doc.page_count} chunks={len(chunks)}"
        )


@literature_app.command("download")
def literature_download(
    url: str = typer.Argument(..., help="Open-access PDF URL."),
    approve: bool = typer.Option(False, "--approve", help="Explicitly approve download."),
    paper_id: str | None = typer.Option(None, "--paper-id", help="Optional linked paper ID."),
    config_file: Path | None = typer.Option(None, "--config", help="Optional TOML config file."),
    json_output: bool = typer.Option(False, "--json", help="Emit JSON output."),
) -> None:
    """Download an approved open-access PDF into CAS storage."""
    cfg = _load_runtime(config_file)
    cas = ContentAddressedStore(cfg.paths.artifact_dir)
    lit = LiteratureStore(cfg.paths.database_path)
    try:
        lit.initialize()
        doc, dedup = download_open_access_pdf(url, cas, paper_id=paper_id, approved=approve)
        lit.save_document(doc)
    except ResearchForgeError as exc:
        console.print(f"[red]Download blocked/failed:[/red] {exc}")
        raise typer.Exit(1) from exc
    finally:
        lit.close()
    payload = {**doc.model_dump(mode="json"), "deduplicated": dedup}
    if json_output:
        _emit_json(payload)
    else:
        console.print(f"[green]Downloaded PDF[/green] sha256={doc.artifact_sha256}")


@literature_app.command("retrieve")
def literature_retrieve(
    query: str = typer.Argument(..., help="Lexical search query."),
    target: str = typer.Option("papers", "--target", help="'papers' or 'chunks'."),
    limit: int = typer.Option(10, "--limit", "-n", min=1, max=50),
    collection_id: str | None = typer.Option(None, "--collection-id", help="Filter by collection."),
    config_file: Path | None = typer.Option(None, "--config", help="Optional TOML config file."),
    json_output: bool = typer.Option(False, "--json", help="Emit JSON output."),
) -> None:
    """Run local lexical (SQLite FTS5 + BM25) retrieval over indexed papers or chunks."""
    cfg = _load_runtime(config_file)
    lit = LiteratureStore(cfg.paths.database_path)
    try:
        lit.initialize()
        if target == "chunks":
            results = lit.search_chunks_lexical(query, limit=limit)
        else:
            results = lit.search_papers_lexical(query, limit=limit, collection_id=collection_id)
    finally:
        lit.close()

    if json_output:
        _emit_json([r.model_dump(mode="json") for r in results])
        return
    table = Table(title=f"Lexical Retrieval ({len(results)} hits)")
    table.add_column("Rank")
    table.add_column("Score")
    table.add_column("ID / Title")
    for r in results:
        label = r.title or r.chunk_id or r.paper_id or ""
        table.add_row(str(r.rank), f"{r.score:.3f}", label[:72])
    console.print(table)


# --- Citation Commands ---


@citation_app.command("resolve")
def citation_resolve(
    raw: str = typer.Argument(..., help="Raw citation text."),
    doi: str | None = typer.Option(None, "--doi", help="Optional DOI."),
    arxiv_id: str | None = typer.Option(None, "--arxiv-id", help="Optional arXiv ID."),
    title: str | None = typer.Option(None, "--title", help="Optional title."),
    config_file: Path | None = typer.Option(None, "--config", help="Optional TOML config file."),
    json_output: bool = typer.Option(True, "--json/--text"),
) -> None:
    """Resolve a citation against Crossref, OpenAlex, and arXiv."""
    cfg = _load_runtime(config_file)
    cit = CitationReference(raw_citation=raw, doi=doi, arxiv_id=arxiv_id, title=title)
    res = resolve_citation(cit, _get_providers(["crossref", "openalex", "arxiv"]))
    lit = LiteratureStore(cfg.paths.database_path)
    try:
        lit.initialize()
        if res.matched_paper:
            lit.upsert_paper(res.matched_paper)
        lit.save_citation_resolution(res)
    finally:
        lit.close()
    if json_output:
        _emit_json(res.model_dump(mode="json"))


@citation_app.command("export")
def citation_export(
    fmt: str = typer.Option("bibtex", "--format", "-f", help="bibtex | json | text"),
    collection_id: str | None = typer.Option(None, "--collection-id"),
    config_file: Path | None = typer.Option(None, "--config", help="Optional TOML config file."),
) -> None:
    """Export stored citations as BibTeX, JSON, or human-readable text."""
    cfg = _load_runtime(config_file)
    lit = LiteratureStore(cfg.paths.database_path)
    try:
        lit.initialize()
        papers = (
            lit.list_collection_papers(collection_id)
            if collection_id
            else lit.list_papers(limit=500)
        )
    finally:
        lit.close()
    typer.echo(export_citations(papers, fmt=fmt))


# --- Collection Commands ---


@collection_app.command("create")
def collection_create(
    name: str = typer.Argument(..., help="Unique collection name."),
    objective: str = typer.Option("", "--objective"),
    description: str = typer.Option("", "--description", "-d"),
    config_file: Path | None = typer.Option(None, "--config", help="Optional TOML config file."),
    json_output: bool = typer.Option(False, "--json"),
) -> None:
    cfg = _load_runtime(config_file)
    lit = LiteratureStore(cfg.paths.database_path)
    try:
        lit.initialize()
        col = lit.create_collection(
            ResearchCollection(name=name, objective=objective, description=description)
        )
    except ResearchForgeError as exc:
        console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(1) from exc
    finally:
        lit.close()
    if json_output:
        _emit_json(col.model_dump(mode="json"))
    else:
        console.print(f"[green]Created collection[/green] {col.collection_id} ({col.name})")


@collection_app.command("list")
def collection_list(
    config_file: Path | None = typer.Option(None, "--config", help="Optional TOML config file."),
    json_output: bool = typer.Option(False, "--json"),
) -> None:
    cfg = _load_runtime(config_file)
    lit = LiteratureStore(cfg.paths.database_path)
    try:
        lit.initialize()
        items = lit.list_collections()
    finally:
        lit.close()
    if json_output:
        _emit_json([c.model_dump(mode="json") for c in items])
        return
    table = Table(title="Research Collections")
    table.add_column("ID", style="cyan")
    table.add_column("Name")
    for c in items:
        table.add_row(c.collection_id, c.name)
    console.print(table)


@collection_app.command("add")
def collection_add(
    collection_id: str = typer.Argument(...),
    paper_id: str = typer.Argument(...),
    config_file: Path | None = typer.Option(None, "--config", help="Optional TOML config file."),
) -> None:
    cfg = _load_runtime(config_file)
    lit = LiteratureStore(cfg.paths.database_path)
    try:
        lit.initialize()
        lit.add_paper_to_collection(collection_id, paper_id)
    finally:
        lit.close()
    console.print(f"[green]Added[/green] {paper_id} to collection {collection_id}")


@collection_app.command("show")
def collection_show(
    collection_id: str = typer.Argument(...),
    config_file: Path | None = typer.Option(None, "--config", help="Optional TOML config file."),
    json_output: bool = typer.Option(False, "--json"),
) -> None:
    cfg = _load_runtime(config_file)
    lit = LiteratureStore(cfg.paths.database_path)
    try:
        lit.initialize()
        col = lit.get_collection(collection_id)
        papers = lit.list_collection_papers(collection_id)
    except ResearchForgeError as exc:
        console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(1) from exc
    finally:
        lit.close()
    payload = {
        "collection": col.model_dump(mode="json"),
        "papers": [p.model_dump(mode="json") for p in papers],
    }
    if json_output:
        _emit_json(payload)
    else:
        console.print(f"{col.name} ({len(papers)} papers)")


# --- Knowledge Graph Commands ---


@graph_app.command("build")
def graph_build(
    config_file: Path | None = typer.Option(None, "--config", help="Optional TOML config file."),
    json_output: bool = typer.Option(False, "--json"),
) -> None:
    """Build and persist the provenance-backed knowledge graph from stored papers."""
    cfg = _load_runtime(config_file)
    lit = LiteratureStore(cfg.paths.database_path)
    try:
        lit.initialize()
        papers = lit.list_papers(limit=1000)
        kg = ScientificKnowledgeGraph()
        kg.ingest_papers(papers)
        nodes, edges = kg.to_records()
        lit.save_graph(nodes, edges)
        stats = kg.stats()
    finally:
        lit.close()
    if json_output:
        _emit_json(stats)
    else:
        console.print(
            f"[green]Graph built[/green] nodes={stats['node_count']} edges={stats['edge_count']}"
        )


@graph_app.command("stats")
def graph_stats(
    config_file: Path | None = typer.Option(None, "--config", help="Optional TOML config file."),
    json_output: bool = typer.Option(True, "--json/--text"),
) -> None:
    cfg = _load_runtime(config_file)
    lit = LiteratureStore(cfg.paths.database_path)
    try:
        lit.initialize()
        nodes, edges = lit.load_graph()
    finally:
        lit.close()
    stats = ScientificKnowledgeGraph.from_records(nodes, edges).stats()
    if json_output:
        _emit_json(stats)
    else:
        console.print(stats)


@graph_app.command("export")
def graph_export(
    output: Path = typer.Argument(..., help="Output file path (.json or .graphml)."),
    config_file: Path | None = typer.Option(None, "--config", help="Optional TOML config file."),
) -> None:
    cfg = _load_runtime(config_file)
    lit = LiteratureStore(cfg.paths.database_path)
    try:
        lit.initialize()
        nodes, edges = lit.load_graph()
    finally:
        lit.close()
    kg = ScientificKnowledgeGraph.from_records(nodes, edges)
    if output.suffix.lower() == ".graphml":
        kg.export_graphml(output)
    else:
        kg.export_json(output)
    console.print(f"[green]Exported knowledge graph[/green] -> {output}")


# --- Phase 3: LLM, Tool & Research Workflow Commands ---


def _build_default_llm_registry() -> ProviderRegistry:
    reg = ProviderRegistry(allow_external_inference=False)
    reg.register(MockLLMProvider(), set_default=True)
    reg.register(build_ollama_provider(), enabled=False)
    reg.register(OpenAICompatibleProvider(), enabled=False)
    return reg


@llm_app.command("providers")
def llm_providers(json_output: bool = typer.Option(True, "--json/--text")) -> None:
    """List registered LLM providers and health status (no live paid calls)."""
    health = [h.model_dump(mode="json") for h in _build_default_llm_registry().list_health()]
    if json_output:
        _emit_json(health)
    else:
        for h in health:
            console.print(f"{h['provider']}: available={h['available']} mock={h['is_mock']}")


@llm_app.command("test")
def llm_test(
    provider_name: str = typer.Option("mock", "--provider", "-p"),
    json_output: bool = typer.Option(True, "--json/--text"),
) -> None:
    """Run deterministic mock inference test (refuses unapproved paid live calls)."""
    reg = _build_default_llm_registry()
    if provider_name != "mock":
        console.print(
            "[yellow]Live external LLM inference disabled by default; use --provider mock.[/yellow]"
        )
        raise typer.Exit(2)
    prov = reg.get("mock")
    resp = prov.generate(
        LLMRequest(
            messages=(ChatMessage(role=MessageRole.USER, content="ping"),),
            model_id="mock-deterministic-v1",
        )
    )
    if json_output:
        _emit_json(resp.model_dump(mode="json"))
    else:
        console.print(f"mock response: {resp.content} (is_mock={resp.is_mock})")


@tool_app.command("list")
def tool_list(json_output: bool = typer.Option(True, "--json/--text")) -> None:
    """List registered tools and their declared permission scopes."""
    reg = ToolRegistry()
    register_default_tools(reg)
    defs = [d.model_dump(mode="json") for d in reg.list_definitions()]
    if json_output:
        _emit_json(defs)
    else:
        for d in defs:
            console.print(f"{d['name']} ({d['risk_level']}): {d['description']}")


@tool_app.command("show")
def tool_show(name: str = typer.Argument(...)) -> None:
    """Show metadata and permissions for a registered tool."""
    reg = ToolRegistry()
    register_default_tools(reg)
    try:
        defn = reg.get_definition(name)
    except ResearchForgeError as exc:
        console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(1) from exc
    _emit_json(defn.model_dump(mode="json"))


@research_app.command("create")
def research_create(
    objective: str = typer.Argument(..., help="Natural-language research objective."),
    config_file: Path | None = typer.Option(None, "--config"),
    json_output: bool = typer.Option(True, "--json/--text"),
) -> None:
    """Create a persisted research planning workflow (mock provider default)."""
    cfg = _load_runtime(config_file)
    store = OrchestrationStore(cfg.paths.database_path)
    try:
        store.initialize()
        orch = ResearchOrchestrator(
            store=store, provider=MockLLMProvider(), model_id="mock-deterministic-v1"
        )
        state = orch.create_workflow(objective)
    finally:
        store.close()
    if json_output:
        _emit_json(state.model_dump(mode="json"))
    else:
        console.print(f"[green]Created workflow[/green] {state.workflow_id} ({state.stage})")


@research_app.command("status")
def research_status(
    workflow_id: str = typer.Argument(...),
    config_file: Path | None = typer.Option(None, "--config"),
    json_output: bool = typer.Option(True, "--json/--text"),
) -> None:
    cfg = _load_runtime(config_file)
    store = OrchestrationStore(cfg.paths.database_path)
    try:
        store.initialize()
        state = store.get_workflow(workflow_id)
    except ResearchForgeError as exc:
        console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(1) from exc
    finally:
        store.close()
    payload = {
        "workflow_id": state.workflow_id,
        "stage": str(state.stage),
        "is_mock_run": state.is_mock_run,
        "plan_sha256": state.plan_sha256,
        "error": state.error,
    }
    if json_output:
        _emit_json(payload)
    else:
        console.print(payload)


@research_app.command("inspect")
def research_inspect(
    workflow_id: str = typer.Argument(...),
    config_file: Path | None = typer.Option(None, "--config"),
) -> None:
    cfg = _load_runtime(config_file)
    store = OrchestrationStore(cfg.paths.database_path)
    try:
        store.initialize()
        state = store.get_workflow(workflow_id)
        history = store.get_stage_history(workflow_id)
    except ResearchForgeError as exc:
        console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(1) from exc
    finally:
        store.close()
    _emit_json({"workflow": state.model_dump(mode="json"), "stage_history": history})


@research_app.command("approve")
def research_approve(
    workflow_id: str = typer.Argument(...),
    plan_sha256: str = typer.Option(..., "--plan-sha256"),
    actor: str = typer.Option("researcher", "--by"),
    rationale: str = typer.Option("", "--rationale"),
    config_file: Path | None = typer.Option(None, "--config"),
) -> None:
    cfg = _load_runtime(config_file)
    store = OrchestrationStore(cfg.paths.database_path)
    try:
        store.initialize()
        orch = ResearchOrchestrator(
            store=store, provider=MockLLMProvider(), model_id="mock-deterministic-v1"
        )
        updated = orch.approve_plan(
            workflow_id, expected_plan_sha256=plan_sha256, decided_by=actor, rationale=rationale
        )
    except ResearchForgeError as exc:
        console.print(f"[red]Approval failed:[/red] {exc}")
        raise typer.Exit(1) from exc
    finally:
        store.close()
    _emit_json({"workflow_id": updated.workflow_id, "stage": str(updated.stage)})


@research_app.command("reject")
def research_reject(
    workflow_id: str = typer.Argument(...),
    actor: str = typer.Option("researcher", "--by"),
    rationale: str = typer.Option("Rejected by reviewer", "--rationale"),
    config_file: Path | None = typer.Option(None, "--config"),
) -> None:
    cfg = _load_runtime(config_file)
    store = OrchestrationStore(cfg.paths.database_path)
    try:
        store.initialize()
        orch = ResearchOrchestrator(
            store=store, provider=MockLLMProvider(), model_id="mock-deterministic-v1"
        )
        updated = orch.reject_plan(workflow_id, decided_by=actor, rationale=rationale)
    finally:
        store.close()
    _emit_json({"workflow_id": updated.workflow_id, "stage": str(updated.stage)})


@research_app.command("cancel")
def research_cancel(
    workflow_id: str = typer.Argument(...),
    reason: str = typer.Option("Cancelled by user", "--reason"),
    config_file: Path | None = typer.Option(None, "--config"),
) -> None:
    cfg = _load_runtime(config_file)
    store = OrchestrationStore(cfg.paths.database_path)
    try:
        store.initialize()
        orch = ResearchOrchestrator(
            store=store, provider=MockLLMProvider(), model_id="mock-deterministic-v1"
        )
        updated = orch.cancel(workflow_id, reason=reason)
    finally:
        store.close()
    _emit_json({"workflow_id": updated.workflow_id, "stage": str(updated.stage)})


@research_app.command("export")
def research_export(
    workflow_id: str = typer.Argument(...),
    output: Path = typer.Argument(...),
    config_file: Path | None = typer.Option(None, "--config"),
) -> None:
    cfg = _load_runtime(config_file)
    store = OrchestrationStore(cfg.paths.database_path)
    try:
        store.initialize()
        store.export_workflow_json(workflow_id, output)
    finally:
        store.close()
    console.print(f"[green]Exported workflow[/green] -> {output}")


# --- Phase 4: Sandbox, Code Validation & Execution Inspection Commands ---


@sandbox_app.command("status")
def sandbox_status(json_output: bool = typer.Option(True, "--json/--text")) -> None:
    """Report native Docker, WSL2 Docker readiness, and mock backend status."""
    import os
    import tempfile

    readiness_path = (
        Path(os.environ.get("LOCALAPPDATA", tempfile.gettempdir()))
        / "ResearchForgeAI"
        / "execution_readiness.json"
    )
    readiness = load_readiness(readiness_path)
    wsl_avail = WslDockerRunner().is_available()
    wsl_ready = readiness is not None and readiness.is_ready_for(image_id=APPROVED_IMAGE_ID)
    items = [
        DockerExecutionBackend().health().model_dump(mode="json"),
        {
            "backend_name": "docker_wsl2",
            "available": wsl_avail,
            "execution_enabled": wsl_avail and wsl_ready,
            "is_mock": False,
            "detail": (
                f"WSL2 Docker readiness verified for {APPROVED_IMAGE_ID[:19]}..."
                if wsl_ready
                else "WSL2 Docker readiness record missing or invalidated (fail closed)."
            ),
            "readiness_record_path": str(readiness_path),
            "readiness_verified": wsl_ready,
        },
        MockExecutionBackend().health().model_dump(mode="json"),
    ]
    if json_output:
        _emit_json(items)
    else:
        for it in items:
            console.print(
                f"{it['backend_name']}: available={it['available']} "
                f"enabled={it['execution_enabled']} — {it['detail']}"
            )


@sandbox_app.command("capabilities")
def sandbox_capabilities(json_output: bool = typer.Option(True, "--json/--text")) -> None:
    """Show declared isolation capabilities for each execution backend."""
    items = [
        DockerExecutionBackend().capabilities().model_dump(mode="json"),
        MockExecutionBackend().capabilities().model_dump(mode="json"),
    ]
    _emit_json(items) if json_output else console.print(items)


@code_app.command("validate")
def code_validate(
    project_json: Path = typer.Argument(..., help="Path to GeneratedProject JSON file."),
    json_output: bool = typer.Option(True, "--json/--text"),
) -> None:
    """Statically validate a structured GeneratedProject JSON without executing code."""
    try:
        proj = GeneratedProject.model_validate_json(project_json.read_text(encoding="utf-8"))
        res = validate_generated_project(proj)
    except (OSError, ValueError, ResearchForgeError) as exc:
        console.print(f"[red]Validation error:[/red] {exc}")
        raise typer.Exit(1) from exc
    if json_output:
        _emit_json(res.model_dump(mode="json"))
    if res.has_blocking_findings:
        raise typer.Exit(1)


@execution_app.command("status")
def execution_status_cmd(
    execution_id: str = typer.Argument(...),
    config_file: Path | None = typer.Option(None, "--config"),
) -> None:
    """Inspect a persisted execution run record."""
    cfg = _load_runtime(config_file)
    store = ExecutionStore(cfg.paths.database_path)
    try:
        store.initialize()
        res = store.get_execution_result(execution_id)
    except ResearchForgeError as exc:
        console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(1) from exc
    finally:
        store.close()
    _emit_json(res.model_dump(mode="json"))


# --- Phase 5: Dataset, Scientific Algorithm & Benchmark Commands ---


@dataset_app.command("list")
def dataset_list(json_output: bool = typer.Option(True, "--json/--text")) -> None:
    items = [d.model_dump(mode="json") for d in BUILTIN_DATASETS.values()]
    _emit_json(items) if json_output else console.print(items)


@dataset_app.command("inspect")
def dataset_inspect(dataset_id: str = typer.Argument(...)) -> None:
    try:
        ds = get_dataset(dataset_id)
    except ResearchForgeError as exc:
        console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(1) from exc
    _emit_json(ds.model_dump(mode="json"))


@model_app.command("list")
def model_list(json_output: bool = typer.Option(True, "--json/--text")) -> None:
    items = [m.model_dump(mode="json") for m in SCIENTIFIC_ALGORITHMS.values()]
    _emit_json(items) if json_output else console.print(items)


@model_app.command("inspect")
def model_inspect(model_id: str = typer.Argument(...)) -> None:
    try:
        spec = get_algorithm(model_id)
    except ResearchForgeError as exc:
        console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(1) from exc
    _emit_json(spec.model_dump(mode="json"))


@model_app.command("validate-config")
def model_validate_config_cmd(
    model_id: str = typer.Argument(...),
    params_json: str = typer.Option("{}", "--params"),
) -> None:
    try:
        params = json.loads(params_json)
        errors = validate_model_config(model_id, params)
    except (ValueError, ResearchForgeError) as exc:
        console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(1) from exc
    _emit_json({"model_id": model_id, "valid": len(errors) == 0, "errors": errors})
    if errors:
        raise typer.Exit(1)


@benchmark_app.command("list")
def benchmark_list(config_file: Path | None = typer.Option(None, "--config")) -> None:
    cfg = _load_runtime(config_file)
    store = ExperimentStore(cfg.paths.database_path)
    try:
        store.initialize()
        groups = [g.model_dump(mode="json") for g in store.list_groups()]
    finally:
        store.close()
    _emit_json(groups)


@benchmark_app.command("prepare")
def benchmark_prepare(
    name: str = typer.Option("mvp-tabular-3x3x3", "--name"),
    config_file: Path | None = typer.Option(None, "--config"),
) -> None:
    """Prepare the 27-run MVP matrix (does NOT execute without separate approval)."""
    cfg = _load_runtime(config_file)
    group, runs = expand_experiment_matrix(
        name=name,
        datasets=MVP_BENCHMARK_DATASETS,
        models=MVP_BENCHMARK_MODELS,
        seeds=MVP_BENCHMARK_SEEDS,
        objective=(
            "Compare Logistic Regression, Random Forest, and SVM across three built-in "
            "classification datasets over three deterministic seeds."
        ),
    )
    store = ExperimentStore(cfg.paths.database_path)
    try:
        store.initialize()
        store.save_group(group, runs)
    finally:
        store.close()
    _emit_json(
        {
            "group": group.model_dump(mode="json"),
            "template_sha256": template_sha256(),
            "note": "PREPARED ONLY - explicit approval required before execution.",
        }
    )


@benchmark_app.command("inspect")
def benchmark_inspect(
    group_id: str = typer.Argument(...),
    config_file: Path | None = typer.Option(None, "--config"),
) -> None:
    cfg = _load_runtime(config_file)
    store = ExperimentStore(cfg.paths.database_path)
    try:
        store.initialize()
        group = store.get_group(group_id)
        runs = store.list_group_runs(group_id)
    except ResearchForgeError as exc:
        console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(1) from exc
    finally:
        store.close()
    _emit_json(
        {
            "group": group.model_dump(mode="json"),
            "run_count": len(runs),
            "runs": [
                {
                    "run_id": r.run_id,
                    "dataset": r.config.dataset_id,
                    "model": r.config.model_id,
                    "seed": r.config.seed,
                    "status": str(r.status),
                    "config_sha256": r.config_sha256,
                }
                for r in runs
            ],
        }
    )


@benchmark_app.command("approve")
def benchmark_approve(
    group_id: str = typer.Argument(...),
    approved_by: str = typer.Option(..., "--approved-by", help="Reviewer identity."),
    note: str = typer.Option("", "--note"),
    ttl_hours: int = typer.Option(24, "--ttl-hours"),
    config_file: Path | None = typer.Option(None, "--config"),
) -> None:
    """Create a hash-bound execution approval for an immutable benchmark group."""
    cfg = _load_runtime(config_file)
    store = ExperimentStore(cfg.paths.database_path)
    try:
        store.initialize()
        group = store.get_group(group_id)
        runs = store.list_group_runs(group_id)
        approval = create_group_approval(
            group, runs, approved_by=approved_by, note=note, ttl_hours=ttl_hours
        )
        store.save_group_approval(approval)
        updated = group.model_copy(
            update={
                "approval_granted": True,
                "approved_by": approved_by,
                "status": ExperimentStatus.APPROVED,
            }
        )
        store.update_group(updated)
    except ResearchForgeError as exc:
        console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(1) from exc
    finally:
        store.close()
    _emit_json(approval.model_dump(mode="json"))


@benchmark_app.command("run")
def benchmark_run(
    group_id: str = typer.Argument(...),
    run_tag: str = typer.Option("benchmark", "--tag"),
    limit: int | None = typer.Option(None, "--limit"),
    config_file: Path | None = typer.Option(None, "--config"),
) -> None:
    """Execute eligible pending runs sequentially inside the hardened Docker sandbox."""
    cfg = _load_runtime(config_file)
    store = ExperimentStore(cfg.paths.database_path)
    try:
        store.initialize()
        approval = store.get_group_approval(group_id)
        runner = ExperimentRunner(store=store)
        scheduler = SequentialScheduler(store=store, runner=runner)
        result = scheduler.run_group(
            group_id=group_id, approval=approval, run_tag=run_tag, limit=limit
        )
    except ResearchForgeError as exc:
        console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(1) from exc
    finally:
        store.close()
    _emit_json(
        {
            "group_id": result.group_id,
            "group_status": str(result.group_status),
            "executed_count": result.executed_count,
            "completed_count": result.completed_count,
            "failed_count": result.failed_count,
            "skipped_count": result.skipped_count,
        }
    )


@benchmark_app.command("status")
def benchmark_status(
    group_id: str = typer.Argument(...),
    config_file: Path | None = typer.Option(None, "--config"),
) -> None:
    """Show run counts by status for a benchmark group."""
    cfg = _load_runtime(config_file)
    store = ExperimentStore(cfg.paths.database_path)
    try:
        store.initialize()
        group = store.get_group(group_id)
        runs = store.list_group_runs(group_id)
    except ResearchForgeError as exc:
        console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(1) from exc
    finally:
        store.close()
    counts: dict[str, int] = {}
    for r in runs:
        counts[str(r.status)] = counts.get(str(r.status), 0) + 1
    _emit_json(
        {
            "group_id": group.group_id,
            "group_status": str(group.status),
            "approval_granted": group.approval_granted,
            "total_runs": len(runs),
            "status_counts": counts,
        }
    )


@benchmark_app.command("report")
def benchmark_report(
    group_id: str = typer.Argument(...),
    config_file: Path | None = typer.Option(None, "--config"),
) -> None:
    """Emit multi-seed aggregate metrics preserving failed runs."""
    cfg = _load_runtime(config_file)
    store = ExperimentStore(cfg.paths.database_path)
    try:
        store.initialize()
        runs = store.list_group_runs(group_id)
    except ResearchForgeError as exc:
        console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(1) from exc
    finally:
        store.close()
    summaries = [s.model_dump(mode="json") for s in aggregate_experiment_runs(runs)]
    _emit_json({"group_id": group_id, "aggregates": summaries})


@experiment_app.command("inspect")
def experiment_inspect(
    run_id: str = typer.Argument(...),
    config_file: Path | None = typer.Option(None, "--config"),
) -> None:
    """Inspect a persisted experiment run record and its transition history."""
    cfg = _load_runtime(config_file)
    store = ExperimentStore(cfg.paths.database_path)
    try:
        store.initialize()
        run = store.get_run(run_id)
        transitions = store.list_transitions(run_id)
    except ResearchForgeError as exc:
        console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(1) from exc
    finally:
        store.close()
    _emit_json({"run": run.model_dump(mode="json"), "transitions": transitions})


@experiment_app.command("metrics")
def experiment_metrics(
    run_id: str = typer.Argument(...),
    config_file: Path | None = typer.Option(None, "--config"),
) -> None:
    """Display reported and independently verified metrics for a run."""
    cfg = _load_runtime(config_file)
    store = ExperimentStore(cfg.paths.database_path)
    try:
        store.initialize()
        run = store.get_run(run_id)
    except ResearchForgeError as exc:
        console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(1) from exc
    finally:
        store.close()
    _emit_json(
        {
            "run_id": run.run_id,
            "status": str(run.status),
            "metrics_verified": run.metrics_verified,
            "metrics": run.metrics,
            "recomputed": run.recomputed_metrics,
        }
    )


# --- Phase 6: Failure Diagnosis & Optimization CLI Commands ---


@debug_app.command("fixtures")
def debug_fixtures() -> None:
    """Evaluate deterministic rule diagnosis on 12 synthetic labeled failure fixtures."""
    _emit_json(evaluate_diagnosis_benchmark())


@debug_app.command("list")
def debug_list(config_file: Path | None = typer.Option(None, "--config")) -> None:
    """List persisted failure records."""
    cfg = _load_runtime(config_file)
    store = DebuggingStore(cfg.paths.database_path)
    try:
        store.initialize()
        items = [f.model_dump(mode="json") for f in store.list_failures()]
    finally:
        store.close()
    _emit_json(items)


@debug_app.command("inspect")
def debug_inspect(
    failure_id: str = typer.Argument(...),
    config_file: Path | None = typer.Option(None, "--config"),
) -> None:
    """Inspect a persisted failure record and its redacted evidence."""
    cfg = _load_runtime(config_file)
    store = DebuggingStore(cfg.paths.database_path)
    try:
        store.initialize()
        rec = store.get_failure(failure_id)
    except ResearchForgeError as exc:
        console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(1) from exc
    finally:
        store.close()
    _emit_json(rec.model_dump(mode="json"))


@debug_app.command("diagnose")
def debug_diagnose(
    failure_id: str = typer.Argument(...),
    config_file: Path | None = typer.Option(None, "--config"),
) -> None:
    """Run deterministic rule-based diagnosis and persist the result."""
    cfg = _load_runtime(config_file)
    store = DebuggingStore(cfg.paths.database_path)
    try:
        store.initialize()
        rec = store.get_failure(failure_id)
        diag = diagnose_failure(rec)
        store.save_diagnosis(diag)
    except ResearchForgeError as exc:
        console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(1) from exc
    finally:
        store.close()
    _emit_json(diag.model_dump(mode="json"))


@debug_app.command("training-records")
def debug_training_records(config_file: Path | None = typer.Option(None, "--config")) -> None:
    """List provenance-tagged debugger training records."""
    cfg = _load_runtime(config_file)
    store = DebuggingStore(cfg.paths.database_path)
    try:
        store.initialize()
        items = [r.model_dump(mode="json") for r in store.list_training_records()]
    finally:
        store.close()
    _emit_json(items)


@optimize_app.command("strategies")
def optimize_strategies() -> None:
    """List implemented optimization strategies and deferred Optuna status."""
    _emit_json(
        {
            "available": sorted(AVAILABLE_STRATEGIES),
            "deferred": [
                {
                    "name": "optuna_tpe",
                    "status": "DEFERRED_PENDING_DEPENDENCY_APPROVAL",
                    "reason": "Optuna is not installed without explicit user approval.",
                }
            ],
        }
    )


@optimize_app.command("spaces")
def optimize_spaces() -> None:
    """Show frozen approved hyperparameter search spaces."""
    _emit_json({k: v.model_dump(mode="json") for k, v in APPROVED_SEARCH_SPACES.items()})


@optimize_app.command("prepare")
def optimize_prepare(
    name: str = typer.Option("phase6-pilot-bc-lr", "--name"),
    dataset_id: str = typer.Option("breast_cancer", "--dataset"),
    model_id: str = typer.Option("logistic_regression", "--model"),
    strategy: str = typer.Option("random_search", "--strategy"),
    max_trials: int = typer.Option(5, "--trials"),
    study_seed: int = typer.Option(42, "--seed"),
    config_file: Path | None = typer.Option(None, "--config"),
) -> None:
    """Deterministically prepare a study & trial queue (does NOT execute)."""
    cfg = _load_runtime(config_file)
    try:
        study, trials = prepare_optimization_study(
            name=name,
            dataset_id=dataset_id,
            model_id=model_id,
            strategy_name=strategy,
            max_trials=max_trials,
            study_seed=study_seed,
        )
    except ResearchForgeError as exc:
        console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(1) from exc
    store = OptimizationStore(cfg.paths.database_path)
    try:
        store.initialize()
        store.save_study(study, trials)
    finally:
        store.close()
    _emit_json(
        {
            "study": study.model_dump(mode="json"),
            "trial_count": len(trials),
            "note": "PREPARED ONLY - explicit approval required before execution.",
        }
    )


@optimize_app.command("inspect")
def optimize_inspect(
    study_id: str = typer.Argument(...),
    config_file: Path | None = typer.Option(None, "--config"),
) -> None:
    """Inspect a persisted optimization study and its trials."""
    cfg = _load_runtime(config_file)
    store = OptimizationStore(cfg.paths.database_path)
    try:
        store.initialize()
        study = store.get_study(study_id)
        trials = store.list_trials(study_id)
    except ResearchForgeError as exc:
        console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(1) from exc
    finally:
        store.close()
    _emit_json(
        {
            "study": study.model_dump(mode="json"),
            "trials": [t.model_dump(mode="json") for t in trials],
        }
    )


@optimize_app.command("approve")
def optimize_approve(
    study_id: str = typer.Argument(...),
    approved_by: str = typer.Option(..., "--approved-by"),
    ttl_hours: int = typer.Option(24, "--ttl-hours"),
    config_file: Path | None = typer.Option(None, "--config"),
) -> None:
    """Create bounded dynamic-trial approval for a study (does NOT execute)."""
    cfg = _load_runtime(config_file)
    store = OptimizationStore(cfg.paths.database_path)
    try:
        store.initialize()
        study = store.get_study(study_id)
        approval = create_optimization_approval(study, approved_by=approved_by, ttl_hours=ttl_hours)
        store.save_approval(approval)
        store.update_study(
            study.model_copy(
                update={
                    "approval_granted": True,
                    "approved_by": approved_by,
                    "status": StudyStatus.APPROVED,
                }
            )
        )
    except ResearchForgeError as exc:
        console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(1) from exc
    finally:
        store.close()
    _emit_json(approval.model_dump(mode="json"))


@optimize_app.command("status")
def optimize_status(
    study_id: str = typer.Argument(...),
    config_file: Path | None = typer.Option(None, "--config"),
) -> None:
    """Show status and trial counts for an optimization study."""
    cfg = _load_runtime(config_file)
    store = OptimizationStore(cfg.paths.database_path)
    try:
        store.initialize()
        study = store.get_study(study_id)
        trials = store.list_trials(study_id)
    except ResearchForgeError as exc:
        console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(1) from exc
    finally:
        store.close()
    counts: dict[str, int] = {}
    for t in trials:
        counts[str(t.status)] = counts.get(str(t.status), 0) + 1
    _emit_json(
        {
            "study_id": study.study_id,
            "status": str(study.status),
            "approval_granted": study.approval_granted,
            "trial_counts": counts,
        }
    )


@optimize_app.command("best")
def optimize_best(
    study_id: str = typer.Argument(...),
    config_file: Path | None = typer.Option(None, "--config"),
) -> None:
    """Select the best eligible feasible trial using validation metrics only."""
    cfg = _load_runtime(config_file)
    store = OptimizationStore(cfg.paths.database_path)
    try:
        store.initialize()
        study = store.get_study(study_id)
        trials = store.list_trials(study_id)
    except ResearchForgeError as exc:
        console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(1) from exc
    finally:
        store.close()
    res = select_best_trial(study_id, trials, study.objective)
    _emit_json(res.model_dump(mode="json"))


@optimize_app.command("cancel")
def optimize_cancel(
    study_id: str = typer.Argument(...),
    config_file: Path | None = typer.Option(None, "--config"),
) -> None:
    """Mark an optimization study cancelled."""
    cfg = _load_runtime(config_file)
    store = OptimizationStore(cfg.paths.database_path)
    try:
        store.initialize()
        study = store.get_study(study_id)
        updated = study.model_copy(update={"status": StudyStatus.CANCELLED})
        store.update_study(updated)
    except ResearchForgeError as exc:
        console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(1) from exc
    finally:
        store.close()
    _emit_json({"study_id": study_id, "status": str(updated.status)})


# --- Phase 7: Statistical Analysis, Verification & Integrity CLI ---


@stats_app.command("methods")
def stats_methods() -> None:
    """List supported pure-Python statistical methods."""
    _emit_json(
        {
            "descriptive": ["mean", "median", "sample_std", "sample_var", "iqr", "std_error"],
            "confidence_intervals": ["paired_bootstrap", "wilson_score"],
            "hypothesis_tests": ["paired_permutation", "mcnemar_exact"],
            "corrections": ["BONFERRONI", "HOLM", "BENJAMINI_HOCHBERG"],
            "effect_sizes": ["absolute_diff", "relative_diff", "cohens_d", "hedges_g"],
        }
    )


@stats_app.command("describe")
def stats_describe(
    values_json: str = typer.Argument(..., help="JSON list of numeric values."),
) -> None:
    """Compute descriptive statistics handling empty/single/non-finite values."""
    vals = json.loads(values_json)
    _emit_json(compute_descriptive_stats(vals).model_dump(mode="json"))


@stats_app.command("correct")
def stats_correct(
    p_values_json: str = typer.Argument(..., help="JSON list of p-values."),
    method: str = typer.Option("HOLM", "--method"),
    alpha: float = typer.Option(0.05, "--alpha"),
) -> None:
    """Apply Bonferroni, Holm, or Benjamini-Hochberg correction."""
    pvals = [float(x) for x in json.loads(p_values_json)]
    res = apply_multiple_comparison_correction(
        pvals, method=CorrectionMethod(method.upper()), alpha=alpha
    )
    _emit_json(res.model_dump(mode="json"))


@verify_app.command("benchmark")
def verify_benchmark() -> None:
    """Run deterministic verifier on the frozen 60-case controlled synthetic benchmark."""
    _emit_json(evaluate_verifier_benchmark())


@integrity_app.command("audit")
def integrity_audit_cmd(
    affected_ref: str = typer.Option("study", "--ref"),
    overlap_count: int = typer.Option(0, "--overlap"),
    has_baseline: bool = typer.Option(True, "--baseline/--no-baseline"),
    n_seeds: int = typer.Option(3, "--seeds"),
    config_file: Path | None = typer.Option(None, "--config"),
) -> None:
    """Run rule-based scientific integrity audit and persist findings."""
    cfg = _load_runtime(config_file)
    findings = audit_scientific_integrity(
        affected_ref=affected_ref,
        overlap_count=overlap_count,
        has_baseline=has_baseline,
        n_seeds=n_seeds,
    )
    store = EvaluationStore(cfg.paths.database_path)
    try:
        store.initialize()
        for f in findings:
            store.save_integrity_finding(f)
    finally:
        store.close()
    _emit_json([f.model_dump(mode="json") for f in findings])


@integrity_app.command("findings")
def integrity_findings_cmd(config_file: Path | None = typer.Option(None, "--config")) -> None:
    """List persisted scientific integrity findings."""
    cfg = _load_runtime(config_file)
    store = EvaluationStore(cfg.paths.database_path)
    try:
        store.initialize()
        items = [f.model_dump(mode="json") for f in store.list_integrity_findings()]
    finally:
        store.close()
    _emit_json(items)


# --- Phase 8: Research Memory, Snapshot & Reproducibility CLI ---


@memory_app.command("benchmark")
def memory_benchmark_cmd() -> None:
    """Run controlled memory retrieval and cross-project isolation benchmark."""
    _emit_json(evaluate_memory_benchmark())


@memory_app.command("list")
def memory_list_cmd(
    project_id: str | None = typer.Option(None, "--project"),
    config_file: Path | None = typer.Option(None, "--config"),
) -> None:
    """List persisted research memory records."""
    cfg = _load_runtime(config_file)
    store = MemoryStore(cfg.paths.database_path)
    try:
        store.initialize()
        items = [r.model_dump(mode="json") for r in store.list_all(project_id=project_id)]
    finally:
        store.close()
    _emit_json(items)


@memory_app.command("search")
def memory_search_cmd(
    query_text: str = typer.Argument(...),
    project_id: str = typer.Option("default", "--project"),
    include_synthetic: bool = typer.Option(False, "--include-synthetic"),
    limit: int = typer.Option(10, "--limit"),
    config_file: Path | None = typer.Option(None, "--config"),
) -> None:
    """Search research memory with project isolation and transparent ranking."""
    cfg = _load_runtime(config_file)
    store = MemoryStore(cfg.paths.database_path)
    try:
        store.initialize()
        hits, trace = retrieve_memories(
            store.list_all(),
            MemoryQuery(
                query_text=query_text,
                project_id=project_id,
                include_synthetic=include_synthetic,
                limit=limit,
            ),
        )
        store.save_trace(trace)
    finally:
        store.close()
    _emit_json(
        {
            "trace": trace.model_dump(mode="json"),
            "results": [h.model_dump(mode="json") for h in hits],
        }
    )


@snapshot_app.command("create")
def snapshot_create_cmd(
    project_id: str = typer.Option("researchforge-mvp", "--project"),
    config_file: Path | None = typer.Option(None, "--config"),
) -> None:
    """Create an immutable project snapshot manifest referencing memories."""
    cfg = _load_runtime(config_file)
    store = MemoryStore(cfg.paths.database_path)
    try:
        store.initialize()
        snap = create_project_snapshot(project_id, store.list_all(project_id=project_id))
        store.save_snapshot(snap)
    finally:
        store.close()
    _emit_json(snap.model_dump(mode="json"))


@snapshot_app.command("list")
def snapshot_list_cmd(config_file: Path | None = typer.Option(None, "--config")) -> None:
    """List persisted project snapshot manifests."""
    cfg = _load_runtime(config_file)
    store = MemoryStore(cfg.paths.database_path)
    try:
        store.initialize()
        items = [s.model_dump(mode="json") for s in store.list_snapshots()]
    finally:
        store.close()
    _emit_json(items)


@reproduce_app.command("list")
def reproduce_list_cmd(config_file: Path | None = typer.Option(None, "--config")) -> None:
    """List persisted reproducibility manifests."""
    cfg = _load_runtime(config_file)
    store = MemoryStore(cfg.paths.database_path)
    try:
        store.initialize()
        items = [m.model_dump(mode="json") for m in store.list_repro_manifests()]
    finally:
        store.close()
    _emit_json(items)


# --- Phase 9: Training Data Infrastructure & Annotation CLI ---


@training_data_app.command("sources")
def td_sources_cmd() -> None:
    """List evaluated public dataset candidates and license metadata."""
    _emit_json([s.model_dump(mode="json") for s in PUBLIC_DATASET_CATALOG])


@training_data_app.command("benchmark")
def td_benchmark_cmd() -> None:
    """Run controlled training-data validation, quarantine, dedup & split benchmark."""
    _emit_json(evaluate_training_data_benchmark())


@training_data_app.command("inventory")
def td_inventory_cmd(
    component: str | None = typer.Option(None, "--component"),
    config_file: Path | None = typer.Option(None, "--config"),
) -> None:
    """List persisted training records in SQLite v9.0.0."""
    cfg = _load_runtime(config_file)
    store = TrainingDataStore(cfg.paths.database_path)
    try:
        store.initialize()
        items = [r.model_dump(mode="json") for r in store.list_records(component=component)]
    finally:
        store.close()
    _emit_json(items)


@training_data_app.command("readiness")
def td_readiness_cmd(config_file: Path | None = typer.Option(None, "--config")) -> None:
    """Assess per-component training readiness across all six intelligence models."""
    cfg = _load_runtime(config_file)
    store = TrainingDataStore(cfg.paths.database_path)
    try:
        store.initialize()
        records = store.list_records()
    finally:
        store.close()
    reports = [
        assess_component_readiness(comp, records).model_dump(mode="json")
        for comp in IntelligenceComponent
    ]
    _emit_json(reports)


@annotation_app.command("record")
def annotation_record_cmd(
    record_id: str = typer.Argument(...),
    status: str = typer.Option("APPROVED", "--status"),
    reviewer: str = typer.Option(..., "--reviewer"),
    rationale: str = typer.Option("", "--rationale"),
    config_file: Path | None = typer.Option(None, "--config"),
) -> None:
    """Persist an explicit human annotation review decision."""
    cfg = _load_runtime(config_file)
    rev = AnnotationReview(
        record_id=record_id,
        reviewer=reviewer,
        status=AnnotationStatus(status.upper()),
        rationale=rationale,
    )
    store = TrainingDataStore(cfg.paths.database_path)
    try:
        store.initialize()
        store.save_review(rev)
    finally:
        store.close()
    _emit_json(rev.model_dump(mode="json"))
