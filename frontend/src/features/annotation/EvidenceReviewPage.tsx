import { useEffect, useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Eye,
  EyeOff,
  HelpCircle,
  Maximize2,
  Minimize2,
  Sparkles,
  XCircle,
} from "lucide-react";
import clsx from "clsx";
import { api } from "../../services/api";
import type { AssistanceReport } from "../../types/api";
import { StatusBadge } from "../../components/ui/StatusBadge";
import { EmptyState, ErrorState, LoadingState } from "../../components/ui/States";

const PRIMARY_LABELS = ["SUPPORTED", "CONTRADICTED", "INSUFFICIENT_EVIDENCE"] as const;
const SECONDARY_LABELS = [
  "IRRELEVANT_DOCUMENT",
  "AMBIGUOUS",
  "NEEDS_EXPERT_REVIEW",
  "SKIP",
] as const;
const ALL_LABELS = [...PRIMARY_LABELS, ...SECONDARY_LABELS];

export function EvidenceReviewPage({
  focusMode,
  setFocusMode,
}: {
  focusMode: boolean;
  setFocusMode: (v: boolean) => void;
}) {
  const qc = useQueryClient();
  const [filter, setFilter] = useState("all");
  const [strategy, setStrategy] = useState("sequential");
  const [pilot, setPilot] = useState(false);
  const [search, setSearch] = useState("");
  const [idx, setIdx] = useState(0);
  const [selectedLabel, setSelectedLabel] = useState<string | null>(null);
  const [selectedSents, setSelectedSents] = useState<number[]>([]);
  const [rationale, setRationale] = useState("");
  const [notes, setNotes] = useState("");
  const [confidence, setConfidence] = useState(3);
  const [assist, setAssist] = useState<AssistanceReport | null>(null);
  const [msg, setMsg] = useState<{ tone: "ok" | "err"; text: string } | null>(null);
  const openedAt = useRef(Date.now());

  const [reviewMode, setReviewMode] = useState<"blind" | "revision">("blind");
  const { data, isLoading, error } = useQuery({
    queryKey: ["ann-queue", filter, strategy, pilot, search, reviewMode],
    queryFn: () => api.annotationQueue({ filter, strategy, pilot, search, mode: reviewMode }),
  });

  const items = data?.items ?? [];
  const item = items[Math.min(idx, Math.max(items.length - 1, 0))];

  const resetDraft = () => {
    setSelectedLabel(null);
    setSelectedSents([]);
    setRationale("");
    setNotes("");
    setConfidence(3);
    setAssist(null);
    setMsg(null);
    openedAt.current = Date.now();
  };

  const move = (delta: number) => {
    if (!items.length) return;
    const next = Math.max(0, Math.min(items.length - 1, idx + delta));
    setIdx(next);
    resetDraft();
  };

  const submit = async () => {
    if (!item) return;
    if (!selectedLabel) {
      setMsg({ tone: "err", text: "Choose a classification label (1–7) before saving." });
      return;
    }
    try {
      const res = await api.saveAnnotation({
        record_id: item.record_id,
        reviewer_id: "vasud",
        assigned_label: selectedLabel,
        selected_sentence_ids: [...selectedSents].sort((a, b) => a - b),
        confidence,
        rationale,
        notes,
        review_duration_seconds: Math.max(0, (Date.now() - openedAt.current) / 1000),
      });
      setMsg({ tone: "ok", text: `Saved revision #${res.saved.revision_number} (${res.saved.assigned_label}).` });
      qc.invalidateQueries({ queryKey: ["ann-queue"] });
      qc.invalidateQueries({ queryKey: ["overview"] });
      if (idx < items.length - 1) {
        setIdx(idx + 1);
        resetDraft();
      }
    } catch (e) {
      setMsg({ tone: "err", text: (e as Error).message });
    }
  };

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement)?.tagName;
      if (tag === "TEXTAREA" || tag === "INPUT" || tag === "SELECT") {
        if (e.ctrlKey && e.key === "Enter") submit();
        return;
      }
      if (e.key >= "1" && e.key <= "7") {
        setSelectedLabel(ALL_LABELS[Number(e.key) - 1]);
      } else if (e.key === "[") {
        move(-1);
      } else if (e.key === "]") {
        move(1);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  const toggleAssist = async () => {
    if (!item) return;
    if (assist) {
      setAssist(null);
      return;
    }
    const rep = await api.annotationAssist(item.record_id);
    setAssist(rep);
  };

  if (isLoading) return <LoadingState label="Loading evidence review queue…" />;
  if (error || !data) return <ErrorState message={(error as Error)?.message ?? "Unavailable"} />;

  const stats = data.stats;

  return (
    <div className={clsx("mx-auto max-w-[1600px] space-y-3", focusMode && "p-5")}>
      {/* Top Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-line bg-surface px-3 py-2">
        <div className="flex flex-wrap items-center gap-2">
          <select
            value={filter}
            onChange={(e) => {
              setFilter(e.target.value);
              setIdx(0);
              resetDraft();
            }}
            className="rounded-md border border-line bg-surface-2 px-2 py-1 text-xs text-fg"
          >
            <option value="all">All records</option>
            <option value="unreviewed">Unreviewed</option>
            <option value="reviewed">Reviewed</option>
            <option value="flagged">Ambiguous</option>
            <option value="expert">Expert review</option>
            <option value="skipped">Skipped</option>
          </select>
          <select
            value={strategy}
            onChange={(e) => {
              setStrategy(e.target.value);
              setIdx(0);
              resetDraft();
            }}
            className="rounded-md border border-line bg-surface-2 px-2 py-1 text-xs text-fg"
          >
            <option value="sequential">Sequential</option>
            <option value="difficult_first">Difficult first</option>
            <option value="shortest_first">Shortest first</option>
            <option value="stratified">Stratified</option>
            <option value="random_seeded">Random (seed 42)</option>
          </select>
          <input
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setIdx(0);
            }}
            placeholder="Search claim or title…"
            className="rounded-md border border-line bg-surface-2 px-2.5 py-1 text-xs text-fg outline-none focus:border-accent"
          />
          <label className="inline-flex cursor-pointer items-center gap-1.5 text-xs text-muted">
            <input
              type="checkbox"
              checked={pilot}
              onChange={(e) => {
                setPilot(e.target.checked);
                setIdx(0);
                resetDraft();
              }}
            />
            Pilot (30)
          </label>
        </div>

        <div className="flex items-center gap-2">
          <select
            value={reviewMode}
            onChange={(e) => {
              setReviewMode(e.target.value as "blind" | "revision");
              setIdx(0);
              resetDraft();
            }}
            className="rounded-md border border-line bg-surface-2 px-2 py-1 text-xs text-fg"
          >
            <option value="blind">Mode A · Blind</option>
            <option value="revision">Revision Mode</option>
          </select>
          <StatusBadge tone="ok">
            {stats.reviewed_count}/{stats.total_queue} ({stats.completion_pct}%)
          </StatusBadge>
          <StatusBadge tone={assist ? "warn" : "neutral"}>
            {assist ? "Mode B · Assisted" : reviewMode === "blind" ? "Blind" : "Revision"}
          </StatusBadge>
          <button
            onClick={() => move(-1)}
            disabled={idx === 0}
            className="rounded-md border border-line bg-surface-2 p-1 text-fg disabled:opacity-40"
            aria-label="Previous record"
          >
            <ChevronLeft className="h-4 w-4" />
          </button>
          <span className="font-mono text-xs text-muted">
            {items.length ? idx + 1 : 0}/{items.length}
          </span>
          <button
            onClick={() => move(1)}
            disabled={idx >= items.length - 1}
            className="rounded-md border border-line bg-surface-2 p-1 text-fg disabled:opacity-40"
            aria-label="Next record"
          >
            <ChevronRight className="h-4 w-4" />
          </button>
          <button
            onClick={() => setFocusMode(!focusMode)}
            className="inline-flex items-center gap-1 rounded-md border border-line bg-surface-2 px-2 py-1 text-xs text-fg hover:border-accent"
          >
            {focusMode ? <Minimize2 className="h-3.5 w-3.5" /> : <Maximize2 className="h-3.5 w-3.5" />}
            <span>{focusMode ? "Exit Focus" : "Focus"}</span>
          </button>
        </div>
      </div>

      {/* Progress Bar */}
      <div className="h-1.5 overflow-hidden rounded-full bg-surface-2">
        <div
          className="h-full bg-[var(--ok)] transition-all"
          style={{ width: `${stats.completion_pct}%` }}
        />
      </div>

      {!item ? (
        <EmptyState
          title="No matching records"
          description="Adjust filters, search text, or switch off Pilot mode."
        />
      ) : (
        <div className="grid gap-4 lg:grid-cols-[minmax(0,65%)_minmax(320px,35%)]">
          {/* Reading Panel (65%) */}
          <article className="rounded-xl border border-line bg-surface p-6 lg:p-7">
            <div className="flex items-center justify-between gap-2">
              <StatusBadge tone="accent">Scientific Claim</StatusBadge>
              <span className="font-mono text-[11px] text-muted">{item.record_id}</span>
            </div>
            <h2 className="mt-3 max-w-[70ch] text-[19px] font-semibold leading-snug tracking-tight">
              {item.claim_text}
            </h2>

            <hr className="my-5 border-line" />

            <div className="flex items-center justify-between gap-2">
              <StatusBadge>Evidence Abstract</StatusBadge>
              <span className="font-mono text-[11px] text-muted">doc_id={item.document_id}</span>
            </div>
            <h3 className="mt-2 max-w-[70ch] text-[15px] font-semibold">
              {item.title || "(Untitled abstract)"}
            </h3>

            <div className="mt-3 space-y-1">
              {item.sentences.map((sent, si) => {
                const isSel = selectedSents.includes(si);
                const isHint = assist?.relevant_sentence_ids.includes(si) ?? false;
                return (
                  <div
                    key={si}
                    onClick={() =>
                      setSelectedSents((prev) =>
                        prev.includes(si) ? prev.filter((x) => x !== si) : [...prev, si]
                      )
                    }
                    className={clsx(
                      "max-w-[74ch] cursor-pointer rounded-lg border px-3 py-1.5 text-[15.5px] leading-[1.68] transition-colors",
                      isSel
                        ? "border-accent bg-[var(--accent-soft)]"
                        : "border-transparent hover:bg-surface-2",
                      isHint && "border-l-2 border-l-[var(--warn)]"
                    )}
                  >
                    <span className="mr-2 font-mono text-[11px] font-semibold text-muted">
                      [{si}]
                    </span>
                    {sent}
                  </div>
                );
              })}
            </div>

            {assist && (
              <div className="mt-5 rounded-lg border border-line bg-surface-2 p-4 text-xs">
                <div className="mb-1.5 flex items-center gap-2">
                  <Sparkles className="h-3.5 w-3.5 text-[var(--warn)]" />
                  <span className="font-semibold">
                    Deterministic Assistance v{assist.assistance_version}
                  </span>
                  <StatusBadge tone="warn">Priority: {assist.review_priority}</StatusBadge>
                </div>
                <p className="text-fg">{assist.explanation}</p>
                <p className="mt-1 text-muted">
                  <b>Matched:</b> {assist.matched_terms.slice(0, 12).join(", ") || "none"} ·{" "}
                  <b>Missing:</b> {assist.missing_concepts.slice(0, 10).join(", ") || "none"}
                </p>
                <p className="mt-1 text-muted">
                  <b>Numbers agree:</b> {assist.numerical_agreements.join(", ") || "none"} ·{" "}
                  <b>Discrepancies:</b> {assist.numerical_discrepancies.join(", ") || "none"}
                </p>
                <p className="mt-1.5 italic text-muted">{assist.limitations}</p>
              </div>
            )}
          </article>

          {/* Sticky Decision Panel (35%) */}
          <aside className="flex flex-col gap-3 rounded-xl border border-line bg-surface p-5 lg:sticky lg:top-0 lg:self-start">
            <div className="flex items-center justify-between">
              <span className="text-sm font-semibold">Decision</span>
              <StatusBadge tone={item.review_status === "REVIEWED" ? "ok" : "neutral"}>
                {item.review_status}
              </StatusBadge>
            </div>

            <div className="space-y-1.5">
              <div className="text-[10px] font-semibold uppercase tracking-wider text-muted">
                Primary
              </div>
              {PRIMARY_LABELS.map((lbl, i) => {
                const Icon =
                  lbl === "SUPPORTED"
                    ? CheckCircle2
                    : lbl === "CONTRADICTED"
                      ? XCircle
                      : HelpCircle;
                const iconCls =
                  lbl === "SUPPORTED"
                    ? "text-[var(--ok)]"
                    : lbl === "CONTRADICTED"
                      ? "text-[var(--err)]"
                      : "text-[var(--warn)]";
                return (
                  <button
                    key={lbl}
                    onClick={() => setSelectedLabel(lbl)}
                    className={clsx(
                      "flex w-full items-center justify-between rounded-lg border px-3 py-2.5 text-left text-xs font-semibold transition-colors",
                      selectedLabel === lbl
                        ? "border-accent bg-[var(--accent-soft)] text-accent"
                        : "border-line bg-surface-2 text-fg hover:border-accent"
                    )}
                  >
                    <span className="inline-flex items-center gap-2">
                      <Icon className={clsx("h-4 w-4", iconCls)} />
                      {lbl.replace(/_/g, " ")}
                    </span>
                    <kbd className="font-mono text-[10px] text-muted">{i + 1}</kbd>
                  </button>
                );
              })}
            </div>

            <div className="grid grid-cols-2 gap-1.5">
              {SECONDARY_LABELS.map((lbl, i) => (
                <button
                  key={lbl}
                  onClick={() => setSelectedLabel(lbl)}
                  className={clsx(
                    "flex items-center justify-between rounded-lg border px-2.5 py-1.5 text-left text-[11px] font-medium transition-colors",
                    selectedLabel === lbl
                      ? "border-accent bg-[var(--accent-soft)] text-accent"
                      : "border-line bg-surface-2 text-muted hover:border-accent hover:text-fg"
                  )}
                >
                  <span className="truncate">{lbl.replace(/_/g, " ")}</span>
                  <kbd className="font-mono text-[10px]">{i + 4}</kbd>
                </button>
              ))}
            </div>

            <div className="text-xs text-muted">
              Selected sentences:{" "}
              <span className="font-mono text-fg">
                {selectedSents.length ? [...selectedSents].sort((a, b) => a - b).join(", ") : "none"}
              </span>
            </div>

            <div>
              <label className="text-[11px] text-muted">
                Rationale (required for Supported / Contradicted)
              </label>
              <textarea
                value={rationale}
                onChange={(e) => setRationale(e.target.value)}
                placeholder="Cite sentence numbers and explain your judgment…"
                className="mt-1 w-full rounded-lg border border-line bg-surface-2 p-2 text-xs text-fg outline-none focus:border-accent"
                rows={3}
              />
            </div>

            <div>
              <label className="flex items-center justify-between text-[11px] text-muted">
                <span>Confidence</span>
                <span className="font-mono font-semibold text-fg">{confidence}/5</span>
              </label>
              <input
                type="range"
                min={1}
                max={5}
                value={confidence}
                onChange={(e) => setConfidence(Number(e.target.value))}
                className="mt-1 w-full accent-[var(--accent)]"
              />
            </div>

            <button
              onClick={toggleAssist}
              className="inline-flex items-center justify-center gap-1.5 rounded-lg border border-line bg-surface-2 px-3 py-1.5 text-xs font-medium text-fg hover:border-accent"
            >
              {assist ? <EyeOff className="h-3.5 w-3.5" /> : <Eye className="h-3.5 w-3.5" />}
              {assist ? "Hide Assistance" : "Reveal Assistance (Mode B)"}
            </button>

            <button
              onClick={submit}
              className="rounded-lg bg-accent px-3 py-2 text-xs font-semibold text-white hover:brightness-105"
            >
              Save &amp; Next (Ctrl+Enter)
            </button>

            {msg && (
              <div
                className={clsx(
                  "text-xs",
                  msg.tone === "ok" ? "text-[var(--ok)]" : "text-[var(--err)]"
                )}
              >
                {msg.text}
              </div>
            )}

            <div className="border-t border-line pt-2 text-[11px] text-muted">
              {reviewMode === "blind"
                ? "Blind mode — prior decisions and weak labels are hidden."
                : item.latest_annotation
                  ? `Prior revision #${item.latest_annotation.revision_number}: ${item.latest_annotation.assigned_label}`
                  : "No prior human annotation recorded."}
            </div>
          </aside>
        </div>
      )}
    </div>
  );
}
