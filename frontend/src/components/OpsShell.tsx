"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState, type ReactNode } from "react";
import {
  Activity,
  BookOpen,
  Inbox,
  LayoutDashboard,
  Menu,
  PanelLeftClose,
  PanelLeftOpen,
  Plus,
  RefreshCw,
  Webhook,
  Workflow,
  X,
} from "lucide-react";
import { useOps } from "@/components/OpsContext";
import { SimulateTicketModal } from "@/components/SimulateTicketModal";
import { TicketDetailDrawer } from "@/components/TicketDetailDrawer";
import { ToastViewport } from "@/components/ToastViewport";

interface NavItem {
  href: string;
  label: string;
  subtitle: string;
  icon: typeof LayoutDashboard;
}

const NAV_ITEMS: NavItem[] = [
  {
    href: "/",
    label: "Overview",
    subtitle: "Real-time AI triage KPIs & live queue telemetry",
    icon: LayoutDashboard,
  },
  {
    href: "/tickets",
    label: "Ticket Queue",
    subtitle: "Filter, inspect workflow traces, and approve escalations",
    icon: Inbox,
  },
  {
    href: "/knowledge",
    label: "Knowledge Base",
    subtitle: "Ingest IT SOPs and benchmark pgvector similarity search",
    icon: BookOpen,
  },
  {
    href: "/logs",
    label: "Webhooks & Logs",
    subtitle: "Audit outbound webhook/SMTP deliveries and replay failures",
    icon: Webhook,
  },
];

