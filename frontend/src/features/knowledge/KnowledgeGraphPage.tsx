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
  model: "#818cf8",
  claim: "#f59e0b",
  memory: "#38bdf8",
  dataset: "#4ade80",
  algorithm: "#f472b6",
};

export function KnowledgeGraphPage() {
  const [selected, setSelected] = useState<{ id: string; label: string; kind: string } | null>(null);
  const { data, isLoading, error } = useQuery({
    queryKey: ["knowledge-graph"],
    queryFn: api.knowledgeGraph,
  });

  const { nodes, edges } = useMemo(() => {
    const rawNodes = data?.nodes ?? [];
    const cols = 6;
    const rfNodes: Node[] = rawNodes.map((n, i) => ({
      id: n.id,
      data: { label: n.label, kind: n.kind },
      position: {
        x: (i % cols) * 185,
        y: Math.floor(i / cols) * 78,
      },
      style: {
        background: "var(--surface-2)",
        color: "var(--text)",
        border: `1.5px solid ${KIND_COLOR[n.kind] ?? "#94a3b8"}`,
        borderRadius: 8,
        fontSize: 11,
        padding: "5px 10px",
        width: 155,
        textAlign: "center",
      },
    }));
    const rfEdges: Edge[] = (data?.edges ?? []).map((e, i) => ({
      id: `e-${i}`,
      source: e.source,
      target: e.target,
      style: { stroke: "var(--border)", opacity: 0.75 },
    }));
    return { nodes: rfNodes, edges: rfEdges };
  }, [data]);

  if (isLoading) return <LoadingState label="Loading knowledge graph…" />;
  if (error || !data) return <ErrorState message={(error as Error)?.message ?? "Unavailable"} />;

  return (
    <div className="mx-auto flex h-[calc(100vh-110px)] max-w-7xl flex-col gap-3">
      <div className="flex flex-wrap items-end justify-between gap-2">
        <div>
          <h1 className="text-xl font-bold tracking-tight">Knowledge Graph</h1>
          <p className="text-xs text-muted">
            {data.total_nodes} real entities · {data.total_edges} relationships from SQLite
          </p>
        </div>
        <div className="flex flex-wrap gap-1.5">
          {Object.entries(KIND_COLOR).map(([k, color]) => (
            <span
              key={k}
              className="inline-flex items-center gap-1.5 rounded-md border border-line bg-surface px-2 py-0.5 text-[11px]"
            >
              <span className="h-2 w-2 rounded-full" style={{ background: color }} />
              {k}
            </span>
          ))}
        </div>
      </div>

      <div className="grid min-h-0 flex-1 gap-3 lg:grid-cols-[minmax(0,1fr)_260px]">
        <div className="overflow-hidden rounded-xl border border-line bg-surface">
          <ReactFlow
            nodes={nodes}
            edges={edges}
            fitView
            onNodeClick={(_, node) =>
              setSelected({
                id: node.id,
                label: String(node.data.label ?? ""),
                kind: String(node.data.kind ?? "node"),
              })
            }
          >
            <Background color="var(--border)" gap={20} />
            <Controls
              style={{
                background: "var(--surface)",
                border: "1px solid var(--border)",
                borderRadius: 8,
              }}
            />
            <MiniMap
              nodeStrokeWidth={2}
              style={{ background: "var(--surface-2)", border: "1px solid var(--border)" }}
              maskColor="rgba(0,0,0,0.35)"
            />
          </ReactFlow>
        </div>
        <div className="rounded-xl border border-line bg-surface p-4">
          <h2 className="text-sm font-semibold">Node Inspector</h2>
          {selected ? (
            <div className="mt-3 space-y-2 text-xs">
              <div className="font-semibold text-fg">{selected.label}</div>
              <div className="break-all font-mono text-[11px] text-muted">{selected.id}</div>
              <StatusBadge tone="accent">{selected.kind}</StatusBadge>
            </div>
          ) : (
            <p className="mt-2 text-xs text-muted">
              Click any node to inspect real entity metadata. Zoom and pan with mouse or controls.
            </p>
          )}
        </div>
      </div>
    </div>
  );
}
