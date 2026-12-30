import { useQuery } from "@tanstack/react-query";
import { ShieldAlert } from "lucide-react";
import { api } from "../../services/api";
import { StatusBadge } from "../../components/ui/StatusBadge";
import { ErrorState, LoadingState } from "../../components/ui/States";

export function ModelsPage() {
  const { data, isLoading, error } = useQuery({ queryKey: ["models"], queryFn: api.models });

  if (isLoading) return <LoadingState label="Loading model registry…" />;
  if (error || !data) return <ErrorState message={(error as Error)?.message ?? "Unavailable"} />;

  return (
    <div className="mx-auto max-w-6xl space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-2">
        <div>
          <h1 className="text-xl font-bold tracking-tight">Model Registry</h1>
          <p className="text-xs text-muted">
            {data.total} registered artifacts · {data.promoted} promoted
          </p>
        </div>
        <StatusBadge tone="warn">Active fallback: deterministic_fallback</StatusBadge>
      </div>

      <div className="grid gap-4 md:grid-cols-2">
        {data.items.map((m) => (
          <div key={m.model_id} className="rounded-xl border border-line bg-surface p-5">
            <div className="flex items-start justify-between gap-2">
              <div>
                <h2 className="font-mono text-sm font-semibold">{m.model_id}</h2>
                <p className="mt-0.5 text-xs text-muted">
                  {m.component} · {m.model_family} · v{m.version} · schema v{m.feature_schema_version}
                </p>
              </div>
              <StatusBadge tone={m.status === "REJECTED" ? "err" : "accent"}>
                {m.status}
              </StatusBadge>
            </div>

            <div className="mt-3 rounded-lg bg-surface-2 px-2.5 py-1.5 font-mono text-[10.5px] text-muted break-all">
              sha256: {m.artifact_sha256}
            </div>

            <div className="mt-3 flex flex-wrap gap-1.5">
              {Object.entries(m.metrics).map(([k, v]) => (
                <span
                  key={k}
                  className="rounded-md border border-line bg-surface-2 px-2 py-0.5 font-mono text-[11px]"
                >
                  {k}: {typeof v === "number" ? v.toFixed(4) : v}
                </span>
              ))}
            </div>

            {m.status === "REJECTED" && (
              <div className="mt-3 flex items-start gap-2 rounded-lg bg-[var(--err-soft)] p-2.5 text-xs text-[var(--err)]">
                <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0" />
                <span>
                  Blocked from promotion: empty-evidence shortcut confirmed (303/303
                  INSUFFICIENT_EVIDENCE rows had 0-char evidence).
                </span>
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