export function OpsShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const { healthStatus, openSimulator, triggerRefresh } = useOps();
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [spinning, setSpinning] = useState(false);

  const activeNav =
    NAV_ITEMS.find((item) =>
      item.href === "/" ? pathname === "/" : pathname.startsWith(item.href)
    ) || NAV_ITEMS[0];

  const handleRefresh = () => {
    setSpinning(true);
    triggerRefresh();
    window.setTimeout(() => setSpinning(false), 550);
  };

  const healthPill =
    healthStatus === "online"
      ? {
          label: "API Online",
          dot: "bg-emerald-400",
          badge: "border-emerald-500/25 bg-emerald-500/10 text-emerald-300",
        }
      : healthStatus === "offline"
        ? {
            label: "API Offline",
            dot: "bg-rose-400",
            badge: "border-rose-500/30 bg-rose-500/10 text-rose-300",
          }
        : {
            label: "Checking API",
            dot: "bg-zinc-400 animate-pulse",
            badge: "border-zinc-800 bg-zinc-900 text-zinc-400",
          };

  return (
    <div className="flex min-h-screen bg-[#09090b] text-zinc-100">
      {/* Mobile Sidebar Backdrop */}
      {mobileOpen && (
        <div
          className="fixed inset-0 z-30 bg-black/70 backdrop-blur-[2px] lg:hidden"
          onClick={() => setMobileOpen(false)}
          aria-hidden="true"
        />
      )}

      {/* Left Sidebar */}
      <aside
        className={`fixed inset-y-0 left-0 z-40 flex flex-col border-r border-zinc-800/90 bg-[#0b0b0e] transition-all duration-200 lg:sticky lg:top-0 lg:h-screen ${
          collapsed ? "lg:w-[68px]" : "lg:w-64"
        } ${mobileOpen ? "w-64 translate-x-0" : "-translate-x-full lg:translate-x-0"}`}
      >
        {/* Brand Header */}
        <div className="flex h-14 items-center justify-between border-b border-zinc-800/90 px-3.5">
          <Link
            href="/"
            className="flex min-w-0 items-center gap-2.5"
            onClick={() => setMobileOpen(false)}
          >
            <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-emerald-500/30 bg-emerald-500/15 text-emerald-400">
              <Workflow className="h-4 w-4" />
            </span>
            {!collapsed && (
              <div className="min-w-0">
                <p className="truncate text-sm font-semibold tracking-tight text-zinc-100">
                  TriageFlow
                </p>
                <p className="truncate font-mono text-[10px] uppercase tracking-widest text-zinc-500">
                  Ops Console
                </p>
              </div>
            )}
          </Link>

          <button
            type="button"
            onClick={() => setCollapsed((prev) => !prev)}
            title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            className="hidden rounded-md p-1.5 text-zinc-500 transition hover:bg-zinc-800/80 hover:text-zinc-200 lg:inline-flex"
          >
            {collapsed ? (
              <PanelLeftOpen className="h-4 w-4" />
            ) : (
              <PanelLeftClose className="h-4 w-4" />
            )}
          </button>

          <button
            type="button"
            onClick={() => setMobileOpen(false)}
            aria-label="Close navigation menu"
            className="rounded-md p-1.5 text-zinc-400 hover:bg-zinc-800 lg:hidden"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Navigation Links */}
        <nav className="flex-1 space-y-1 p-2.5">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active =
              item.href === "/"
                ? pathname === "/"
                : pathname.startsWith(item.href);

            return (
              <Link
                key={item.href}
                href={item.href}
                title={collapsed ? item.label : undefined}
                onClick={() => setMobileOpen(false)}
                className={`flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-medium transition ${
                  active
                    ? "border border-zinc-800 bg-zinc-900 text-zinc-100 shadow-xs"
                    : "border border-transparent text-zinc-400 hover:bg-zinc-900/60 hover:text-zinc-200"
                } ${collapsed ? "lg:justify-center lg:px-0" : ""}`}
              >
                <Icon
                  className={`h-4 w-4 shrink-0 ${
                    active ? "text-emerald-400" : "text-zinc-500"
                  }`}
                />
                {!collapsed && <span className="truncate">{item.label}</span>}
              </Link>
            );
          })}
        </nav>

        {/* Bottom Health Indicator Pill */}
        <div className="border-t border-zinc-800/90 p-3">
          <div
            title={`Backend status: ${healthPill.label}`}
            className={`flex items-center gap-2 rounded-lg border px-2.5 py-2 text-xs font-medium ${healthPill.badge} ${
              collapsed ? "lg:justify-center lg:px-0" : "justify-between"
            }`}
          >
            <div className="flex items-center gap-2">
              <span className={`h-2 w-2 shrink-0 rounded-full ${healthPill.dot}`} />
              {!collapsed && <span>{healthPill.label}</span>}
            </div>
            {!collapsed && (
              <Activity className="h-3.5 w-3.5 opacity-70" aria-hidden="true" />
            )}
          </div>
        </div>
      </aside>

      {/* Main Content Column */}
      <div className="flex min-w-0 flex-1 flex-col">
        {/* Sticky Top Header Bar */}
        <header className="sticky top-0 z-20 flex h-14 items-center justify-between gap-4 border-b border-zinc-800/90 bg-[#09090b]/90 px-4 backdrop-blur md:px-6">
          <div className="flex min-w-0 items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              aria-label="Open navigation menu"
              className="rounded-md border border-zinc-800 bg-zinc-900 p-1.5 text-zinc-300 hover:border-zinc-700 lg:hidden"
            >
              <Menu className="h-4 w-4" />
            </button>
            <div className="min-w-0">
              <h1 className="truncate text-sm font-semibold text-zinc-100 md:text-base">
                {activeNav.label}
              </h1>
              <p className="hidden truncate text-xs text-zinc-500 sm:block">
                {activeNav.subtitle}
              </p>
            </div>
          </div>

          <div className="flex shrink-0 items-center gap-2">
            <button
              type="button"
              onClick={handleRefresh}
              className="inline-flex items-center gap-1.5 rounded-md border border-zinc-800 bg-zinc-900/90 px-3 py-1.5 text-xs font-medium text-zinc-300 transition hover:border-zinc-700 hover:bg-zinc-800 hover:text-zinc-100"
            >
              <RefreshCw
                className={`h-3.5 w-3.5 ${spinning ? "animate-spin text-emerald-400" : ""}`}
              />
              <span className="hidden sm:inline">Refresh</span>
            </button>

            <button
              type="button"
              onClick={openSimulator}
              className="inline-flex items-center gap-1.5 rounded-md bg-emerald-500 px-3.5 py-1.5 text-xs font-semibold text-zinc-950 shadow-xs transition hover:bg-emerald-400"
            >
              <Plus className="h-3.5 w-3.5 stroke-[2.5]" />
              <span>Simulate Ticket</span>
            </button>
          </div>
        </header>

        {/* Page Main Content */}
        <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-6 md:px-6">
          {children}
        </main>
      </div>

      {/* Global Overlays */}
      <TicketDetailDrawer />
      <SimulateTicketModal />
      <ToastViewport />
    </div>
  );
}
