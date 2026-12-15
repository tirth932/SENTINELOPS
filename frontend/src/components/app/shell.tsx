"use client";

import { Command } from "cmdk";
import { useQuery } from "@tanstack/react-query";
import {
  Activity,
  Bell,
  Brain,
  Files,
  FlaskConical,
  LayoutDashboard,
  LogOut,
  Menu as MenuIcon,
  Network,
  Plus,
  Search,
  Settings,
  Siren,
  PanelLeft,
} from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState, useSyncExternalStore } from "react";
import { motion, useReducedMotion } from "framer-motion";
import { TourCard, useTour } from "@/components/app/tour";
import { Button, Menu, MenuItem, ThemeToggle } from "@/components/ui";
import { markAlertsRead, useAlertFeed } from "@/lib/alerts";
import { api, ApiError } from "@/lib/api";
import type { Dashboard, User } from "@/lib/types";
import { cn } from "@/lib/utils";

const bannerListeners = new Set<() => void>();
let bannerOff = false;

function subscribeBanner(listener: () => void) {
  bannerListeners.add(listener);
  queueMicrotask(() => {
    try {
      if (!bannerOff && window.sessionStorage.getItem("sentinelops.sim-banner") === "off") {
        bannerOff = true;
        listener();
      }
    } catch {
      /* ignore */
    }
  });
  return () => bannerListeners.delete(listener);
}

function bannerVisible() {
  return !bannerOff;
}

function dismissBanner() {
  bannerOff = true;
  try {
    window.sessionStorage.setItem("sentinelops.sim-banner", "off");
  } catch {
    /* ignore */
  }
  bannerListeners.forEach((listener) => listener());
}

export function useSimBanner() {
  const visible = useSyncExternalStore(subscribeBanner, bannerVisible, () => true);
  return { visible, dismiss: dismissBanner };
}

const groups = [
  {
    label: "Work",
    items: [
      { href: "/dashboard", label: "Command Center", icon: LayoutDashboard },
      { href: "/incidents", label: "Investigations", icon: Siren },
      { href: "/activity", label: "Agent Activity", icon: Activity },
    ],
  },
  {
    label: "Knowledge",
    items: [
      { href: "/evidence", label: "Evidence Library", icon: Files },
      { href: "/memory", label: "Memory and Knowledge", icon: Brain },
      { href: "/services", label: "Services and Connections", icon: Network },
    ],
  },
  {
    label: "System",
    items: [
      { href: "/evaluations", label: "Evaluation Lab", icon: FlaskConical },
      { href: "/settings", label: "Settings", icon: Settings },
    ],
  },
];

const links = groups.flatMap((group) => group.items);

const crumbs: Record<string, string> = {
  "/dashboard": "Command Center",
  "/incidents": "Investigations",
  "/investigations/new": "New investigation",
  "/services": "Services and Connections",
  "/evidence": "Evidence Library",
  "/activity": "Agent Activity",
  "/memory": "Memory and Knowledge",
  "/evaluations": "Evaluation Lab",
  "/settings": "Settings",
};

