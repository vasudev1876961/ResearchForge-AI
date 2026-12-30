import { useEffect, useState, type ReactNode } from "react";
import { NavLink, useLocation } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  BarChart3,
  Box,
  CheckCircle2,
  Database,
  FlaskConical,
  Home,
  Menu,
  Moon,
  Network,
  PanelLeftClose,
  Search,
  Settings,
  Sparkles,
  Sun,
} from "lucide-react";
import clsx from "clsx";
import { api } from "../../services/api";
import { useTheme } from "./ThemeProvider";
import { CommandPalette } from "./CommandPalette";
import { StatusBadge } from "../ui/StatusBadge";

const NAV_GROUPS = [
  {
    label: "Workspace",
    items: [
      { to: "/", label: "Home", icon: Home },
      { to: "/dashboard", label: "Dashboard", icon: BarChart3 },
      { to: "/research", label: "Research Memory", icon: Sparkles },
    ],
  },
  {
    label: "Research",
    items: [
      { to: "/annotation", label: "Evidence Review", icon: CheckCircle2 },
      { to: "/graph", label: "Knowledge Graph", icon: Network },
    ],
  },
  {
    label: "Experiments",
    items: [
      { to: "/experiments", label: "Experiments", icon: FlaskConical },
      { to: "/models", label: "Model Registry", icon: Box },
      { to: "/datasets", label: "Datasets", icon: Database },
    ],
  },
  {
    label: "System",
    items: [{ to: "/settings", label: "Sandbox & Settings", icon: Settings }],
  },
];

const TITLES: Record<string, string> = {
  "/": "Home",
  "/dashboard": "Dashboard",
  "/research": "Research Memory",
  "/experiments": "Experiments",
  "/models": "Model Registry",
  "/annotation": "Evidence Review",
  "/datasets": "Datasets",
  "/graph": "Knowledge Graph",
  "/settings": "Sandbox & Settings",
};

