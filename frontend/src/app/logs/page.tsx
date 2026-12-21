"use client";

import { Fragment, useEffect, useState } from "react";
import {
  AlertTriangle,
  Check,
  ChevronDown,
  ChevronRight,
  Copy,
  Loader2,
  RotateCcw,
  Terminal,
  Webhook,
} from "lucide-react";
import { useOps } from "@/components/OpsContext";
import {
  ChannelBadge,
  DeliveryStatusBadge,
  HttpStatusBadge,
} from "@/components/ui/Badges";
import { API_BASE_URL, api, getErrorMessage } from "@/lib/api";
import { formatDateTime, shortId } from "@/lib/format";
import type { DeliveryStatus, WebhookDeliveryOut } from "@/types/triage";

type DeliveryTab = "all" | DeliveryStatus;

const DELIVERY_TABS: { value: DeliveryTab; label: string }[] = [
  { value: "all", label: "All" },
  { value: "delivered", label: "Delivered" },
  { value: "failed", label: "Failed" },
  { value: "pending", label: "Pending" },
];

export default function LogsPage() {
  const { openTicketDrawer, pushToast, refreshTick } = useOps();

  const [statusFilter, setStatusFilter] = useState<DeliveryTab>("all");
  const [deliveries, setDeliveries] = useState<WebhookDeliveryOut[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [expandedPayloads, setExpandedPayloads] = useState<Record<string, boolean>>({});
  const [replayingId, setReplayingId] = useState<string | null>(null);
  const [curlOpen, setCurlOpen] = useState(false);
  const [copiedCurl, setCopiedCurl] = useState(false);

  const publicOrigin =
    API_BASE_URL ||
    (curlOpen && typeof window !== "undefined"
      ? window.location.origin
      : "https://triageflow.vercel.app");

  const curlSnippet = `curl -X POST "${publicOrigin}/api/v1/webhooks/ingest" \\
  -H "Content-Type: application/json" \\
  -H "X-API-Key: dev-webhook-key" \\
  -d '{
    "subject": "Okta MFA reset request for new device",
    "body": "User replaced their phone and needs Okta Verify MFA re-enrolled.",
    "requester_email": "employee@example.com",
    "external_ref": "ZD-2048"
  }'`;

  useEffect(() => {
    let active = true;
    const loadDeliveries = async () => {
      try {
        const data = await api.listDeliveries({
          status: statusFilter === "all" ? undefined : statusFilter,
          limit: 50,
        });
        if (!active) return;
        setDeliveries(data);
        setError(null);
      } catch (err) {
        if (active) {
          setError(getErrorMessage(err));
        }
      } finally {
        if (active) {
          setLoading(false);
        }
      }
    };
    void loadDeliveries();
    return () => {
      active = false;
    };
  }, [statusFilter, refreshTick]);

  const togglePayload = (id: string) => {
    setExpandedPayloads((prev) => ({ ...prev, [id]: !prev[id] }));
  };

  const handleReplay = async (delivery: WebhookDeliveryOut) => {
    setReplayingId(delivery.id);
    try {
      const updated = await api.replayDelivery(delivery.id);
      setDeliveries((prev) =>
        prev.map((item) => (item.id === updated.id ? updated : item))
      );
      pushToast({
        title:
          updated.status === "delivered"
            ? "Delivery replayed successfully"
            : "Replay attempt failed",
        description: `Target ${updated.target} · HTTP ${
          updated.http_status ?? "—"
        } (attempts: ${updated.attempt_count}).`,
        variant: updated.status === "delivered" ? "success" : "warning",
      });
    } catch (err) {
      pushToast({
        title: "Replay error",
        description: getErrorMessage(err),
        variant: "error",
      });
    } finally {
      setReplayingId(null);
    }
  };

  const handleCopyCurl = async () => {
    try {
      await navigator.clipboard.writeText(curlSnippet);
      setCopiedCurl(true);
      pushToast({
        title: "Copied curl snippet",
        description: "Ready to test inbound webhook ingestion.",
        variant: "info",
      });
      window.setTimeout(() => setCopiedCurl(false), 1800);
    } catch {
      // Clipboard blocked
    }
  };

  return (
    <div className="space-y-5">
      {/* Collapsible External Webhook Integration Card */}
      <section className="overflow-hidden rounded-xl border border-zinc-800 bg-[#111114]">
        <button
          type="button"
          onClick={() => setCurlOpen((prev) => !prev)}
          className="flex w-full items-center justify-between gap-3 px-5 py-3.5 text-left transition hover:bg-zinc-900/60"
        >
          <div className="flex items-center gap-2.5">
            <span className="flex h-7 w-7 items-center justify-center rounded-md border border-cyan-500/30 bg-cyan-500/10 text-cyan-400">
              <Terminal className="h-3.5 w-3.5" />
            </span>
            <div>
              <h2 className="text-sm font-semibold text-zinc-100">
                External Webhook Integration
              </h2>
              <p className="text-xs text-zinc-500">
                Ingest tickets directly from Zendesk, Slack, PagerDuty, or Zapier via{" "}
                <span className="font-mono text-zinc-300">
                  POST /api/v1/webhooks/ingest
                </span>
              </p>
            </div>
          </div>
          {curlOpen ? (
            <ChevronDown className="h-4 w-4 shrink-0 text-zinc-400" />
          ) : (
            <ChevronRight className="h-4 w-4 shrink-0 text-zinc-400" />
          )}
        </button>

        {curlOpen && (
          <div className="border-t border-zinc-800/80 px-5 py-4">
            <div className="mb-2 flex items-center justify-between gap-2">
              <span className="font-mono text-[11px] uppercase tracking-wider text-zinc-500">
                Authenticated cURL Example (X-API-Key)
              </span>
              <button
                type="button"
                onClick={() => void handleCopyCurl()}
                className="inline-flex items-center gap-1.5 rounded-md border border-zinc-800 bg-zinc-900 px-2.5 py-1 text-xs text-zinc-300 transition hover:border-zinc-700 hover:text-zinc-100"
              >
                {copiedCurl ? (
                  <>
                    <Check className="h-3.5 w-3.5 text-emerald-400" />
                    <span>Copied</span>
                  </>
                ) : (
                  <>
                    <Copy className="h-3.5 w-3.5 text-zinc-500" />
                    <span>Copy cURL</span>
                  </>
                )}
              </button>
            </div>
            <pre className="overflow-x-auto rounded-lg border border-zinc-800 bg-[#09090b] p-3.5 font-mono text-xs leading-relaxed text-zinc-200">
              {curlSnippet}
            </pre>
          </div>
        )}
      </section>

      {/* Filter Tabs */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-zinc-800 bg-[#111114] p-3.5">
        <div className="flex flex-wrap items-center gap-1.5">
          {DELIVERY_TABS.map((tab) => {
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
        <span className="font-mono text-xs text-zinc-500">
          {deliveries.length} delivery record{deliveries.length === 1 ? "" : "s"}
        </span>
      </div>

      {/* Error State */}
      {error && (
        <div className="flex items-start gap-3 rounded-lg border border-rose-500/35 bg-rose-500/10 px-4 py-3 text-sm text-rose-200">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" />
          <div>
            <p className="font-medium">Unable to load delivery logs</p>
            <p className="mt-0.5 text-xs text-rose-300/80">{error}</p>
          </div>
        </div>
      )}

      {/* Delivery Audit Table */}
      <section className="overflow-hidden rounded-xl border border-zinc-800 bg-[#111114]">
        {loading && deliveries.length === 0 ? (
          <div className="flex items-center justify-center gap-2 py-16 text-xs text-zinc-400">
            <Loader2 className="h-4 w-4 animate-spin" />
            <span>Loading webhook & SMTP audit logs...</span>
          </div>
        ) : deliveries.length === 0 ? (
          <div className="flex flex-col items-center justify-center gap-2.5 py-16 text-center">
            <div className="flex h-10 w-10 items-center justify-center rounded-lg border border-zinc-800 bg-zinc-900 text-zinc-500">
              <Webhook className="h-5 w-5" />
            </div>
            <p className="text-sm font-medium text-zinc-200">
              No outbound deliveries recorded yet
            </p>
            <p className="max-w-sm text-xs text-zinc-500">
              Deliveries appear automatically when a ticket is auto-resolved or approved with outbound dispatch enabled.
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-zinc-800/80 bg-zinc-950/50 text-[11px] uppercase tracking-wider text-zinc-500">
                <tr>
                  <th className="w-8 px-3 py-2.5" />
                  <th className="px-4 py-2.5 font-medium">Channel</th>
                  <th className="px-4 py-2.5 font-medium">Target</th>
                  <th className="px-4 py-2.5 font-medium">HTTP</th>
                  <th className="px-4 py-2.5 font-medium">Attempts</th>
                  <th className="px-4 py-2.5 font-medium">Status</th>
                  <th className="px-4 py-2.5 font-medium">Last Attempt</th>
                  <th className="px-5 py-2.5 text-right font-medium">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-zinc-800/70">
                {deliveries.map((delivery) => {
                  const expanded = Boolean(expandedPayloads[delivery.id]);
                  const isReplaying = replayingId === delivery.id;
                  return (
                    <Fragment key={delivery.id}>
                      <tr className="transition hover:bg-zinc-900/60">
                        <td className="px-3 py-3">
                          <button
                            type="button"
                            onClick={() => togglePayload(delivery.id)}
                            aria-label="Toggle payload preview"
                            className="rounded p-1 text-zinc-500 hover:bg-zinc-800 hover:text-zinc-200"
                          >
                            {expanded ? (
                              <ChevronDown className="h-3.5 w-3.5" />
                            ) : (
                              <ChevronRight className="h-3.5 w-3.5" />
                            )}
                          </button>
                        </td>
                        <td className="px-4 py-3">
                          <ChannelBadge channel={delivery.channel} />
                        </td>
                        <td className="max-w-xs px-4 py-3">
                          <p
                            title={delivery.target}
                            className="truncate font-mono text-xs text-zinc-200"
                          >
                            {delivery.target}
                          </p>
                          <button
                            type="button"
                            onClick={() => openTicketDrawer(delivery.ticket_id)}
                            className="mt-0.5 font-mono text-[11px] text-zinc-500 transition hover:text-emerald-400"
                          >
                            ticket #{shortId(delivery.ticket_id)}
                          </button>
                        </td>
                        <td className="px-4 py-3">
                          <HttpStatusBadge code={delivery.http_status} />
                        </td>
                        <td className="px-4 py-3 font-mono text-xs text-zinc-300">
                          {delivery.attempt_count}/3
                        </td>
                        <td className="px-4 py-3">
                          <DeliveryStatusBadge status={delivery.status} />
                        </td>
                        <td className="px-4 py-3 font-mono text-xs whitespace-nowrap text-zinc-500">
                          {formatDateTime(delivery.last_attempt_at)}
                        </td>
                        <td className="px-5 py-3 text-right">
                          <button
                            type="button"
                            disabled={isReplaying}
                            onClick={() => void handleReplay(delivery)}
                            className="inline-flex items-center gap-1.5 rounded-md border border-zinc-700 bg-zinc-900 px-2.5 py-1 text-xs font-medium text-zinc-200 transition hover:border-zinc-600 hover:bg-zinc-800 disabled:cursor-not-allowed disabled:opacity-50"
                          >
                            {isReplaying ? (
                              <Loader2 className="h-3 w-3 animate-spin" />
                            ) : (
                              <RotateCcw className="h-3 w-3" />
                            )}
                            <span>Replay</span>
                          </button>
                        </td>
                      </tr>
                      {expanded && (
                        <tr className="bg-zinc-950/80">
                          <td colSpan={8} className="px-6 py-4">
                            {delivery.error_message && (
                              <div className="mb-3 flex items-start gap-2 rounded-md border border-rose-500/30 bg-rose-500/10 px-3 py-2 font-mono text-xs text-rose-300">
                                <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-rose-400" />
                                <span className="break-all">
                                  {delivery.error_message}
                                </span>
                              </div>
                            )}
                            <p className="mb-1.5 font-mono text-[11px] uppercase tracking-wider text-zinc-500">
                              Recorded JSON Payload
                            </p>
                            <pre className="overflow-x-auto rounded-lg border border-zinc-800 bg-[#09090b] p-3 font-mono text-xs leading-relaxed text-zinc-300">
                              {JSON.stringify(delivery.payload, null, 2)}
                            </pre>
                          </td>
                        </tr>
                      )}
                    </Fragment>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
