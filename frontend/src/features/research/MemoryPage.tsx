import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "../../services/api";
import { StatusBadge } from "../../components/ui/StatusBadge";
import { ErrorState, LoadingState } from "../../components/ui/States";

export function MemoryPage() {
  const [search, setSearch] = useState("");
  const { data, isLoading, error } = useQuery({
    queryKey: ["memory", search],
    queryFn: () => api.memory(search),
  });

  if (isLoading) return <LoadingState label="Loading research memory…" />;
  if (error || !data) return <ErrorState message={(error as Error)?.message ?? "Unavailable"} />;

  return (
    <div className="mx-auto max-w-6xl space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-2">
        <div>
          <h1 className="text-xl font-bold tracking-tight">Research Memory</h1>
          <p className="text-xs text-muted">{data.total} persistent SQLite memory records</p>
        </div>
        <input
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Search memory, dataset, algorithm…"
          className="rounded-md border border-line bg-surface px-2.5 py-1.5 text-xs text-fg outline-none focus:border-accent"
        />
      </div>

      <div className="overflow-x-auto rounded-xl border border-line bg-surface">
        <table className="w-full text-xs">
          <thead className="bg-surface-2 text-left text-[11px] uppercase tracking-wider text-muted">
            <tr>
              <th className="px-3 py-2.5 font-medium">Type</th>
              <th className="px-3 py-2.5 font-medium">Summary</th>
              <th className="px-3 py-2.5 font-medium">Dataset</th>
              <th className="px-3 py-2.5 font-medium">Algorithm</th>
              <th className="px-3 py-2.5 font-medium">Status</th>
            </tr>
          </thead>
          <tbody>
            {data.items.map((m) => (
              <tr key={m.memory_id} className="border-t border-line hover:bg-surface-2">
                <td className="px-3 py-2">
                  <StatusBadge>{m.memory_type}</StatusBadge>
                </td>
                <td className="px-3 py-2">{m.title}</td>
                <td className="px-3 py-2 font-mono text-muted">{m.dataset_id ?? "—"}</td>
                <td className="px-3 py-2 font-mono text-muted">{m.model_id ?? "—"}</td>
                <td className="px-3 py-2">
                  <StatusBadge tone="ok">{m.status}</StatusBadge>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
