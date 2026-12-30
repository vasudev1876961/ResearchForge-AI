import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Search } from "lucide-react";

const COMMANDS = [
  { label: "Home", path: "/", group: "Workspace" },
  { label: "Dashboard", path: "/dashboard", group: "Workspace" },
  { label: "Research Memory", path: "/research", group: "Workspace" },
  { label: "Evidence Review", path: "/annotation", group: "Research" },
  { label: "Knowledge Graph", path: "/graph", group: "Research" },
  { label: "Experiments", path: "/experiments", group: "Experiments" },
  { label: "Model Registry", path: "/models", group: "Experiments" },
  { label: "Datasets", path: "/datasets", group: "Experiments" },
  { label: "Sandbox & Settings", path: "/settings", group: "System" },
];

export function CommandPalette({ open, onClose }: { open: boolean; onClose: () => void }) {
  const [query, setQuery] = useState("");
  const navigate = useNavigate();

  useEffect(() => {
    if (open) setQuery("");
  }, [open]);

  if (!open) return null;
  const filtered = COMMANDS.filter((c) =>
    `${c.label} ${c.group}`.toLowerCase().includes(query.toLowerCase())
  );

  return (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center bg-black/50 pt-[12vh]"
      onClick={onClose}
    >
      <div
        className="w-[min(540px,92vw)] overflow-hidden rounded-xl border border-line bg-surface shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center gap-2 border-b border-line px-4 py-3">
          <Search className="h-4 w-4 text-muted" />
          <input
            autoFocus
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Jump to page or workflow…"
            className="w-full bg-transparent text-sm text-fg outline-none placeholder:text-muted"
          />
          <kbd className="rounded bg-surface-2 px-1.5 py-0.5 font-mono text-[10px] text-muted">
            ESC
          </kbd>
        </div>
        <div className="max-h-72 overflow-y-auto p-1.5">
          {filtered.map((item) => (
            <button
              key={item.path}
              onClick={() => {
                navigate(item.path);
                onClose();
              }}
              className="flex w-full items-center justify-between rounded-lg px-3 py-2 text-left text-sm text-fg hover:bg-surface-2"
            >
              <span>{item.label}</span>
              <span className="text-[11px] text-muted">{item.group}</span>
            </button>
          ))}
        </div>
      </div>
    </div>
  );
}
