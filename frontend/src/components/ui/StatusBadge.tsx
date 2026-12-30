import clsx from "clsx";

type Tone = "neutral" | "ok" | "warn" | "err" | "accent";

const TONE_CLASS: Record<Tone, string> = {
  neutral: "bg-surface-2 text-muted border border-line",
  ok: "bg-[var(--ok-soft)] text-[var(--ok)] border border-transparent",
  warn: "bg-[var(--warn-soft)] text-[var(--warn)] border border-transparent",
  err: "bg-[var(--err-soft)] text-[var(--err)] border border-transparent",
  accent: "bg-[var(--accent-soft)] text-accent border border-transparent",
};

export function StatusBadge({
  children,
  tone = "neutral",
  className,
}: {
  children: React.ReactNode;
  tone?: Tone;
  className?: string;
}) {
  return (
    <span
      className={clsx(
        "inline-flex items-center rounded-md px-2 py-0.5 text-[11px] font-semibold leading-tight whitespace-nowrap",
        TONE_CLASS[tone],
        className
      )}
    >
      {children}
    </span>
  );
}
