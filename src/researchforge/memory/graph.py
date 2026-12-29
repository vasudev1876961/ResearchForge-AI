"""Project-scoped NetworkX research lineage & memory graph (WP8.46-WP8.50)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import networkx as nx  # type: ignore[import-untyped]

from researchforge.memory.contracts import MemoryRecord


class ResearchMemoryGraph:
    """Bounded directed graph linking projects, memories, datasets, models & failures."""

    def __init__(self) -> None:
        self._g: nx.DiGraph[str] = nx.DiGraph()

    def add_memory(self, rec: MemoryRecord) -> None:
        mid = f"memory:{rec.memory_id}"
        self._g.add_node(
            mid,
            kind="memory",
            memory_type=str(rec.memory_type),
            project_id=rec.project_id,
            title=rec.title,
        )
        proj = f"project:{rec.project_id}"
        self._g.add_node(proj, kind="project", project_id=rec.project_id)
        self._g.add_edge(proj, mid, relation="CONTAINS", provenance=rec.provenance.source_id)
        if rec.dataset_id:
            ds = f"dataset:{rec.dataset_id}"
            self._g.add_node(ds, kind="dataset")
            self._g.add_edge(mid, ds, relation="USES_DATASET", provenance=rec.provenance.source_id)
        if rec.model_id:
            mod = f"model:{rec.model_id}"
            self._g.add_node(mod, kind="model")
            self._g.add_edge(mid, mod, relation="USES_MODEL", provenance=rec.provenance.source_id)
        if rec.supersedes_id:
            prev = f"memory:{rec.supersedes_id}"
            self._g.add_edge(mid, prev, relation="SUPERSEDES", provenance=rec.provenance.source_id)

    def stats(self) -> dict[str, int]:
        return {"nodes": self._g.number_of_nodes(), "edges": self._g.number_of_edges()}

    def check_integrity(self) -> list[str]:
        issues: list[str] = []
        for u, v, data in self._g.edges(data=True):
            if not data.get("provenance"):
                issues.append(f"Edge {u}->{v} missing provenance.")
        return issues

    def to_dict(self) -> dict[str, Any]:
        return {
            "stats": self.stats(),
            "nodes": [{"id": n, **d} for n, d in self._g.nodes(data=True)],
            "edges": [{"source": u, "target": v, **d} for u, v, d in self._g.edges(data=True)],
        }

    def export_graphml(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        nx.write_graphml(self._g, path)
