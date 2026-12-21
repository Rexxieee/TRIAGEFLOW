"use client";

import { Suspense, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import {
  AlertTriangle,
  Filter,
  Inbox,
  Loader2,
  Zap,
} from "lucide-react";
import { useOps } from "@/components/OpsContext";
import {
  CategoryBadge,
  CompactConfidenceMeter,
  PriorityBadge,
  SourceBadge,
  StatusBadge,
} from "@/components/ui/Badges";
import { api, getErrorMessage } from "@/lib/api";
import {
  formatRelativeTime,
  isActiveTicketStatus,
  shortId,
} from "@/lib/format";
import type {
  TicketCategory,
  TicketOut,
  TicketPriority,
  TicketStatus,
} from "@/types/triage";

type StatusTabValue = "all" | TicketStatus;

const STATUS_TABS: { value: StatusTabValue; label: string }[] = [
  { value: "all", label: "All" },
  { value: "escalated", label: "Escalated" },
  { value: "auto_resolved", label: "Auto-Resolved" },
  { value: "pending", label: "Pending" },
  { value: "closed", label: "Closed" },
];

const CATEGORIES: { value: "" | TicketCategory; label: string }[] = [
  { value: "", label: "All Categories" },
  { value: "access", label: "Access" },
  { value: "network", label: "Network" },
  { value: "billing", label: "Billing" },
  { value: "bug", label: "Bug" },
  { value: "general", label: "General" },
];

const PRIORITIES: { value: "" | TicketPriority; label: string }[] = [
  { value: "", label: "All Priorities" },
  { value: "critical", label: "Critical" },
  { value: "high", label: "High" },
  { value: "medium", label: "Medium" },
  { value: "low", label: "Low" },
];

function parseInitialStatus(raw: string | null): StatusTabValue {
  if (
    raw === "escalated" ||
    raw === "auto_resolved" ||
    raw === "pending" ||
    raw === "processing" ||
    raw === "closed"
  ) {
    return raw;
  }
  return "all";
}

function TicketQueueContent() {
  const searchParams = useSearchParams();
  const { openTicketDrawer, openSimulator, refreshTick } = useOps();

  const [statusFilter, setStatusFilter] = useState<StatusTabValue>(() =>
    parseInitialStatus(searchParams.get("status"))
  );
  const [categoryFilter, setCategoryFilter] = useState<"" | TicketCategory>("");
  const [priorityFilter, setPriorityFilter] = useState<"" | TicketPriority>("");
  const [tickets, setTickets] = useState<TicketOut[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Auto-poll every 2.5s whenever any ticket is pending or processing.
  const hasActiveTickets = tickets.some((ticket) =>
    isActiveTicketStatus(ticket.status)
  );

  useEffect(() => {
    let active = true;
    const run = async (silent: boolean) => {
      try {
        const data = await api.listTickets({
          status: statusFilter === "all" ? undefined : statusFilter,
          category: categoryFilter || undefined,
          priority: priorityFilter || undefined,
          limit: 100,
        });
        if (!active) return;
        setTickets(data);
        setError(null);
      } catch (err) {
        if (active && !silent) {
          setError(getErrorMessage(err));
        }
      } finally {
        if (active) {
          setLoading(false);
        }
      }
    };

    void run(false);

    if (!hasActiveTickets) {
      return () => {
        active = false;
      };
    }

    const timer = window.setInterval(() => {
      void run(true);
    }, 2500);

    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, [statusFilter, categoryFilter, priorityFilter, refreshTick, hasActiveTickets]);

  return (
    <div className="space-y-5">
      {/* Filter Toolbar */}
      <div className="flex flex-col gap-3 rounded-xl border border-zinc-800 bg-[#111114] p-3.5 lg:flex-row lg:items-center lg:justify-between">
        {/* Status Tabs */}
        <div className="flex flex-wrap items-center gap-1.5">
          {STATUS_TABS.map((tab) => {
            const active = statusFilter === tab.value;
            return (
              <button
                key={tab.value}
                type="button"
                onClick={() => {
                  setLoading(true);
                  setStatusFilter(tab.value);
                }}
                className={`rounded-md px-3 py-1.5 text-xs font-medium transition ${
                  active
                    ? "bg-zinc-100 text-zinc-950"
                    : "text-zinc-400 hover:bg-zinc-800/80 hover:text-zinc-200"
                }`}
              >
                {tab.label}
              </button>
            );
          })}
        </div>

        {/* Category & Priority Dropdowns + Live Indicator */}
        <div className="flex flex-wrap items-center gap-2">
          {hasActiveTickets && (
            <span className="inline-flex items-center gap-1.5 rounded-md border border-blue-500/30 bg-blue-500/10 px-2.5 py-1.5 font-mono text-[11px] text-blue-300">
              <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-blue-400" />
              Polling 2.5s
            </span>
          )}

          <div className="flex items-center gap-1.5 text-xs text-zinc-500">
            <Filter className="h-3.5 w-3.5" />
          </div>

          <select
            aria-label="Filter by category"
            value={categoryFilter}
            onChange={(e) => {
              setLoading(true);
              setCategoryFilter(e.target.value as "" | TicketCategory);
            }}
            className="rounded-md border border-zinc-800 bg-[#09090b] px-2.5 py-1.5 text-xs text-zinc-200 focus:border-zinc-600 focus:outline-none"
          >
            {CATEGORIES.map((opt) => (
              <option key={opt.label} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>

          <select
            aria-label="Filter by priority"
            value={priorityFilter}
            onChange={(e) => {
              setLoading(true);
              setPriorityFilter(e.target.value as "" | TicketPriority);
            }}
            className="rounded-md border border-zinc-800 bg-[#09090b] px-2.5 py-1.5 text-xs text-zinc-200 focus:border-zinc-600 focus:outline-none"
          >
            {PRIORITIES.map((opt) => (
              <option key={opt.label} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>
        </div>
      </div>

      {/* Error State */}
      {error && (
        <div className="flex items-start gap-3 rounded-lg border border-rose-500/35 bg-rose-500/10 px-4 py-3 text-sm text-rose-200">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" />
          <div>
            <p className="font-medium">Failed to load ticket queue</p>
            <p className="mt-0.5 text-xs text-rose-300/80">{error}</p>
          </div>
        </div>
      )}

      {/* Tickets Table */}
      <div className="overflow-hidden rounded-xl border border-zinc-800 bg-[#111114]">
        <div className="flex items-center justify-between border-b border-zinc-800 px-5 py-3">
          <span className="text-xs font-medium text-zinc-400">
            Showing{" "}
            <span className="font-mono text-zinc-200">{tickets.length}</span>{" "}
            ticket{tickets.length === 1 ? "" : "s"}
          </span>
          <span className="text-xs text-zinc-500">
            Click any ticket to inspect execution trace & approve escalations
          </span>
        </div>

        {loading && tickets.length === 0 ? (
          <div className="flex items-center justify-center gap-2 py-16 text-xs text-zinc-400">
            <Loader2 className="h-4 w-4 animate-spin" />
            <span>Loading ticket queue...</span>
          </div>
        ) : tickets.length === 0 ? (
          <div className="flex flex-col items-center justify-center gap-3 py-16 text-center">
            <div className="flex h-10 w-10 items-center justify-center rounded-lg border border-zinc-800 bg-zinc-900 text-zinc-500">
              <Inbox className="h-5 w-5" />
            </div>
            <div>
              <p className="text-sm font-medium text-zinc-200">
                No matching tickets
              </p>
              <p className="mt-0.5 text-xs text-zinc-500">
                Adjust filters or simulate a new support ticket to test the pipeline.
              </p>
            </div>
            <button
              type="button"
              onClick={openSimulator}
              className="inline-flex items-center gap-1.5 rounded-md bg-emerald-500 px-3.5 py-1.5 text-xs font-semibold text-zinc-950 transition hover:bg-emerald-400"
            >
              <Zap className="h-3.5 w-3.5" />
              <span>Simulate Ticket</span>
            </button>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-zinc-800/80 bg-zinc-950/50 text-[11px] uppercase tracking-wider text-zinc-500">
                <tr>
                  <th className="px-5 py-2.5 font-medium">Ticket & Subject</th>
                  <th className="px-4 py-2.5 font-medium">Source</th>
                  <th className="px-4 py-2.5 font-medium">Category</th>
                  <th className="px-4 py-2.5 font-medium">Priority</th>
                  <th className="px-4 py-2.5 font-medium">Confidence</th>
                  <th className="px-4 py-2.5 font-medium">Status</th>
                  <th className="px-5 py-2.5 text-right font-medium">Updated</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-zinc-800/70">
                {tickets.map((ticket) => (
                  <tr
                    key={ticket.id}
                    onClick={() => openTicketDrawer(ticket.id)}
                    className="cursor-pointer transition hover:bg-zinc-900/70"
                  >
                    <td className="max-w-md px-5 py-3">
                      <p className="truncate font-medium text-zinc-100">
                        {ticket.subject}
                      </p>
                      <div className="mt-0.5 flex flex-wrap items-center gap-2 font-mono text-[11px] text-zinc-500">
                        <span>#{shortId(ticket.id)}</span>
                        {ticket.requester_email && (
                          <span>· {ticket.requester_email}</span>
                        )}
                        {ticket.escalation_reason && (
                          <span className="max-w-xs truncate font-sans text-amber-400/90">
                            · {ticket.escalation_reason}
                          </span>
                        )}
                      </div>
                    </td>
                    <td className="px-4 py-3">
                      <SourceBadge source={ticket.source} />
                    </td>
                    <td className="px-4 py-3">
                      <CategoryBadge category={ticket.category} />
                    </td>
                    <td className="px-4 py-3">
                      <PriorityBadge priority={ticket.priority} />
                    </td>
                    <td className="px-4 py-3">
                      <CompactConfidenceMeter confidence={ticket.confidence} />
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge status={ticket.status} />
                    </td>
                    <td className="px-5 py-3 text-right font-mono text-xs whitespace-nowrap text-zinc-500">
                      {formatRelativeTime(ticket.updated_at)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}

export default function TicketsPage() {
  return (
    <Suspense
      fallback={
        <div className="flex items-center justify-center gap-2 py-20 text-xs text-zinc-400">
          <Loader2 className="h-4 w-4 animate-spin" />
          <span>Loading ticket queue...</span>
        </div>
      }
    >
      <TicketQueueContent />
    </Suspense>
  );
}
