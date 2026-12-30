import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { ArrowRight, CheckCircle2, FlaskConical, Network, Search } from "lucide-react";
import { api } from "../../services/api";
import { StatusBadge } from "../../components/ui/StatusBadge";
import { ErrorState, LoadingState } from "../../components/ui/States";

export function HomePage() {
  const [query, setQuery] = useState("");
  const navigate = useNavigate();
  const { data, isLoading, error } = useQuery({ queryKey: ["overview"], queryFn: api.overview });

  if (isLoading) return <LoadingState label="Loading workspace overview…" />;
  if (error || !data) return <ErrorState message={(error as Error)?.message ?? "Unavailable"} />;

  const c = data.counts;
  const submit = () => {
    const q = query.trim();
    navigate(q ? `/experiments?search=${encodeURIComponent(q)}` : "/experiments");
  };

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <section className="mx-auto max-w-2xl py-6 text-center">
        <h1 className="text-3xl font-bold tracking-tight">What would you like to investigate?</h1>
        <p className="mt-2 text-sm text-muted">{data.mode_notice}</p>
        <div className="mt-5 flex items-center gap-2 rounded-xl border border-line bg-surface px-3 py-2 focus-within:border-accent focus-within:ring-2 focus-within:ring-[var(--accent-soft)]">
          <Search className="h-4 w-4 shrink-0 text-muted" />
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && submit()}
            placeholder="Search experiments, verify a claim, or explore research memory…"
            className="w-full bg-transparent text-sm text-fg outline-none placeholder:text-muted"
          />
          <button
            onClick={submit}
            className="inline-flex shrink-0 items-center gap-1 rounded-lg bg-accent px-3 py-1.5 text-xs font-semibold text-white hover:brightness-105"
          >
            Search
            <ArrowRight className="h-3.5 w-3.5" />
          </button>
        </div>
        <div className="mt-3 flex flex-wrap justify-center gap-2">
          <button
            onClick={() => navigate("/annotation")}
            className="inline-flex items-center gap-1.5 rounded-lg border border-line bg-surface px-3 py-1.5 text-xs font-medium text-fg hover:border-accent"
          >
            <CheckCircle2 className="h-3.5 w-3.5 text-accent" />
            Verify Evidence ({data.annotation.remaining_count ?? 0} remaining)
          </button>
          <button
            onClick={() => navigate("/experiments")}
            className="inline-flex items-center gap-1.5 rounded-lg border border-line bg-surface px-3 py-1.5 text-xs font-medium text-fg hover:border-accent"
          >
            <FlaskConical className="h-3.5 w-3.5 text-accent" />
            Review Experiments ({c.experiment_runs_v5 ?? 0})
          </button>
          <button
            onClick={() => navigate("/graph")}
            className="inline-flex items-center gap-1.5 rounded-lg border border-line bg-surface px-3 py-1.5 text-xs font-medium text-fg hover:border-accent"
          >
            <Network className="h-3.5 w-3.5 text-accent" />
            Knowledge Graph
          </button>
        </div>
      </section>

      <section className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <div className="rounded-lg border border-line bg-surface p-4">
          <div className="text-xs text-muted">Verified Experiments</div>
          <div className="mt-1 font-mono text-2xl font-bold">{c.experiment_runs_v5 ?? 0}</div>
        </div>
        <div className="rounded-lg border border-line bg-surface p-4">
          <div className="text-xs text-muted">Evidence Review Queue</div>
          <div className="mt-1 font-mono text-2xl font-bold">
            {data.annotation.reviewed_count ?? 0}/{data.annotation.total_queue ?? 0}
          </div>
        </div>
        <div className="rounded-lg border border-line bg-surface p-4">
          <div className="text-xs text-muted">Registered / Promoted</div>
          <div className="mt-1 font-mono text-2xl font-bold">
            {c.model_registry_entries ?? 0} / 0
          </div>
        </div>
        <div className="rounded-lg border border-line bg-surface p-4">
          <div className="text-xs text-muted">Research Memory</div>
          <div className="mt-1 font-mono text-2xl font-bold">{c.memory_records ?? 0}</div>
        </div>
      </section>

      <section className="grid gap-4 lg:grid-cols-2">
        <div className="rounded-lg border border-line bg-surface p-4">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="text-sm font-semibold">Recent Experiments</h2>
            <button onClick={() => navigate("/experiments")} className="text-xs text-accent hover:underline">
              View all
            </button>
          </div>
          <table className="w-full text-xs">
            <thead>
              <tr className="border-b border-line text-left text-muted">
                <th className="pb-2 font-medium">Dataset</th>
                <th className="pb-2 font-medium">Algorithm</th>
                <th className="pb-2 font-medium">Seed</th>
                <th className="pb-2 font-medium">Status</th>
              </tr>
            </thead>
            <tbody>
              {data.recent_experiments.map((r) => (
                <tr key={r.run_id} className="border-b border-line last:border-0">
                  <td className="py-2">{r.dataset_id}</td>
                  <td className="py-2 font-mono">{r.model_id}</td>
                  <td className="py-2 font-mono">{r.seed}</td>
                  <td className="py-2">
                    <StatusBadge tone={r.status === "COMPLETED" ? "ok" : "warn"}>
                      {r.status}
                    </StatusBadge>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="rounded-lg border border-line bg-surface p-4">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="text-sm font-semibold">Registered Model Artifacts</h2>
            <button onClick={() => navigate("/models")} className="text-xs text-accent hover:underline">
              Inspect
            </button>
          </div>
          <table className="w-full text-xs">
            <thead>
              <tr className="border-b border-line text-left text-muted">
                <th className="pb-2 font-medium">Model</th>
                <th className="pb-2 font-medium">Version</th>
                <th className="pb-2 font-medium">Status</th>
              </tr>
            </thead>
            <tbody>
              {data.models.map((m) => (
                <tr key={m.model_id} className="border-b border-line last:border-0">
                  <td className="py-2 font-mono">{m.model_family}</td>
                  <td className="py-2 font-mono text-muted">{m.version}</td>
                  <td className="py-2">
                    <StatusBadge tone={m.status === "REJECTED" ? "err" : "accent"}>
                      {m.status}
                    </StatusBadge>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
