import { useQuery } from "@tanstack/react-query";
import { api } from "../../services/api";
import { StatusBadge } from "../../components/ui/StatusBadge";
import { ErrorState, LoadingState } from "../../components/ui/States";

export function DatasetsPage() {
  const { data, isLoading, error } = useQuery({ queryKey: ["datasets"], queryFn: api.datasets });

  if (isLoading) return <LoadingState label="Loading datasets…" />;
  if (error || !data) return <ErrorState message={(error as Error)?.message ?? "Unavailable"} />;

  return (
    <div className="mx-auto max-w-6xl space-y-4">
      <div>
        <h1 className="text-xl font-bold tracking-tight">Datasets</h1>
        <p className="text-xs text-muted">
          Provenance-separated datasets and SQLite v9 training pools ({data.total} entries)
        </p>
      </div>

      <div className="overflow-x-auto rounded-xl border border-line bg-surface">
        <table className="w-full text-xs">
          <thead className="bg-surface-2 text-left text-[11px] uppercase tracking-wider text-muted">
            <tr>
              <th className="px-3 py-2.5 font-medium">Dataset</th>
              <th className="px-3 py-2.5 font-medium">Version</th>
              <th className="px-3 py-2.5 font-medium">License</th>
              <th className="px-3 py-2.5 font-medium">Total</th>
              <th className="px-3 py-2.5 font-medium">Gold / Elig.</th>
              <th className="px-3 py-2.5 font-medium">Weak / Other</th>
              <th className="px-3 py-2.5 font-medium">Readiness</th>
            </tr>
          </thead>
          <tbody>
            {data.items.map((d) => (
              <tr key={`${d.name}-${d.version}`} className="border-t border-line hover:bg-surface-2">
                <td className="px-3 py-2.5 font-medium">{d.name}</td>
                <td className="px-3 py-2.5 font-mono text-muted">{d.version}</td>
                <td className="px-3 py-2.5">{d.license}</td>
                <td className="px-3 py-2.5 font-mono">{d.total_records}</td>
                <td className="px-3 py-2.5 font-mono">{d.gold_records}</td>
                <td className="px-3 py-2.5 font-mono">{d.weak_records}</td>
                <td className="px-3 py-2.5">
                  <StatusBadge tone="accent">{d.readiness}</StatusBadge>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
