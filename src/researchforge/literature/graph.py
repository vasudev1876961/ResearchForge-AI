"""NetworkX scientific knowledge graph with edge provenance (WP2.21, WP2.22)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import networkx as nx  # type: ignore[import-untyped]

from researchforge.literature.contracts import (
    EdgeProvenanceKind,
    GraphEdgeType,
    GraphNodeType,
    IdentifierScheme,
    KnowledgeGraphEdge,
    KnowledgeGraphNode,
    ScientificPaper,
)


class ScientificKnowledgeGraph:
    """Directed provenance-backed graph linking papers, authors, venues, topics, and refs."""

    def __init__(self) -> None:
        self._graph: Any = nx.MultiDiGraph()

    def add_node(self, node: KnowledgeGraphNode) -> None:
        self._graph.add_node(
            node.node_id,
            node_type=str(node.node_type),
            label=node.label,
            properties=dict(node.properties),
        )

    def add_edge(self, edge: KnowledgeGraphEdge) -> None:
        key = f"{edge.edge_type}:{edge.source_provider}"
        self._graph.add_edge(
            edge.source_id,
            edge.target_id,
            key=key,
            edge_type=str(edge.edge_type),
            provenance_kind=str(edge.provenance_kind),
            source_provider=edge.source_provider,
            properties=dict(edge.properties),
        )

    def ingest_papers(self, papers: list[ScientificPaper]) -> None:
        """Build nodes and authoritative metadata edges without fabricating links."""
        known_ids: dict[str, str] = {}
        for p in papers:
            pid = f"paper:{p.paper_id}"
            known_ids[p.paper_id] = pid
            for ident in p.identifiers:
                known_ids[ident.value] = pid
            provider = p.provenance[0].provider if p.provenance else "internal"
            self.add_node(
                KnowledgeGraphNode(
                    node_id=pid,
                    node_type=GraphNodeType.PAPER,
                    label=p.title,
                    properties={
                        "year": p.publication_date.year if p.publication_date else None,
                        "publication_type": str(p.publication_type),
                        "doi": p.get_identifier(IdentifierScheme.DOI),
                        "arxiv": p.get_identifier(IdentifierScheme.ARXIV),
                    },
                )
            )
            for auth in p.authors:
                norm = (auth.normalized_name or auth.name).strip().lower()
                aid = f"author:{norm}"
                self.add_node(
                    KnowledgeGraphNode(
                        node_id=aid,
                        node_type=GraphNodeType.AUTHOR,
                        label=auth.name,
                        properties={"orcid": auth.orcid} if auth.orcid else {},
                    )
                )
                self.add_edge(
                    KnowledgeGraphEdge(
                        source_id=pid,
                        target_id=aid,
                        edge_type=GraphEdgeType.AUTHORED_BY,
                        provenance_kind=EdgeProvenanceKind.AUTHORITATIVE_METADATA,
                        source_provider=provider,
                    )
                )
            if p.venue:
                vnorm = (p.venue.normalized_name or p.venue.name).strip().lower()
                vid = f"venue:{vnorm}"
                self.add_node(
                    KnowledgeGraphNode(
                        node_id=vid,
                        node_type=GraphNodeType.VENUE,
                        label=p.venue.name,
                    )
                )
                self.add_edge(
                    KnowledgeGraphEdge(
                        source_id=pid,
                        target_id=vid,
                        edge_type=GraphEdgeType.PUBLISHED_IN,
                        provenance_kind=EdgeProvenanceKind.AUTHORITATIVE_METADATA,
                        source_provider=provider,
                    )
                )
            for topic in p.topics:
                tnorm = topic.strip().lower()
                if not tnorm:
                    continue
                tid = f"topic:{tnorm}"
                self.add_node(
                    KnowledgeGraphNode(
                        node_id=tid,
                        node_type=GraphNodeType.TOPIC,
                        label=topic,
                    )
                )
                self.add_edge(
                    KnowledgeGraphEdge(
                        source_id=pid,
                        target_id=tid,
                        edge_type=GraphEdgeType.ASSOCIATED_WITH_TOPIC,
                        provenance_kind=EdgeProvenanceKind.AUTHORITATIVE_METADATA,
                        source_provider=provider,
                    )
                )

        # Add citation/reference edges ONLY when target exists in metadata.
        for p in papers:
            pid = f"paper:{p.paper_id}"
            provider = p.provenance[0].provider if p.provenance else "internal"
            for ref in p.referenced_ids:
                target_pid = known_ids.get(ref)
                if target_pid and target_pid != pid:
                    self.add_edge(
                        KnowledgeGraphEdge(
                            source_id=pid,
                            target_id=target_pid,
                            edge_type=GraphEdgeType.REFERENCES,
                            provenance_kind=EdgeProvenanceKind.AUTHORITATIVE_METADATA,
                            source_provider=provider,
                        )
                    )

    def to_records(self) -> tuple[list[KnowledgeGraphNode], list[KnowledgeGraphEdge]]:
        nodes = [
            KnowledgeGraphNode(
                node_id=nid,
                node_type=GraphNodeType(data["node_type"]),
                label=data["label"],
                properties=data.get("properties", {}),
            )
            for nid, data in self._graph.nodes(data=True)
        ]
        edges = [
            KnowledgeGraphEdge(
                source_id=src,
                target_id=dst,
                edge_type=GraphEdgeType(data["edge_type"]),
                provenance_kind=EdgeProvenanceKind(data["provenance_kind"]),
                source_provider=data.get("source_provider", "internal"),
                properties=data.get("properties", {}),
            )
            for src, dst, data in self._graph.edges(data=True)
        ]
        return nodes, edges

    @classmethod
    def from_records(
        cls, nodes: list[KnowledgeGraphNode], edges: list[KnowledgeGraphEdge]
    ) -> ScientificKnowledgeGraph:
        kg = cls()
        for n in nodes:
            kg.add_node(n)
        for e in edges:
            kg.add_edge(e)
        return kg

    def paper_neighbors(self, paper_id: str) -> list[str]:
        nid = paper_id if paper_id.startswith("paper:") else f"paper:{paper_id}"
        if nid not in self._graph:
            return []
        return sorted(set(self._graph.successors(nid)) | set(self._graph.predecessors(nid)))

    def stats(self) -> dict[str, Any]:
        type_counts: dict[str, int] = {}
        for _, data in self._graph.nodes(data=True):
            t = str(data.get("node_type", "unknown"))
            type_counts[t] = type_counts.get(t, 0) + 1
        edge_counts: dict[str, int] = {}
        for _, _, data in self._graph.edges(data=True):
            t = str(data.get("edge_type", "unknown"))
            edge_counts[t] = edge_counts.get(t, 0) + 1
        components = (
            nx.number_weakly_connected_components(self._graph)
            if self._graph.number_of_nodes() > 0
            else 0
        )
        return {
            "node_count": self._graph.number_of_nodes(),
            "edge_count": self._graph.number_of_edges(),
            "connected_components": components,
            "nodes_by_type": type_counts,
            "edges_by_type": edge_counts,
        }

    def export_json(self, output_path: Path) -> None:
        nodes, edges = self.to_records()
        payload = {
            "stats": self.stats(),
            "nodes": [n.model_dump(mode="json") for n in nodes],
            "edges": [e.model_dump(mode="json") for e in edges],
        }
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")

    def export_graphml(self, output_path: Path) -> None:
        """Export simplified string-attributed GraphML suitable for Gephi/Cytoscape."""
        simple: Any = nx.DiGraph()
        for nid, data in self._graph.nodes(data=True):
            simple.add_node(nid, node_type=str(data["node_type"]), label=str(data["label"]))
        for src, dst, data in self._graph.edges(data=True):
            simple.add_edge(
                src,
                dst,
                edge_type=str(data["edge_type"]),
                provenance_kind=str(data["provenance_kind"]),
                source_provider=str(data["source_provider"]),
            )
        output_path.parent.mkdir(parents=True, exist_ok=True)
        nx.write_graphml(simple, str(output_path))
