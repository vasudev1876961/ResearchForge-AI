import { AlertCircle, Inbox, Loader2 } from "lucide-react";

export function LoadingState({ label = "Loading…" }: { label?: string }) {
  return (
    <div className="flex items-center justify-center gap-2 py-16 text-sm text-muted">
      <Loader2 className="h-4 w-4 animate-spin text-accent" />
      <span>{label}</span>
    </div>
  );
}

export function ErrorState({ message }: { message: string }) {
  return (
    <div className="rounded-lg border border-line bg-surface p-5">
      <div className="flex items-center gap-2 text-sm font-semibold text-[var(--err)]">
        <AlertCircle className="h-4 w-4" />
        <span>Failed to load data</span>
      </div>
      <p className="mt-1.5 text-xs text-muted">{message}</p>
    </div>
  );
}

export function EmptyState({ title, description }: { title: string; description: string }) {
  return (
    <div className="flex flex-col items-center justify-center rounded-lg border border-dashed border-line bg-surface py-14 text-center">
      <Inbox className="h-6 w-6 text-muted" />
      <p className="mt-2 text-sm font-medium text-fg">{title}</p>
      <p className="mt-1 text-xs text-muted">{description}</p>
    </div>
  );
}