export function AppShell({
  children,
  focusMode = false,
}: {
  children: ReactNode;
  focusMode?: boolean;
}) {
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [paletteOpen, setPaletteOpen] = useState(false);
  const { theme, toggle } = useTheme();
  const loc = useLocation();
  const sb = useQuery({ queryKey: ["sandbox"], queryFn: api.sandbox, staleTime: 60_000 });

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setPaletteOpen((v) => !v);
      } else if (e.key === "Escape") {
        setPaletteOpen(false);
        setMobileOpen(false);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  if (focusMode) {
    return <div className="h-screen overflow-y-auto bg-bg">{children}</div>;
  }

  return (
    <div className="flex h-screen overflow-hidden bg-bg text-fg">
      {/* Desktop Sidebar */}
      <aside
        className={clsx(
          "hidden shrink-0 flex-col border-r border-line bg-[var(--sidebar)] transition-all duration-150 md:flex",
          collapsed ? "w-16" : "w-60"
        )}
      >
        <div className="flex h-12 items-center gap-2.5 border-b border-line px-4">
          <svg
            width="20"
            height="20"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
            className="shrink-0 text-accent"
          >
            <path d="M12 2L3 7v10l9 5 9-5V7l-9-5z" />
            <path d="M12 22V12" />
            <path d="M21 7l-9 5-9-5" />
          </svg>
          {!collapsed && (
            <span className="truncate text-[13.5px] font-bold tracking-tight">
              ResearchForge AI
            </span>
          )}
        </div>
        <nav className="flex-1 overflow-y-auto p-2">
          {NAV_GROUPS.map((g) => (
            <div key={g.label} className="mb-3">
              {!collapsed && (
                <div className="px-2.5 pb-1 text-[10px] font-semibold uppercase tracking-wider text-muted">
                  {g.label}
                </div>
              )}
              {g.items.map(({ to, label, icon: Icon }) => (
                <NavLink
                  key={to}
                  to={to}
                  end={to === "/"}
                  title={collapsed ? label : undefined}
                  className={({ isActive }) =>
                    clsx(
                      "mb-0.5 flex items-center gap-2.5 rounded-lg px-2.5 py-1.5 text-[13px] font-medium transition-colors",
                      isActive
                        ? "bg-[var(--accent-soft)] text-accent"
                        : "text-muted hover:bg-surface-2 hover:text-fg"
                    )
                  }
                >
                  <Icon className="h-4 w-4 shrink-0" />
                  {!collapsed && <span className="truncate">{label}</span>}
                </NavLink>
              ))}
            </div>
          ))}
        </nav>
        <div className="flex items-center gap-2 border-t border-line px-3.5 py-2.5 text-xs text-muted">
          <span
            className={clsx(
              "h-2 w-2 shrink-0 rounded-full",
              sb.data?.ready ? "bg-[var(--ok)]" : "bg-[var(--warn)]"
            )}
          />
          {!collapsed && (
            <span className="truncate">
              {sb.data?.ready ? "Docker sandbox ready" : "Sandbox offline"}
            </span>
          )}
        </div>
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-40 flex bg-black/50 md:hidden" onClick={() => setMobileOpen(false)}>
          <aside className="flex w-60 flex-col bg-surface p-3" onClick={(e) => e.stopPropagation()}>
            <div className="mb-3 font-bold text-sm px-2">ResearchForge AI</div>
            {NAV_GROUPS.flatMap((g) => g.items).map(({ to, label, icon: Icon }) => (
              <NavLink
                key={to}
                to={to}
                end={to === "/"}
                onClick={() => setMobileOpen(false)}
                className="flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-sm text-fg hover:bg-surface-2"
              >
                <Icon className="h-4 w-4" />
                {label}
              </NavLink>
            ))}
          </aside>
        </div>
      )}

      {/* Main Column */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-12 shrink-0 items-center justify-between border-b border-line bg-surface px-4">
          <div className="flex items-center gap-2.5">
            <button
              aria-label="Toggle mobile menu"
              onClick={() => setMobileOpen(true)}
              className="rounded-md p-1.5 text-muted hover:bg-surface-2 hover:text-fg md:hidden"
            >
              <Menu className="h-4 w-4" />
            </button>
            <button
              aria-label="Toggle sidebar"
              onClick={() => setCollapsed((v) => !v)}
              className="hidden rounded-md p-1.5 text-muted hover:bg-surface-2 hover:text-fg md:inline-flex"
            >
              <PanelLeftClose className="h-4 w-4" />
            </button>
            <span className="text-[13.5px] font-semibold">{TITLES[loc.pathname] ?? "Workspace"}</span>
          </div>
          <div className="flex items-center gap-2">
            <StatusBadge tone="neutral">
              <span className="mr-1.5 h-1.5 w-1.5 rounded-full bg-[var(--ok)]" />
              Local Workspace
            </StatusBadge>
            <button
              onClick={() => setPaletteOpen(true)}
              className="hidden items-center gap-2 rounded-lg border border-line bg-surface-2 px-2.5 py-1 text-xs text-muted hover:border-accent sm:inline-flex"
            >
              <Search className="h-3.5 w-3.5" />
              <span>Search…</span>
              <kbd className="font-mono text-[10px]">Ctrl+K</kbd>
            </button>
            <button
              aria-label="Toggle theme"
              onClick={toggle}
              className="rounded-lg border border-line bg-surface-2 p-1.5 text-muted hover:border-accent hover:text-fg"
            >
              {theme === "dark" ? <Sun className="h-3.5 w-3.5" /> : <Moon className="h-3.5 w-3.5" />}
            </button>
          </div>
        </header>
        <main className="flex-1 overflow-y-auto p-5">{children}</main>
      </div>
      <CommandPalette open={paletteOpen} onClose={() => setPaletteOpen(false)} />
    </div>
  );
}