export function Shell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [collapsed, setCollapsed] = useState(false);
  const [notesOpen, setNotesOpen] = useState(false);
  const [palette, setPalette] = useState(false);
  const [query, setQuery] = useState("");
  const [offline, setOffline] = useState(false);
  const reduced = useReducedMotion();
  const tour = useTour();
  const alerts = useAlertFeed();
  const unread = alerts.filter((item) => !item.read).length;
  const me = useQuery({
    queryKey: ["me"],
    queryFn: () => api<{ user: User }>("/auth/me"),
  });
  const profile = useQuery({
    queryKey: ["settings"],
    queryFn: () => api<{ user: User }>("/settings"),
    enabled: me.isFetched && !me.data?.user,
  });
  const desk = useQuery({
    queryKey: ["dashboard"],
    queryFn: () => api<Dashboard>("/dashboard"),
    retry: false,
  });

  useEffect(() => {
    if (me.isError && me.error instanceof ApiError && me.error.status === 401) {
      router.replace("/login");
    }
  }, [me.isError, me.error, router]);

  useEffect(() => {
    function onStream(event: Event) {
      const detail = (event as CustomEvent<string>).detail;
      setOffline(detail === "reconnecting");
    }
    window.addEventListener("sentinelops-stream", onStream);
    return () => window.removeEventListener("sentinelops-stream", onStream);
  }, []);

  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setPalette(true);
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  async function logout() {
    await api("/auth/logout", { method: "POST" });
    router.push("/");
    router.refresh();
  }

  function go(href: string) {
    setPalette(false);
    setOpen(false);
    router.push(href);
  }

  const crumb = pathname.startsWith("/incidents/") ? "Incident" : crumbs[pathname] ?? "Console";
  const user = me.data?.user ?? profile.data?.user;
  const openCount = desk.data?.counts.open ?? 0;
  const approvalCount = desk.data?.counts.pending_approvals ?? 0;
  const incidentQuery = query.trim();
  const initials = (user?.name || user?.email || "S")
    .split(" ")
    .map((part) => part[0])
    .join("")
    .slice(0, 2)
    .toUpperCase();

  const nav = (
    <nav className="flex flex-1 flex-col gap-4 overflow-y-auto" aria-label="Primary">
      <Button asChild className="mb-1">
        <Link href="/investigations/new" onClick={() => setOpen(false)}>
          <Plus size={16} />
          <span className={collapsed ? "lg:sr-only" : ""}>New investigation</span>
        </Link>
      </Button>
      {groups.map((group) => (
        <div key={group.label}>
          <p className={cn("mb-1 px-3 text-[10px] font-semibold uppercase tracking-[0.16em] text-muted", collapsed && "lg:sr-only")}>{group.label}</p>
          <div className="flex flex-col gap-1">
            {group.items.map((link) => {
              const active = pathname === link.href || (link.href !== "/dashboard" && pathname.startsWith(`${link.href}/`));
              const Icon = link.icon;
              const badge = link.href === "/incidents" ? openCount : 0;
              const approval = link.href === "/incidents" ? approvalCount : 0;
              return (
                <Link
                  key={link.href}
                  href={link.href}
                  onClick={() => setOpen(false)}
                  title={link.label}
                  className={cn(
                    "relative flex items-center gap-3 rounded-xl px-3 py-2 text-sm focus-visible:outline focus-visible:outline-2 focus-visible:outline-[var(--ring)]",
                    active ? "bg-elevated text-text shadow-[inset_3px_0_0_var(--accent)]" : "text-muted hover:bg-elevated hover:text-text",
                  )}
                >
                  <Icon size={16} />
                  <span className={cn("min-w-0 flex-1 truncate", collapsed && "lg:sr-only")}>{link.label}</span>
                  {badge > 0 ? <span aria-hidden="true" className={cn("rounded-full bg-elevated px-1.5 text-[10px]", collapsed && "lg:sr-only")}>{badge}</span> : null}
                  {approval > 0 ? <span aria-hidden="true" className={cn("rounded-full bg-approval px-1.5 text-[10px] text-white", collapsed && "lg:sr-only")}>{approval}</span> : null}
                </Link>
              );
            })}
          </div>
        </div>
      ))}
    </nav>
  );

  return (
    <div className="min-h-screen text-text">
      <div className="flex min-h-screen">
        <aside className={cn("sticky top-0 hidden h-screen shrink-0 flex-col overflow-hidden border-r border-border bg-bg-secondary/80 p-3 backdrop-blur-xl lg:flex", collapsed ? "w-[76px]" : "w-72")}>
          <div className="mb-4 flex items-center justify-between px-1">
            <Link href="/dashboard" className="flex items-center gap-2">
              <span className="grid h-8 w-8 place-items-center rounded-lg bg-[linear-gradient(135deg,var(--btn-from),var(--btn-to))] text-[10px] font-bold text-white">SO</span>
              <span className={cn("font-semibold tracking-tight", collapsed && "sr-only")}>SentinelOps</span>
            </Link>
          </div>
          {nav}
          <UserCard user={user} initials={initials} collapsed={collapsed} onLogout={() => void logout()} onHelp={tour.replay} onNavigate={go} />
        </aside>
        <div className="min-w-0 flex-1">
          <header className="relative sticky top-0 z-30 flex h-14 items-center gap-2 border-b border-border bg-bg/80 px-3 backdrop-blur-xl md:px-5">
            <button className="rounded-lg p-2 lg:hidden" aria-label="Open navigation" onClick={() => setOpen(true)}>
              <MenuIcon size={18} />
            </button>
            <button className="hidden rounded-lg p-2 text-muted hover:bg-elevated lg:inline-flex" aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"} onClick={() => setCollapsed((value) => !value)}>
              <PanelLeft size={18} />
            </button>
            <p className="hidden text-sm text-muted sm:block">
              <span>Console</span>
              <span className="px-1.5">/</span>
              <span className="text-text">{crumb}</span>
            </p>
            <button
              type="button"
              className="ml-auto hidden h-9 items-center gap-2 rounded-xl border border-border bg-card/70 px-3 text-sm text-muted focus-visible:outline focus-visible:outline-2 focus-visible:outline-[var(--ring)] md:inline-flex"
              onClick={() => setPalette(true)}
            >
              <Search size={14} />
              Search
              <kbd className="font-mono text-[10px]">⌘K</kbd>
            </button>
            <button type="button" className="ml-auto rounded-lg p-2 text-muted md:hidden" aria-label="Search" onClick={() => setPalette(true)}>
              <Search size={16} />
            </button>
            <span className="inline-flex items-center gap-1.5 rounded-full border border-border bg-card/70 px-2 py-1 text-[11px] text-muted">
              <span className="h-1.5 w-1.5 rounded-full bg-accent" />
              Simulated · sandbox
            </span>
            <button
              className="relative rounded-lg p-2 text-muted hover:bg-elevated hover:text-text focus-visible:outline focus-visible:outline-2 focus-visible:outline-[var(--ring)]"
              aria-label="Notifications"
              aria-expanded={notesOpen}
              onClick={() => {
                setNotesOpen((value) => !value);
                markAlertsRead();
              }}
            >
              <Bell size={18} />
              {unread > 0 ? (
                <span className="absolute right-1 top-1 grid h-4 min-w-4 place-items-center rounded-full bg-approval px-1 text-[10px] text-white">
                  {unread}
                </span>
              ) : null}
            </button>
            <UserMenu user={user} initials={initials} onLogout={() => void logout()} onHelp={tour.replay} onNavigate={go} compact />
            {notesOpen ? (
              <div className="absolute right-3 top-14 z-40 w-[min(360px,calc(100vw-1.5rem))] rounded-2xl border border-border bg-card p-3 shadow-xl" role="region" aria-label="Notifications">
                {alerts.length === 0 ? (
                  <p className="text-sm text-muted">No alerts yet. They appear when an investigation starts, needs approval, or finishes.</p>
                ) : (
                  <ul className="space-y-2">
                    {alerts.slice(0, 8).map((item) => (
                      <li key={item.id} className="text-sm">
                        <Link href={item.href || "/incidents"} className="hover:underline" onClick={() => setNotesOpen(false)}>
                          {item.title}
                        </Link>
                        <p className="text-muted">{item.body}</p>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            ) : null}
          </header>
          {offline ? (
            <div className="border-b border-warning/40 bg-warning/10 px-4 py-2 text-sm" role="status">
              Live updates dropped. Saved events stay on the page, and the stream will reconnect.
            </div>
          ) : null}
          <motion.main
            key={pathname}
            className="app-scroll mx-auto w-full max-w-[1280px] px-4 py-6 md:px-6"
            initial={reduced ? false : { opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.2, ease: "easeOut" }}
          >
            {children}
          </motion.main>
          <TourCard open={tour.open} step={tour.step} total={tour.total} text={tour.text} onClose={tour.close} onNext={() => tour.setStep((value) => value + 1)} />
        </div>
      </div>
      {open ? (
        <div className="fixed inset-0 z-40 lg:hidden">
          <button className="absolute inset-0 bg-black/70" aria-label="Close navigation" onClick={() => setOpen(false)} />
          <div className="absolute inset-x-0 bottom-0 max-h-[85vh] overflow-auto rounded-t-3xl border border-border bg-bg-secondary p-4">
            <div className="mx-auto mb-4 h-1 w-10 rounded-full bg-border" />
            <div className="mb-4 flex items-center gap-2 font-semibold">
              <span className="grid h-8 w-8 place-items-center rounded-lg bg-[linear-gradient(135deg,var(--btn-from),var(--btn-to))] text-[10px] text-white">SO</span>
              SentinelOps
            </div>
            {nav}
          </div>
        </div>
      ) : null}
      <Command.Dialog
        open={palette}
        onOpenChange={setPalette}
        label="Command menu"
        vimBindings={false}
        overlayClassName="fixed inset-0 z-50 bg-black/70"
        contentClassName="fixed left-1/2 top-[18%] z-50 w-[min(560px,calc(100vw-1.5rem))] -translate-x-1/2 overflow-hidden rounded-2xl border border-border bg-bg-secondary shadow-[0_30px_80px_rgba(0,0,0,0.45)]"
      >
        <Command.Input
          placeholder="Jump to a page or type an incident id"
          value={query}
          onValueChange={setQuery}
          className="h-12 w-full border-b border-border bg-transparent px-4 text-sm outline-none"
        />
        <Command.List className="max-h-80 overflow-auto p-2">
          <Command.Empty className="px-3 py-6 text-sm text-muted">No matching page.</Command.Empty>
          {/^inc[-\s]?\d+/i.test(incidentQuery) ? (
            <Command.Group heading="Investigation" className="text-xs uppercase tracking-wide text-muted">
              <Command.Item
                className="cursor-pointer rounded-xl px-3 py-2 text-sm normal-case text-text aria-selected:bg-elevated"
                onSelect={() => go(`/incidents?q=${encodeURIComponent(incidentQuery)}`)}
              >
                Open {incidentQuery}
              </Command.Item>
            </Command.Group>
          ) : null}
          <Command.Group heading="Navigate" className="text-xs uppercase tracking-wide text-muted">
            <Command.Item className="cursor-pointer rounded-xl px-3 py-2 text-sm normal-case text-text aria-selected:bg-elevated" onSelect={() => go("/investigations/new")}>
              New investigation
            </Command.Item>
            {links.map((link) => (
              <Command.Item key={link.href} className="cursor-pointer rounded-xl px-3 py-2 text-sm normal-case text-text aria-selected:bg-elevated" onSelect={() => go(link.href)}>
                {link.label}
              </Command.Item>
            ))}
          </Command.Group>
        </Command.List>
      </Command.Dialog>
    </div>
  );
}

function UserCard({
  user,
  initials,
  collapsed,
  onLogout,
  onHelp,
  onNavigate,
}: {
  user?: User;
  initials: string;
  collapsed: boolean;
  onLogout: () => void;
  onHelp: () => void;
  onNavigate: (href: string) => void;
}) {
  return (
    <div className="mt-3 rounded-2xl border border-border bg-card/70 p-2">
      <div className="flex items-center gap-2">
        <span className="grid h-8 w-8 shrink-0 place-items-center rounded-full bg-elevated text-[11px] font-semibold">{initials}</span>
        <div className={cn("min-w-0 flex-1", collapsed && "lg:hidden")}>
          <p className="truncate text-sm font-medium">{user?.name || "Operator"}</p>
          <p className="truncate text-[11px] text-muted" title={user?.organization}>
            {user?.organization || "Organization"}
          </p>
        </div>
        <UserMenu user={user} initials={initials} onLogout={onLogout} onHelp={onHelp} onNavigate={onNavigate} />
      </div>
    </div>
  );
}

function useMounted() {
  return useSyncExternalStore(
    () => () => {},
    () => true,
    () => false,
  );
}

function UserMenu({
  user,
  initials,
  onLogout,
  onHelp,
  onNavigate,
  compact = false,
}: {
  user?: User;
  initials: string;
  onLogout: () => void;
  onHelp: () => void;
  onNavigate: (href: string) => void;
  compact?: boolean;
}) {
  const mounted = useMounted();
  const trigger = (
    <button
      type="button"
      className="rounded-lg p-1.5 text-muted hover:bg-elevated hover:text-text focus-visible:outline focus-visible:outline-2 focus-visible:outline-[var(--ring)]"
      aria-label="Account menu"
    >
      {compact ? <span className="grid h-7 w-7 place-items-center rounded-full bg-elevated text-[11px] font-semibold text-text">{initials}</span> : <MenuGlyph />}
    </button>
  );
  if (!mounted) return trigger;
  return (
    <Menu trigger={trigger}>
      <div className="px-3 py-2">
        <p className="truncate text-sm font-medium">{user?.name || "Operator"}</p>
        <p className="truncate text-[11px] text-muted" title={user?.email}>
          {user?.email}
        </p>
      </div>
      <MenuItem onSelect={() => onNavigate("/settings")}>Profile</MenuItem>
      <MenuItem onSelect={() => onNavigate("/settings")}>Settings</MenuItem>
      <div className="px-2 py-1">
        <ThemeToggle />
      </div>
      <MenuItem onSelect={onHelp}>Help</MenuItem>
      <MenuItem onSelect={onLogout}>
        <span className="inline-flex items-center gap-2">
          <LogOut size={14} /> Log out
        </span>
      </MenuItem>
    </Menu>
  );
}

function MenuGlyph() {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden>
      <circle cx="3" cy="8" r="1.2" fill="currentColor" />
      <circle cx="8" cy="8" r="1.2" fill="currentColor" />
      <circle cx="13" cy="8" r="1.2" fill="currentColor" />
    </svg>
  );
}
