"""Phase 8 persistent research memory, knowledge graph, snapshots & reproducibility."""

from researchforge.memory.benchmark import evaluate_memory_benchmark
from researchforge.memory.contracts import (
    MemoryConflict,
    MemoryEpistemicLevel,
    MemoryFeedback,
    MemoryProvenance,
    MemoryQuery,
    MemoryRecord,
    MemoryRetrievalItem,
    MemoryRetrievalTrace,
    MemoryScope,
    MemoryStatus,
    MemoryType,
    ProjectSnapshot,
    ReproducibilityManifest,
)
from researchforge.memory.graph import ResearchMemoryGraph
from researchforge.memory.lifecycle import (
    ALLOWED_MEMORY_TRANSITIONS,
    build_admitted_memory_record,
    check_memory_access,
    compute_memory_content_hash,
    validate_memory_transition,
)
from researchforge.memory.retrieval import (
    build_bounded_context,
    create_project_snapshot,
    retrieve_memories,
)
from researchforge.memory.storage import MEMORY_SCHEMA_VERSION, MemoryStore

__all__ = [
    "ALLOWED_MEMORY_TRANSITIONS",
    "MEMORY_SCHEMA_VERSION",
    "MemoryConflict",
    "MemoryEpistemicLevel",
    "MemoryFeedback",
    "MemoryProvenance",
    "MemoryQuery",
    "MemoryRecord",
    "MemoryRetrievalItem",
    "MemoryRetrievalTrace",
    "MemoryScope",
    "MemoryStatus",
    "MemoryStore",
    "MemoryType",
    "ProjectSnapshot",
    "ReproducibilityManifest",
    "ResearchMemoryGraph",
    "build_admitted_memory_record",
    "build_bounded_context",
    "check_memory_access",
    "compute_memory_content_hash",
    "create_project_snapshot",
    "evaluate_memory_benchmark",
    "retrieve_memories",
    "validate_memory_transition",
]
