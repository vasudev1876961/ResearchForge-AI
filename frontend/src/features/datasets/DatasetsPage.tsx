import { useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { ArrowRight, CheckCircle2 } from "lucide-react";
import { api } from "../../services/api";
import { StatusBadge } from "../../components/ui/StatusBadge";
import { ErrorState, LoadingState } from "../../components/ui/States";

export function DatasetsPage() {
  const navigate = useNavigate();
  const { data, isLoading, error } = useQuery({ queryKey: ["datasets"], queryFn: api.datasets });

  if (isLoading) return <LoadingState label="Loading datasets…" />;
  if (error || !data) return <ErrorState message={(error as Error)?.message ?? "Unavailable"} />;

  const scifact = data.items.find((d) => d.version.includes("scifact"));
  const others = data.items.filter((d) => d !== scifact);

  return (
    <div className="w-full space-y-5">
      <div>
        <h1 className="text-[28px] font-bold tracking-tight">Datasets</h1>
        <p className="text-sm text-muted">
          Provenance-separated scientific datasets with explicit review eligibility.
        </p>
      </div>

      {scifact && (
        <div className="rounded-xl border border-line bg-surface p-6">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="text-lg font-semibold">{scifact.name}</h2>
                <StatusBadge tone="ok">Binary Task A Ready</StatusBadge>
                <StatusBadge tone="warn">3-Class Awaiting Review</StatusBadge>
              </div>
              <p className="mt-1 text-xs text-muted">
                License: {scifact.license} · Version:{" "}
                <span className="font-mono">{scifact.version}</span>
              </p>
            </div>
            <button
              onClick={() => navigate("/annotation")}
              className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-accent px-3.5 text-xs font-semibold text-white hover:bg-[var(--accent-strong)]"
            >
              <CheckCircle2 className="h-3.5 w-3.5" />
              Continue Annotation
              <ArrowRight className="h-3.5 w-3.5" />
            </button>
          </div>

          <div className="mt-5 grid grid-cols-2 gap-3 md:grid-cols-4">
            <div className="rounded-lg border border-line bg-surface-2 p-3.5">
              <div className="text-xs text-muted">Total Train Pairs</div>
              <div className="mt-1 font-mono text-2xl font-bold">{scifact.total_records}</div>
            </div>
            <div className="rounded-lg border border-line bg-surface-2 p-3.5">
              <div className="text-xs text-muted">Source-Annotated Gold</div>
              <div className="mt-1 font-mono text-2xl font-bold text-[var(--ok)]">
                {scifact.gold_records}
              </div>
            </div>
            <div className="rounded-lg border border-line bg-surface-2 p-3.5">
              <div className="text-xs text-muted">Weak Negatives (Unreviewed)</div>
              <div className="mt-1 font-mono text-2xl font-bold text-[var(--warn)]">
                {scifact.weak_records}
              </div>
            </div>
            <div className="rounded-lg border border-line bg-surface-2 p-3.5">
              <div className="text-xs text-muted">Empty Evidence</div>
              <div className="mt-1 font-mono text-2xl font-bold">{scifact.empty_evidence ?? 0}</div>
            </div>
          </div>
        </div>
      )}

      <div className="overflow-x-auto rounded-xl border border-line bg-surface">
        <table className="w-full text-[13px]">
          <thead className="bg-surface-2 text-left text-[11px] uppercase tracking-wider text-muted">
            <tr>
              <th className="px-4 py-3 font-medium">Training Pool</th>
              <th className="px-4 py-3 font-medium">License</th>
              <th className="px-4 py-3 font-medium">Total</th>
              <th className="px-4 py-3 font-medium">Eligible</th>
              <th className="px-4 py-3 font-medium">Other</th>
              <th className="px-4 py-3 font-medium">Status</th>
            </tr>
          </thead>
          <tbody>
            {others.map((d) => (
              <tr key={`${d.name}-${d.version}`} className="border-t border-line hover:bg-surface-2">
                <td className="px-4 py-3 font-medium">{d.name}</td>
                <td className="px-4 py-3 text-muted">{d.license}</td>
                <td className="px-4 py-3 font-mono">{d.total_records}</td>
                <td className="px-4 py-3 font-mono">{d.gold_records}</td>
                <td className="px-4 py-3 font-mono">{d.weak_records}</td>
                <td className="px-4 py-3">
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
