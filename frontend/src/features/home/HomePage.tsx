import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  ArrowRight,
  BarChart3,
  Box,
  CheckCircle2,
  Database,
  FlaskConical,
  Network,
  Sparkles,
} from "lucide-react";
import { api } from "../../services/api";
import { ErrorState, LoadingState } from "../../components/ui/States";

const MODES = [
  { id: "experiments", label: "Experiments", target: "/experiments?search=" },
  { id: "memory", label: "Research Memory", target: "/research" },
  { id: "evidence", label: "Evidence Review", target: "/annotation" },
  { id: "models", label: "Models", target: "/models" },
] as const;

export function HomePage() {
  const [query, setQuery] = useState("");
  const [mode, setMode] = useState<(typeof MODES)[number]["id"]>("experiments");
  const navigate = useNavigate();
  const { data, isLoading, error } = useQuery({ queryKey: ["overview"], queryFn: api.overview });

  if (isLoading) return <LoadingState label="Preparing workspace…" />;
  if (error || !data) return <ErrorState message={(error as Error)?.message ?? "Unavailable"} />;

  const submit = () => {
    const q = query.trim();
    if (mode === "experiments") {
      navigate(q ? `/experiments?search=${encodeURIComponent(q)}` : "/experiments");
    } else if (mode === "memory") {
      navigate("/research");
    } else if (mode === "evidence") {
      navigate("/annotation");
    } else {
      navigate("/models");
    }
  };

  return (
    <div className="mx-auto flex min-h-[calc(100vh-110px)] max-w-4xl flex-col justify-center py-6">
      <div className="text-center">
        <div className="mx-auto mb-5 flex h-12 w-12 items-center justify-center rounded-2xl border border-line bg-[var(--accent-soft)] text-accent">
          <svg
            width="24"
            height="24"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
          >
            <path d="M12 2L3 7v10l9 5 9-5V7l-9-5z" />
            <path d="M12 22V12" />
            <path d="M21 7l-9 5-9-5" />
          </svg>
        </div>

        <h1 className="text-[40px] font-bold leading-[1.12] tracking-[-0.03em] text-fg">
          What would you like to research?
        </h1>
        <p className="mx-auto mt-3 max-w-xl text-[15px] text-muted">
          Explore evidence, compare experiments and investigate scientific questions across your
          local workspace.
        </p>

        {/* Research-first wide composer */}
        <div className="mx-auto mt-7 max-w-[820px] rounded-2xl border border-line bg-surface p-3 text-left shadow-sm transition-colors focus-within:border-accent focus-within:ring-2 focus-within:ring-[var(--accent-soft)]">
          <textarea
            rows={2}
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                submit();
              }
            }}
            placeholder="Search experiments, compare algorithms, or jump to evidence review…"
            className="w-full resize-none bg-transparent px-2 py-1.5 text-[15.5px] leading-relaxed text-fg outline-none placeholder:text-muted"
          />
          <div className="mt-2 flex flex-wrap items-center justify-between gap-2 border-t border-line pt-2.5">
            <div className="flex flex-wrap gap-1.5">
              {MODES.map((m) => (
                <button
                  key={m.id}
                  onClick={() => setMode(m.id)}
                  className={
                    mode === m.id
                      ? "rounded-lg bg-[var(--accent-soft)] px-2.5 py-1 text-xs font-semibold text-accent"
                      : "rounded-lg px-2.5 py-1 text-xs font-medium text-muted hover:bg-surface-2 hover:text-fg"
                  }
                >
                  {m.label}
                </button>
              ))}
            </div>
            <button
              onClick={submit}
              className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-accent px-4 text-xs font-semibold text-white transition-all hover:bg-[var(--accent-strong)]"
            >
              <span>Investigate</span>
              <ArrowRight className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>

        {/* Action Shortcuts */}
        <div className="mx-auto mt-6 grid max-w-[820px] grid-cols-2 gap-2.5 sm:grid-cols-4">
          <button
            onClick={() => navigate("/experiments")}
            className="flex flex-col items-start gap-2 rounded-xl border border-line bg-surface p-3.5 text-left transition-colors hover:border-accent hover:bg-surface-2"
          >
            <FlaskConical className="h-4 w-4 text-accent" />
            <div>
              <div className="text-[13px] font-semibold">Compare Experiments</div>
              <div className="text-[11.5px] text-muted">
                {data.counts.experiment_runs_v5 ?? 0} verified runs
              </div>
            </div>
          </button>
          <button
            onClick={() => navigate("/annotation")}
            className="flex flex-col items-start gap-2 rounded-xl border border-line bg-surface p-3.5 text-left transition-colors hover:border-accent hover:bg-surface-2"
          >
            <CheckCircle2 className="h-4 w-4 text-[var(--teal)]" />
            <div>
              <div className="text-[13px] font-semibold">Review Evidence</div>
              <div className="text-[11.5px] text-muted">
                {data.annotation.remaining_count ?? 0} remaining
              </div>
            </div>
          </button>
          <button
            onClick={() => navigate("/graph")}
            className="flex flex-col items-start gap-2 rounded-xl border border-line bg-surface p-3.5 text-left transition-colors hover:border-accent hover:bg-surface-2"
          >
            <Network className="h-4 w-4 text-[var(--warn)]" />
            <div>
              <div className="text-[13px] font-semibold">Explore Knowledge</div>
              <div className="text-[11.5px] text-muted">
                {data.counts.memory_records ?? 0} linked records
              </div>
            </div>
          </button>
          <button
            onClick={() => navigate("/models")}
            className="flex flex-col items-start gap-2 rounded-xl border border-line bg-surface p-3.5 text-left transition-colors hover:border-accent hover:bg-surface-2"
          >
            <Box className="h-4 w-4 text-[var(--ok)]" />
            <div>
              <div className="text-[13px] font-semibold">Inspect Models</div>
              <div className="text-[11.5px] text-muted">
                {data.counts.model_registry_entries ?? 0} registered
              </div>
            </div>
          </button>
        </div>

        <div className="mx-auto mt-6 flex max-w-[820px] flex-wrap items-center justify-center gap-4 text-xs text-muted">
          <button
            onClick={() => navigate("/dashboard")}
            className="inline-flex items-center gap-1.5 hover:text-fg"
          >
            <BarChart3 className="h-3.5 w-3.5" />
            Analytics Dashboard
          </button>
          <button
            onClick={() => navigate("/datasets")}
            className="inline-flex items-center gap-1.5 hover:text-fg"
          >
            <Database className="h-3.5 w-3.5" />
            SciFact Dataset v2
          </button>
          <button
            onClick={() => navigate("/research")}
            className="inline-flex items-center gap-1.5 hover:text-fg"
          >
            <Sparkles className="h-3.5 w-3.5" />
            Research Memory
          </button>
        </div>
      </div>
    </div>
  );
}
