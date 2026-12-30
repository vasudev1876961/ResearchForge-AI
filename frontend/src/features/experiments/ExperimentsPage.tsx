import { useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  createColumnHelper,
  flexRender,
  getCoreRowModel,
  getPaginationRowModel,
  getSortedRowModel,
  type SortingState,
  useReactTable,
} from "@tanstack/react-table";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { ArrowUpDown } from "lucide-react";
import { api } from "../../services/api";
import type { ExperimentRow } from "../../types/api";
import { StatusBadge } from "../../components/ui/StatusBadge";
import { ErrorState, LoadingState } from "../../components/ui/States";

const col = createColumnHelper<ExperimentRow>();
const fmt = (v: number | null | undefined, d = 4) => (v == null ? "—" : v.toFixed(d));

export function ExperimentsPage() {
  const [params] = useSearchParams();
  const [dataset, setDataset] = useState("");
  const [model, setModel] = useState("");
  const [search, setSearch] = useState(params.get("search") ?? "");
  const [sorting, setSorting] = useState<SortingState>([]);

  const { data, isLoading, error } = useQuery({
    queryKey: ["experiments", dataset, model, search],
    queryFn: () => api.experiments({ dataset, model, search }),
  });

  const columns = useMemo(
    () => [
      col.accessor("dataset_id", { header: "Dataset" }),
      col.accessor("model_id", {
        header: "Algorithm",
        cell: (i) => <span className="font-mono">{i.getValue()}</span>,
      }),
      col.accessor("seed", {
        header: "Seed",
        cell: (i) => <span className="font-mono">{i.getValue()}</span>,
      }),
      col.accessor("accuracy", {
        header: "Accuracy",
        cell: (i) => <span className="font-mono">{fmt(i.getValue())}</span>,
      }),
      col.accessor("macro_f1", {
        header: "Macro F1",
        cell: (i) => <span className="font-mono">{fmt(i.getValue())}</span>,
      }),
      col.accessor("roc_auc", {
        header: "ROC-AUC",
        cell: (i) => <span className="font-mono">{fmt(i.getValue())}</span>,
      }),
      col.accessor("train_seconds", {
        header: "Train (s)",
        cell: (i) => <span className="font-mono">{fmt(i.getValue())}</span>,
      }),
      col.accessor("status", {
        header: "Status",
        cell: (i) => {
          const val = i.getValue();
          const tone =
            val === "VERIFIED" || val === "COMPLETED"
              ? "ok"
              : val === "RECOVERED_VERIFIED"
                ? "accent"
                : "warn";
          return <StatusBadge tone={tone}>{val}</StatusBadge>;
        },
      }),
    ],
    []
  );

  const table = useReactTable({
    data: data?.items ?? [],
    columns,
    state: { sorting },
    onSortingChange: setSorting,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
    getPaginationRowModel: getPaginationRowModel(),
    initialState: { pagination: { pageSize: 20 } },
  });

  // Aggregate real mean macro_f1 by algorithm for Recharts
  const chartData = useMemo(() => {
    const groups: Record<string, number[]> = {};
    for (const r of data?.items ?? []) {
      if (r.macro_f1 != null) {
        groups[r.model_id] = groups[r.model_id] ?? [];
        groups[r.model_id].push(r.macro_f1);
      }
    }
    return Object.entries(groups).map(([algo, vals]) => ({
      algorithm: algo,
      mean_macro_f1: Number((vals.reduce((a, b) => a + b, 0) / vals.length).toFixed(4)),
    }));
  }, [data]);

  if (isLoading) return <LoadingState label="Loading experiments…" />;
  if (error || !data) return <ErrorState message={(error as Error)?.message ?? "Unavailable"} />;

  return (
    <div className="mx-auto max-w-7xl space-y-4">
      <div>
        <h1 className="text-xl font-bold tracking-tight">Experiments</h1>
        <p className="text-xs text-muted">
          {data.total} verified runs from SQLite (<span className="font-mono">experiment_runs_v5</span>)
        </p>
      </div>

      {chartData.length > 0 && (
        <div className="rounded-xl border border-line bg-surface p-4">
          <div className="mb-2 text-xs font-semibold text-muted">
            Mean Macro F1 by Algorithm (Filtered Runs)
          </div>
          <div className="h-52 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chartData}>
                <CartesianGrid stroke="var(--border)" strokeDasharray="3 3" />
                <XAxis dataKey="algorithm" tick={{ fill: "var(--muted)", fontSize: 11 }} />
                <YAxis domain={[0, 1]} tick={{ fill: "var(--muted)", fontSize: 11 }} />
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
                  radius={[5, 5, 0, 0]}
                  isAnimationActive={false}
                />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      )}

      <div className="flex flex-wrap items-center gap-2">
        <select
          value={dataset}
          onChange={(e) => setDataset(e.target.value)}
          className="rounded-md border border-line bg-surface px-2.5 py-1.5 text-xs text-fg"
        >
          <option value="">All datasets</option>
          {data.datasets.map((d) => (
            <option key={d} value={d}>
              {d}
            </option>
          ))}
        </select>
        <select
          value={model}
          onChange={(e) => setModel(e.target.value)}
          className="rounded-md border border-line bg-surface px-2.5 py-1.5 text-xs text-fg"
        >
          <option value="">All algorithms</option>
          {data.models.map((m) => (
            <option key={m} value={m}>
              {m}
            </option>
          ))}
        </select>
        <input
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Search run ID or status…"
          className="rounded-md border border-line bg-surface px-2.5 py-1.5 text-xs text-fg outline-none focus:border-accent"
        />
      </div>

      <div className="overflow-x-auto rounded-xl border border-line bg-surface">
        <table className="w-full text-xs">
          <thead className="bg-surface-2 text-left text-[11px] uppercase tracking-wider text-muted">
            {table.getHeaderGroups().map((hg) => (
              <tr key={hg.id}>
                {hg.headers.map((h) => (
                  <th
                    key={h.id}
                    onClick={h.column.getToggleSortingHandler()}
                    className="cursor-pointer select-none px-3 py-2.5 font-medium"
                  >
                    <span className="inline-flex items-center gap-1">
                      {flexRender(h.column.columnDef.header, h.getContext())}
                      <ArrowUpDown className="h-3 w-3 opacity-60" />
                    </span>
                  </th>
                ))}
              </tr>
            ))}
          </thead>
          <tbody>
            {table.getRowModel().rows.map((row) => (
              <tr key={row.id} className="border-t border-line hover:bg-surface-2">
                {row.getVisibleCells().map((cell) => (
                  <td key={cell.id} className="px-3 py-2">
                    {flexRender(cell.column.columnDef.cell, cell.getContext())}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
        <div className="flex items-center justify-between border-t border-line px-3 py-2 text-xs text-muted">
          <span>
            Page {table.getState().pagination.pageIndex + 1} of {table.getPageCount()}
          </span>
          <div className="flex gap-1.5">
            <button
              onClick={() => table.previousPage()}
              disabled={!table.getCanPreviousPage()}
              className="rounded border border-line bg-surface-2 px-2 py-1 disabled:opacity-40"
            >
              Prev
            </button>
            <button
              onClick={() => table.nextPage()}
              disabled={!table.getCanNextPage()}
              className="rounded border border-line bg-surface-2 px-2 py-1 disabled:opacity-40"
            >
              Next
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
