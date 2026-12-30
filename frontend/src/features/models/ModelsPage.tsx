import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ChevronDown, ChevronUp, Copy, ShieldAlert } from "lucide-react";
import { api } from "../../services/api";
import { StatusBadge } from "../../components/ui/StatusBadge";
import { ErrorState, LoadingState } from "../../components/ui/States";

const FRIENDLY_NAMES: Record<string, { title: string; task: string; protocol: string }> = {
  "p1024-predictor-train-seconds-rf-100": {
    title: "Training Duration Predictor",
    task: "CPU Runtime Regression (seconds)",
    protocol: "Unseen Dataset LODO CV · Schema v2.1.0",
  },
  "p1022-predictor-macro-f1-et-100": {
    title: "Experiment Performance Predictor",
    task: "Macro F1 Regression",
    protocol: "Known Dataset Grouped CV · Schema v2.0.0",
  },
  "p1022-predictor-train-seconds-gb-100": {
    title: "Legacy Training Duration Predictor",
    task: "CPU Runtime Regression (Superseded by RF)",
    protocol: "Unseen Dataset LODO CV · Schema v2.0.0",
  },
  "p1022-verifier-tfidf-logreg-c1": {
    title: "Scientific Evidence Classifier",
    task: "3-Class Claim Verification (Blocked)",
    protocol: "SciFact Claim-Doc Grouped CV",
  },
};

export function ModelsPage() {
  const [expanded, setExpanded] = useState<string | null>(null);
  const { data, isLoading, error } = useQuery({ queryKey: ["models"], queryFn: api.models });

  if (isLoading) return <LoadingState label="Loading model registry…" />;
  if (error || !data) return <ErrorState message={(error as Error)?.message ?? "Unavailable"} />;

  return (
    <div className="w-full space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-2">
        <div>
          <h1 className="text-[28px] font-bold tracking-tight">Model Registry</h1>
          <p className="text-sm text-muted">
            {data.total} verified experimental artifacts · {data.promoted} promoted to production.
          </p>
        </div>
        <StatusBadge tone="warn">Active path: deterministic_fallback</StatusBadge>
      </div>

      <div className="grid gap-4 xl:grid-cols-2">
        {data.items.map((m) => {
          const meta = FRIENDLY_NAMES[m.model_id] ?? {
            title: m.model_family,
            task: m.component,
            protocol: `Schema v${m.feature_schema_version}`,
          };
          const isOpen = expanded === m.model_id;
          return (
            <div
              key={m.model_id}
              className="flex flex-col rounded-xl border border-line bg-surface p-5"
            >
              <div className="flex items-start justify-between gap-3">
                <div>
                  <h2 className="text-[17px] font-semibold tracking-tight">{meta.title}</h2>
                  <p className="mt-0.5 text-xs text-muted">
                    {m.model_family} · {meta.task}
                  </p>
                </div>
                <StatusBadge tone={m.status === "REJECTED" ? "err" : "accent"}>
                  {m.status}
                </StatusBadge>
              </div>

              <div className="mt-3 text-xs text-muted">
                Protocol: <span className="font-medium text-fg">{meta.protocol}</span>
              </div>

              <div className="mt-3 flex flex-wrap gap-2">
                {Object.entries(m.metrics).map(([k, v]) => (
                  <div
                    key={k}
                    className="rounded-lg border border-line bg-surface-2 px-2.5 py-1.5"
                  >
                    <div className="text-[10px] uppercase tracking-wider text-muted">
                      {k.replace(/_/g, " ")}
                    </div>
                    <div className="font-mono text-sm font-semibold">
                      {typeof v === "number" ? v.toFixed(4) : v}
                    </div>
                  </div>
                ))}
              </div>

              {m.status === "REJECTED" && (
                <div className="mt-3 flex items-start gap-2 rounded-lg bg-[var(--err-soft)] p-3 text-xs text-[var(--err)]">
                  <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0" />
                  <span>
                    Blocked from promotion: confirmed empty-evidence shortcut (all 303
                    INSUFFICIENT_EVIDENCE training rows had empty evidence).
                  </span>
                </div>
              )}

              <button
                onClick={() => setExpanded(isOpen ? null : m.model_id)}
                className="mt-4 inline-flex items-center gap-1 self-start text-xs font-medium text-accent hover:underline"
              >
                {isOpen ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
                Technical details
              </button>

              {isOpen && (
                <div className="mt-2 space-y-1.5 rounded-lg border border-line bg-surface-2 p-3 font-mono text-[11px] text-muted">
                  <div>id: {m.model_id}</div>
                  <div>version: {m.version}</div>
                  <div>dataset: {m.dataset_version}</div>
                  <div className="flex items-center gap-2 break-all">
                    <span>sha256: {m.artifact_sha256}</span>
                    <button
                      onClick={() => navigator.clipboard.writeText(m.artifact_sha256)}
                      className="rounded border border-line p-1 text-fg hover:border-accent"
                      title="Copy SHA-256"
                    >
                      <Copy className="h-3 w-3" />
                    </button>
                  </div>
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
