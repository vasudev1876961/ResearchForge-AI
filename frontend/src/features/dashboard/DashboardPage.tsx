import { useMemo } from "react";
import { useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Box, CheckCircle2, FlaskConical, Sparkles } from "lucide-react";
import { api } from "../../services/api";
import { StatusBadge } from "../../components/ui/StatusBadge";
import { ErrorState, LoadingState } from "../../components/ui/States";

const PIE_COLORS = ["#34d399", "#2dd4bf", "#f87171", "#fbbf24"];

export function DashboardPage() {
  const navigate = useNavigate();
  const ov = useQuery({ queryKey: ["overview"], queryFn: api.overview });
  const exp = useQuery({ queryKey: ["experiments-all"], queryFn: () => api.experiments({}) });

  const stats = useMemo(() => {
    const items = exp.data?.items ?? [];
    const byStatus: Record<string, number> = {};
    const byDataset: Record<string, number[]> = {};
    for (const r of items) {
      byStatus[r.status] = (byStatus[r.status] ?? 0) + 1;
      if (r.macro_f1 != null) {
        byDataset[r.dataset_id] = byDataset[r.dataset_id] ?? [];
        byDataset[r.dataset_id].push(r.macro_f1);
      }
    }
    return {
      statusData: Object.entries(byStatus).map(([name, value]) => ({ name, value })),
      dsData: Object.entries(byDataset).map(([dataset, vals]) => ({
        dataset,
        mean_macro_f1: Number((vals.reduce((a, b) => a + b, 0) / vals.length).toFixed(4)),
      })),
    };
  }, [exp.data]);

  if (ov.isLoading || exp.isLoading) return <LoadingState label="Loading analytics dashboard…" />;
  if (ov.error || exp.error || !ov.data) {
    return <ErrorState message={((ov.error || exp.error) as Error)?.message ?? "Unavailable"} />;
  }

  const c = ov.data.counts;
  const ann = ov.data.annotation;

  return (
    <div className="w-full space-y-5">
      <div>
        <h1 className="text-[28px] font-bold tracking-tight">Research Dashboard</h1>
        <p className="text-sm text-muted">
          Unified verification metrics across experiments, evidence reviews, models, and memory.
        </p>
      </div>

      {/* Summary KPI Grid */}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <button
          onClick={() => navigate("/experiments")}
          className="rounded-xl border border-line bg-surface p-5 text-left transition-colors hover:border-accent"
        >
          <div className="flex items-center justify-between text-xs text-muted">
            <span>Verified Experiments</span>
            <FlaskConical className="h-4 w-4 text-accent" />
          </div>
          <div className="mt-2 font-mono text-3xl font-bold">{c.experiment_runs_v5 ?? 0}</div>
          <div className="mt-1 text-xs text-muted">Includes 46 recovered in Phase 9.2</div>
        </button>

        <button
          onClick={() => navigate("/annotation")}
          className="rounded-xl border border-line bg-surface p-5 text-left transition-colors hover:border-accent"
        >
          <div className="flex items-center justify-between text-xs text-muted">
            <span>Annotation Progress</span>
            <CheckCircle2 className="h-4 w-4 text-[var(--teal)]" />
          </div>
          <div className="mt-2 font-mono text-3xl font-bold">
            {ann.reviewed_count}/{ann.total_queue}
          </div>
          <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-surface-2">
            <div className="h-full bg-[var(--teal)]" style={{ width: `${ann.completion_pct}%` }} />
          </div>
        </button>

        <button
          onClick={() => navigate("/models")}
          className="rounded-xl border border-line bg-surface p-5 text-left transition-colors hover:border-accent"
        >
          <div className="flex items-center justify-between text-xs text-muted">
            <span>Registered Models</span>
            <Box className="h-4 w-4 text-[var(--ok)]" />
          </div>
          <div className="mt-2 font-mono text-3xl font-bold">{c.model_registry_entries ?? 0}</div>
          <div className="mt-1 text-xs text-muted">0 promoted · deterministic fallback</div>
        </button>

        <button
          onClick={() => navigate("/research")}
          className="rounded-xl border border-line bg-surface p-5 text-left transition-colors hover:border-accent"
        >
          <div className="flex items-center justify-between text-xs text-muted">
            <span>Research Memories</span>
            <Sparkles className="h-4 w-4 text-[var(--warn)]" />
          </div>
          <div className="mt-2 font-mono text-3xl font-bold">{c.memory_records ?? 0}</div>
          <div className="mt-1 text-xs text-muted">Persistent SQLite knowledge</div>
        </button>
      </div>

      {/* Charts */}
      <div className="grid gap-4 lg:grid-cols-12">
        <div className="rounded-xl border border-line bg-surface p-5 lg:col-span-7">
          <h2 className="mb-3 text-sm font-semibold">Mean Macro F1 by Dataset</h2>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={stats.dsData}>
                <CartesianGrid stroke="var(--border)" strokeDasharray="3 3" />
                <XAxis dataKey="dataset" tick={{ fill: "var(--muted)", fontSize: 12 }} />
                <YAxis domain={[0, 1]} tick={{ fill: "var(--muted)", fontSize: 12 }} />
                <Tooltip
                  contentStyle={{
                    background: "var(--surface)",
                    border: "1px solid var(--border)",
                    fontSize: 12,
                  }}
                />
                <Bar
                  dataKey="mean_macro_f1"
                  fill="var(--accent)"
                  radius={[6, 6, 0, 0]}
                  isAnimationActive={false}
                />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-xl border border-line bg-surface p-5 lg:col-span-5">
          <h2 className="mb-3 text-sm font-semibold">Effective Verification Status</h2>
          <div className="h-52">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={stats.statusData}
                  dataKey="value"
                  nameKey="name"
                  innerRadius={52}
                  outerRadius={82}
                  isAnimationActive={false}
                >
                  {stats.statusData.map((_, i) => (
                    <Cell key={i} fill={PIE_COLORS[i % PIE_COLORS.length]} />
                  ))}
                </Pie>
                <Tooltip
                  contentStyle={{
                    background: "var(--surface)",
                    border: "1px solid var(--border)",
                    fontSize: 12,
                  }}
                />
              </PieChart>
            </ResponsiveContainer>
          </div>
          <div className="flex flex-wrap justify-center gap-2">
            {stats.statusData.map((s, i) => (
              <StatusBadge key={s.name}>
                <span
                  className="mr-1.5 h-2 w-2 rounded-full"
                  style={{ background: PIE_COLORS[i % PIE_COLORS.length] }}
                />
                {s.name}: {s.value}
              </StatusBadge>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
