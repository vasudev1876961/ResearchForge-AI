import { useQuery } from "@tanstack/react-query";
import { api } from "../../services/api";
import { StatusBadge } from "../../components/ui/StatusBadge";
import { ErrorState, LoadingState } from "../../components/ui/States";

export function SettingsPage() {
  const sb = useQuery({ queryKey: ["sandbox"], queryFn: api.sandbox });
  const caps = useQuery({ queryKey: ["capabilities"], queryFn: api.capabilities });

  if (sb.isLoading || caps.isLoading) return <LoadingState label="Loading settings…" />;
  if (sb.error || caps.error) {
    return <ErrorState message={((sb.error || caps.error) as Error).message} />;
  }

  return (
    <div className="mx-auto max-w-5xl space-y-4">
      <div>
        <h1 className="text-xl font-bold tracking-tight">Sandbox &amp; Settings</h1>
        <p className="text-xs text-muted">
          Localhost-only execution governance and operational capability matrix
        </p>
      </div>
      <div className="grid gap-4 md:grid-cols-2">
        <div className="rounded-xl border border-line bg-surface p-5">
          <h2 className="text-sm font-semibold">Docker Sandbox Readiness</h2>
          <div className="mt-3">
            <StatusBadge tone={sb.data?.ready ? "ok" : "warn"}>
              {sb.data?.ready ? "READY" : "UNAVAILABLE"}
            </StatusBadge>
          </div>
          <div className="mt-3 break-all rounded-lg bg-surface-2 p-2.5 font-mono text-[11px] text-muted">
            {sb.data?.image_id ?? "No image verified"}
          </div>
          <p className="mt-3 text-xs text-muted">
            User: 65534:65534 · Network: disabled · CPU: 1.0 · RAM: 512 MiB · PIDs: 64
          </p>
        </div>

        <div className="rounded-xl border border-line bg-surface p-5">
          <h2 className="mb-3 text-sm font-semibold">System Capabilities</h2>
          <div className="space-y-2 text-xs">
            {Object.entries(caps.data ?? {}).map(([k, v]) => (
              <div key={k} className="flex items-center justify-between border-b border-line pb-1.5 last:border-0">
                <span className="font-mono text-muted">{k}</span>
                <StatusBadge>{v}</StatusBadge>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
