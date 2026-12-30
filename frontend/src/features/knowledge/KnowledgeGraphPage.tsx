import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  Background,
  Controls,
  type Edge,
  MiniMap,
  type Node,
  ReactFlow,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { api } from "../../services/api";
import { StatusBadge } from "../../components/ui/StatusBadge";
import { ErrorState, LoadingState } from "../../components/ui/States";

const KIND_COLOR: Record<string, string> = {
  model: "#8b7cff",
  dataset: "#2dd4bf",
  claim: "#fbbf24",
  memory: "#38bdf8",
  algorithm: "#f472b6",
};

export function KnowledgeGraphPage() {
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [filterKind, setFilterKind] = useState<string>("all");
  const { data, isLoading, error } = useQuery({
    queryKey: ["knowledge-graph"],
    queryFn: api.knowledgeGraph,
  });

  const { nodes, edges, neighborMap } = useMemo(() => {
    const rawNodes = (data?.nodes ?? []).filter(
      (n) => filterKind === "all" || n.kind === filterKind
    );
    const keepIds = new Set(rawNodes.map((n) => n.id));
    const rawEdges = (data?.edges ?? []).filter(
      (e) => keepIds.has(e.source) && keepIds.has(e.target)
    );

    // Build degree & neighbor map
    const nMap: Record<string, Set<string>> = {};
    for (const n of rawNodes) nMap[n.id] = new Set();
    for (const e of rawEdges) {
      nMap[e.source]?.add(e.target);
      nMap[e.target]?.add(e.source);
    }

    // Relationship-aware clustered layout (hubs centered, memories orbit their dataset/center)
    const groups: Record<string, typeof rawNodes> = {
      dataset: [],
      algorithm: [],
      model: [],
      claim: [],
      memory: [],
    };
    for (const n of rawNodes) (groups[n.kind] ??= []).push(n);

    const pos: Record<string, { x: number; y: number }> = {};
    // Inner ring: datasets & algorithms
    const hubs = [...groups.dataset, ...groups.algorithm];
    hubs.forEach((n, i) => {
      const a = (2 * Math.PI * i) / Math.max(hubs.length, 1);
      pos[n.id] = { x: 520 + Math.cos(a) * 185, y: 340 + Math.sin(a) * 155 };
    });
    // Left arc: models
    groups.model.forEach((n, i) => {
      pos[n.id] = { x: 80, y: 120 + i * 90 };
    });
    // Right arc: claims
    groups.claim.forEach((n, i) => {
      pos[n.id] = { x: 960, y: 100 + i * 85 };
    });
    // Outer orbit: memory nodes placed near their first connected hub
    groups.memory.forEach((n, i) => {
      const nbrs = [...(nMap[n.id] ?? [])].filter((id) => pos[id]);
      const anchor = nbrs.length ? pos[nbrs[0]] : { x: 520, y: 340 };
      const angle = (2 * Math.PI * i) / Math.max(groups.memory.length, 1);
      pos[n.id] = {
        x: Math.round(anchor.x + Math.cos(angle) * (155 + (i % 3) * 42)),
        y: Math.round(anchor.y + Math.sin(angle) * (115 + (i % 3) * 32)),
      };
    });

    const activeSet = selectedId
      ? new Set([selectedId, ...(nMap[selectedId] ?? [])])
      : null;

    const rfNodes: Node[] = rawNodes.map((n) => {
      const deg = nMap[n.id]?.size ?? 0;
      const isActive = !activeSet || activeSet.has(n.id);
      const isSelected = n.id === selectedId;
      return {
        id: n.id,
        data: { label: n.label, kind: n.kind, degree: deg },
        position: pos[n.id] ?? { x: 500, y: 300 },
        style: {
          background: isSelected ? "var(--accent-soft)" : "var(--surface)",
          color: "var(--text)",
          border: `${isSelected ? 2 : 1.5}px solid ${KIND_COLOR[n.kind] ?? "#94a3b8"}`,
          borderRadius: n.kind === "dataset" || n.kind === "algorithm" ? 999 : 8,
          fontSize: deg > 3 ? 12 : 10.5,
          fontWeight: deg > 3 ? 600 : 500,
          padding: deg > 3 ? "7px 13px" : "4px 9px",
          opacity: isActive ? 1 : 0.22,
          transition: "opacity 160ms ease",
        },
      };
    });

    const rfEdges: Edge[] = rawEdges.map((e, i) => {
      const isHot = selectedId && (e.source === selectedId || e.target === selectedId);
      return {
        id: `e-${i}`,
        source: e.source,
        target: e.target,
        animated: Boolean(isHot),
        style: {
          stroke: isHot ? "var(--accent)" : "var(--muted)",
          strokeWidth: isHot ? 2 : 1,
          opacity: selectedId ? (isHot ? 0.95 : 0.08) : 0.35,
        },
      };
    });

    return { nodes: rfNodes, edges: rfEdges, neighborMap: nMap };
  }, [data, selectedId, filterKind]);

  if (isLoading) return <LoadingState label="Building relationship graph…" />;
  if (error || !data) return <ErrorState message={(error as Error)?.message ?? "Unavailable"} />;

  const selectedNode = data.nodes.find((n) => n.id === selectedId) ?? null;

  return (
    <div className="flex h-[calc(100vh-100px)] w-full flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-[26px] font-bold tracking-tight">Knowledge Graph</h1>
          <p className="text-xs text-muted">
            {data.total_nodes} real entities · {data.total_edges} relationships · click a node to
            highlight neighbors
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          <button
            onClick={() => setFilterKind("all")}
            className={`rounded-md border px-2.5 py-1 text-[11px] font-medium ${
              filterKind === "all"
                ? "border-accent bg-[var(--accent-soft)] text-accent"
                : "border-line bg-surface text-muted"
            }`}
          >
            All
          </button>
          {Object.entries(KIND_COLOR).map(([k, color]) => (
            <button
              key={k}
              onClick={() => setFilterKind(filterKind === k ? "all" : k)}
              className={`inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1 text-[11px] font-medium ${
                filterKind === k
                  ? "border-accent bg-[var(--accent-soft)] text-accent"
                  : "border-line bg-surface text-muted"
              }`}
            >
              <span className="h-2 w-2 rounded-full" style={{ background: color }} />
              {k}
            </button>
          ))}
        </div>
      </div>

      <div className="grid min-h-0 flex-1 gap-3 lg:grid-cols-[minmax(0,1fr)_280px]">
        <div className="overflow-hidden rounded-xl border border-line bg-[var(--bg)]">
          <ReactFlow
            nodes={nodes}
            edges={edges}
            fitView
            onPaneClick={() => setSelectedId(null)}
            onNodeClick={(_, node) => setSelectedId(node.id)}
          >
            <Background color="var(--border)" gap={24} />
            <Controls className="!border-line !bg-surface !text-fg" />
            <MiniMap
              nodeStrokeWidth={2}
              style={{ background: "var(--surface)", border: "1px solid var(--border)" }}
              maskColor="rgba(0,0,0,0.4)"
            />
          </ReactFlow>
        </div>

        <aside className="rounded-xl border border-line bg-surface p-4">
          <h2 className="text-sm font-semibold">Entity Inspector</h2>
          {selectedNode ? (
            <div className="mt-3 space-y-2.5 text-xs">
              <div className="text-[15px] font-semibold text-fg">{selectedNode.label}</div>
              <StatusBadge tone="accent">{selectedNode.kind}</StatusBadge>
              <div className="break-all font-mono text-[11px] text-muted">{selectedNode.id}</div>
              <div className="border-t border-line pt-2 text-muted">
                Connected neighbors: <b className="text-fg">{neighborMap[selectedNode.id]?.size ?? 0}</b>
              </div>
              <button
                onClick={() => setSelectedId(null)}
                className="w-full rounded-lg border border-line bg-surface-2 px-2.5 py-1.5 text-xs text-fg hover:border-accent"
              >
                Reset selection
              </button>
            </div>
          ) : (
            <div className="mt-3 space-y-2 text-xs text-muted">
              <p>Select any node to focus its connected neighborhood and dim unrelated entities.</p>
              <div className="rounded-lg bg-surface-2 p-3">
                <div>Hubs (Datasets &amp; Algorithms) sit at the center.</div>
                <div className="mt-1">Linked research memories orbit their related hub.</div>
              </div>
            </div>
          )}
        </aside>
      </div>
    </div>
  );
}
