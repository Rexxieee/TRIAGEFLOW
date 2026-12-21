"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import {
  AlertTriangle,
  ArrowRight,
  BookOpen,
  CheckCircle2,
  Clock,
  Inbox,
  Loader2,
  ShieldAlert,
  Sparkles,
  Webhook,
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
  formatLatency,
  formatPercent,
  formatRelativeTime,
  isActiveTicketStatus,
  shortId,
} from "@/lib/format";
import type { DashboardMetricsOut, TicketOut } from "@/types/triage";

const CATEGORY_COLORS: Record<string, string> = {
  access: "bg-emerald-400",
  network: "bg-cyan-400",
  billing: "bg-amber-400",
  bug: "bg-rose-400",
  general: "bg-violet-400",
};

export default function OverviewPage() {
  const { openSimulator, openTicketDrawer, refreshTick } = useOps();
  const [metrics, setMetrics] = useState<DashboardMetricsOut | null>(null);
  const [recentTickets, setRecentTickets] = useState<TicketOut[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const hasActiveTickets = recentTickets.some((t) =>
    isActiveTicketStatus(t.status)
  );

  useEffect(() => {
    let active = true;
    const run = async (silent: boolean) => {
      try {
        const [metricsData, ticketsData] = await Promise.all([
          api.getMetrics(),
          api.listTickets({ limit: 8 }),
        ]);
        if (!active) return;
        setMetrics(metricsData);
        setRecentTickets(ticketsData);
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
  }, [refreshTick, hasActiveTickets]);

  const categoryEntries = Object.entries(metrics?.category_breakdown || {}).sort(
    (a, b) => b[1] - a[1]
  );
  const totalCategorized = categoryEntries.reduce((sum, [, count]) => sum + count, 0);

  return (
    <div className="space-y-6">
      {/* Offline / Error Banner */}
      {error && (
        <div className="flex items-start gap-3 rounded-lg border border-rose-500/35 bg-rose-500/10 px-4 py-3 text-sm text-rose-200">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" />
          <div>
            <p className="font-medium text-rose-200">Backend telemetry unavailable</p>
            <p className="mt-0.5 text-xs text-rose-300/80">{error}</p>
          </div>
        </div>
      )}

      {/* 4 KPI Stat Cards */}
      <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {/* 1. Total Tickets */}
        <div className="rounded-xl border border-zinc-800 bg-[#111114] p-5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium uppercase tracking-wider text-zinc-400">
              Total Tickets
            </span>
            <Inbox className="h-4 w-4 text-zinc-500" />
          </div>
          <p className="mt-3 font-mono text-3xl font-semibold tracking-tight text-zinc-100">
            {loading && !metrics ? "—" : metrics?.total_tickets ?? 0}
          </p>
          <p className="mt-2 font-mono text-xs text-zinc-500">
            {metrics ? (
              <>
                <span className="text-blue-400">{metrics.pending_count} pending</span>
                {" · "}
                <span className="text-zinc-400">{metrics.closed_count} closed</span>
              </>
            ) : (
              "Loading breakdown..."
            )}
          </p>
        </div>

        {/* 2. Auto-Resolution Rate */}
        <div className="rounded-xl border border-zinc-800 bg-[#111114] p-5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium uppercase tracking-wider text-zinc-400">
              Auto-Resolution Rate
            </span>
            <CheckCircle2 className="h-4 w-4 text-emerald-400" />
          </div>
          <p className="mt-3 font-mono text-3xl font-semibold tracking-tight text-emerald-400">
            {loading && !metrics
              ? "—"
              : formatPercent(metrics?.auto_resolution_rate ?? 0)}
          </p>
          <p className="mt-2 font-mono text-xs text-zinc-500">
            {metrics
              ? `${metrics.auto_resolved_count} auto-resolved via RAG`
              : "Loading auto-resolutions..."}
          </p>
        </div>

        {/* 3. Avg Triage Latency */}
        <div className="rounded-xl border border-zinc-800 bg-[#111114] p-5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium uppercase tracking-wider text-zinc-400">
              Avg Triage Latency
            </span>
            <Clock className="h-4 w-4 text-cyan-400" />
          </div>
          <p className="mt-3 font-mono text-3xl font-semibold tracking-tight text-zinc-100">
            {loading && !metrics
              ? "—"
              : formatLatency(metrics?.avg_triage_latency_ms ?? 0)}
          </p>
          <p className="mt-2 font-mono text-xs text-zinc-500">
            Gemini structured triage step avg
          </p>
        </div>

        {/* 4. Escalation Queue */}
        <div
          className={`rounded-xl border p-5 transition ${
            (metrics?.escalated_count ?? 0) > 0
              ? "border-amber-500/40 bg-amber-500/[0.06]"
              : "border-zinc-800 bg-[#111114]"
          }`}
        >
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium uppercase tracking-wider text-zinc-400">
              Escalation Queue
            </span>
            <ShieldAlert
              className={`h-4 w-4 ${
                (metrics?.escalated_count ?? 0) > 0
                  ? "text-amber-400"
                  : "text-zinc-500"
              }`}
            />
          </div>
          <p
            className={`mt-3 font-mono text-3xl font-semibold tracking-tight ${
              (metrics?.escalated_count ?? 0) > 0
                ? "text-amber-400"
                : "text-zinc-100"
            }`}
          >
            {loading && !metrics ? "—" : metrics?.escalated_count ?? 0}
          </p>
          <div className="mt-2 flex items-center justify-between text-xs">
            <span className="text-zinc-500">Needs human review</span>
            <Link
              href="/tickets?status=escalated"
              className="inline-flex items-center gap-1 font-medium text-amber-400 transition hover:text-amber-300"
            >
              <span>Review</span>
              <ArrowRight className="h-3 w-3" />
            </Link>
          </div>
        </div>
      </section>

      {/* Onboarding Empty State CTA */}
      {!loading && !error && metrics && metrics.total_tickets === 0 && (
        <section className="rounded-xl border border-zinc-800 bg-gradient-to-br from-[#111114] to-emerald-950/20 p-6">
          <div className="flex flex-col items-start justify-between gap-4 md:flex-row md:items-center">
            <div className="space-y-1.5">
              <div className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-0.5 text-xs font-medium text-emerald-300">
                <Sparkles className="h-3.5 w-3.5" />
                <span>Ready for Live Triage</span>
              </div>
              <h2 className="text-base font-semibold text-zinc-100">
                No tickets processed yet
              </h2>
              <p className="max-w-xl text-sm text-zinc-400">
                Ingest an IT Knowledge Base SOP first or launch one of the built-in
                Simulator presets to watch pgvector retrieval, Gemini structured triage,
                and the deterministic Policy Gate execute live.
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2.5">
              <Link
                href="/knowledge"
                className="inline-flex items-center gap-2 rounded-md border border-zinc-700 bg-zinc-900 px-3.5 py-2 text-xs font-medium text-zinc-200 transition hover:border-zinc-600 hover:bg-zinc-800"
              >
                <BookOpen className="h-3.5 w-3.5 text-zinc-400" />
                <span>Add Knowledge Base Docs</span>
              </Link>
              <button
                type="button"
                onClick={openSimulator}
                className="inline-flex items-center gap-2 rounded-md bg-emerald-500 px-4 py-2 text-xs font-semibold text-zinc-950 transition hover:bg-emerald-400"
              >
                <Zap className="h-3.5 w-3.5" />
                <span>Simulate Ticket</span>
              </button>
            </div>
          </div>
        </section>
      )}

      {/* Category Breakdown & Webhook Health */}
      <section className="grid gap-4 lg:grid-cols-3">
        {/* Category Breakdown */}
        <div className="rounded-xl border border-zinc-800 bg-[#111114] p-5 lg:col-span-2">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-sm font-semibold text-zinc-100">
                Category Breakdown
              </h2>
              <p className="text-xs text-zinc-500">
                Distribution of AI-classified tickets across support domains
              </p>
            </div>
            <span className="font-mono text-xs text-zinc-500">
              {totalCategorized} classified
            </span>
          </div>

          {categoryEntries.length === 0 ? (
            <div className="mt-6 rounded-lg border border-dashed border-zinc-800 py-8 text-center text-xs text-zinc-500">
              Categories will appear once tickets finish AI classification.
            </div>
          ) : (
            <div className="mt-4 space-y-3.5">
              {categoryEntries.map(([category, count]) => {
                const ratio = totalCategorized > 0 ? count / totalCategorized : 0;
                const barClass = CATEGORY_COLORS[category] || "bg-zinc-400";
                return (
                  <div key={category} className="space-y-1.5">
                    <div className="flex items-center justify-between text-xs">
                      <span className="font-medium capitalize text-zinc-200">
                        {category}
                      </span>
                      <span className="font-mono text-zinc-400">
                        {count} ({formatPercent(ratio, 0)})
                      </span>
                    </div>
                    <div className="h-2 w-full overflow-hidden rounded-full bg-zinc-800/90">
                      <div
                        className={`h-full rounded-full transition-all ${barClass}`}
                        style={{ width: `${Math.max(4, Math.round(ratio * 100))}%` }}
                      />
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>

        {/* Webhook Health Card */}
        <div className="flex flex-col justify-between rounded-xl border border-zinc-800 bg-[#111114] p-5">
          <div>
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold text-zinc-100">
                Webhook Health
              </h2>
              <Webhook className="h-4 w-4 text-cyan-400" />
            </div>
            <p className="mt-0.5 text-xs text-zinc-500">
              Outbound delivery reliability (up to 3x exponential backoff)
            </p>

            <div className="mt-5">
              <p className="font-mono text-3xl font-semibold text-zinc-100">
                {loading && !metrics
                  ? "—"
                  : formatPercent(metrics?.webhook_success_rate ?? 0)}
              </p>
              <div className="mt-3 h-2 w-full overflow-hidden rounded-full bg-zinc-800">
                <div
                  className={`h-full rounded-full transition-all ${
                    (metrics?.webhook_success_rate ?? 0) >= 0.9
                      ? "bg-emerald-400"
                      : (metrics?.webhook_success_rate ?? 0) >= 0.6
                        ? "bg-amber-400"
                        : "bg-cyan-400"
                  }`}
                  style={{
                    width: `${Math.round((metrics?.webhook_success_rate ?? 0) * 100)}%`,
                  }}
                />
              </div>
              <p className="mt-2 text-xs text-zinc-500">
                Percentage of outbound webhook dispatches marked delivered.
              </p>
            </div>
          </div>

          <Link
            href="/logs"
            className="mt-5 inline-flex items-center justify-between rounded-lg border border-zinc-800 bg-zinc-950/70 px-3 py-2 text-xs font-medium text-zinc-300 transition hover:border-zinc-700 hover:text-zinc-100"
          >
            <span>Inspect Delivery Logs & Replay</span>
            <ArrowRight className="h-3.5 w-3.5 text-zinc-500" />
          </Link>
        </div>
      </section>

      {/* Recent Triage Activity Table */}
      <section className="overflow-hidden rounded-xl border border-zinc-800 bg-[#111114]">
        <div className="flex items-center justify-between border-b border-zinc-800 px-5 py-3.5">
          <div className="flex items-center gap-2.5">
            <h2 className="text-sm font-semibold text-zinc-100">
              Recent Triage Activity
            </h2>
            {hasActiveTickets && (
              <span className="inline-flex items-center gap-1.5 rounded-full border border-blue-500/30 bg-blue-500/10 px-2 py-0.5 font-mono text-[11px] text-blue-300">
                <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-blue-400" />
                Live polling
              </span>
            )}
          </div>
          <Link
            href="/tickets"
            className="inline-flex items-center gap-1 text-xs font-medium text-zinc-400 transition hover:text-zinc-100"
          >
            <span>View all tickets</span>
            <ArrowRight className="h-3.5 w-3.5" />
          </Link>
        </div>

        {loading && recentTickets.length === 0 ? (
          <div className="flex items-center justify-center gap-2 py-12 text-xs text-zinc-400">
            <Loader2 className="h-4 w-4 animate-spin" />
            <span>Loading recent tickets...</span>
          </div>
        ) : recentTickets.length === 0 ? (
          <div className="py-12 text-center text-xs text-zinc-500">
            No triage activity yet. Click <span className="text-zinc-300">+ Simulate Ticket</span> to get started.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-zinc-800/80 bg-zinc-950/50 text-[11px] uppercase tracking-wider text-zinc-500">
                <tr>
                  <th className="px-5 py-2.5 font-medium">Ticket</th>
                  <th className="px-4 py-2.5 font-medium">Source</th>
                  <th className="px-4 py-2.5 font-medium">Category</th>
                  <th className="px-4 py-2.5 font-medium">Priority</th>
                  <th className="px-4 py-2.5 font-medium">Confidence</th>
                  <th className="px-4 py-2.5 font-medium">Status</th>
                  <th className="px-5 py-2.5 text-right font-medium">Created</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-zinc-800/70">
                {recentTickets.map((ticket) => (
                  <tr
                    key={ticket.id}
                    onClick={() => openTicketDrawer(ticket.id)}
                    className="cursor-pointer transition hover:bg-zinc-900/70"
                  >
                    <td className="max-w-xs px-5 py-3">
                      <p className="truncate font-medium text-zinc-100">
                        {ticket.subject}
                      </p>
                      <p className="mt-0.5 font-mono text-[11px] text-zinc-500">
                        #{shortId(ticket.id)}
                        {ticket.requester_email ? ` · ${ticket.requester_email}` : ""}
                      </p>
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
                      {formatRelativeTime(ticket.created_at)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
