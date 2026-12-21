"use client";

import { useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  BookOpen,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Clock,
  Copy,
  Loader2,
  Mail,
  MinusCircle,
  RefreshCw,
  Send,
  ShieldAlert,
  Webhook,
  X,
  XCircle,
} from "lucide-react";
import { useOps } from "@/components/OpsContext";
import {
  CategoryBadge,
  ChannelBadge,
  DeliveryStatusBadge,
  HttpStatusBadge,
  PriorityBadge,
  SourceBadge,
  StatusBadge,
} from "@/components/ui/Badges";
import { api, getErrorMessage } from "@/lib/api";
import {
  formatDateTime,
  formatLatency,
  formatStepName,
  isActiveTicketStatus,
  shortId,
} from "@/lib/format";
import type { TicketDetailOut, WorkflowRunOut } from "@/types/triage";

function WorkflowStepIcon({ status }: { status: WorkflowRunOut["status"] }) {
  switch (status) {
    case "success":
      return <CheckCircle2 className="h-4 w-4 text-emerald-400" />;
    case "failed":
      return <XCircle className="h-4 w-4 text-rose-400" />;
    case "started":
      return <Clock className="h-4 w-4 animate-pulse text-blue-400" />;
    case "skipped":
      return <MinusCircle className="h-4 w-4 text-zinc-500" />;
  }
}

function TicketDrawerContent({
  ticketId,
  onClose,
}: {
  ticketId: string;
  onClose: () => void;
}) {
  const { pushToast, triggerRefresh } = useOps();
  const [ticket, setTicket] = useState<TicketDetailOut | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [expandedSteps, setExpandedSteps] = useState<Record<string, boolean>>({});
  const [copiedId, setCopiedId] = useState(false);
  const [copiedReply, setCopiedReply] = useState(false);

  // Human-in-the-loop review form state
  const [draftEdit, setDraftEdit] = useState("");
  const [webhookOverride, setWebhookOverride] = useState("");
  const [dispatchAction, setDispatchAction] = useState(true);
  const [approving, setApproving] = useState(false);

  const wasActiveRef = useRef(false);
  const draftSeededRef = useRef(false);
  const [reloadNonce, setReloadNonce] = useState(0);

  // Auto-poll every 1.5s while ticket is still pending/processing.
  const shouldPoll = ticket !== null && isActiveTicketStatus(ticket.status);

  useEffect(() => {
    let active = true;
    const run = async (silent: boolean) => {
      try {
        const data = await api.getTicketDetail(ticketId);
        if (!active) return;
        setTicket(data);
        setError(null);

        if (!draftSeededRef.current && data.draft_reply) {
          setDraftEdit(data.draft_reply);
          draftSeededRef.current = true;
        }

        const isActive = isActiveTicketStatus(data.status);
        if (wasActiveRef.current && !isActive) {
          triggerRefresh();
        }
        wasActiveRef.current = isActive;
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

    if (!shouldPoll) {
      return () => {
        active = false;
      };
    }

    const timer = window.setInterval(() => {
      void run(true);
    }, 1500);

    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, [ticketId, shouldPoll, reloadNonce, triggerRefresh]);

  // Close drawer on Escape
  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        onClose();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [onClose]);

  const toggleStep = (stepId: string) => {
    setExpandedSteps((prev) => ({ ...prev, [stepId]: !prev[stepId] }));
  };

  const handleCopyId = async () => {
    try {
      await navigator.clipboard.writeText(ticketId);
      setCopiedId(true);
      window.setTimeout(() => setCopiedId(false), 1800);
    } catch {
      // Clipboard blocked
    }
  };

  const handleCopyReply = async (text: string) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedReply(true);
      window.setTimeout(() => setCopiedReply(false), 1800);
    } catch {
      // Clipboard blocked
    }
  };

  const handleApprove = async () => {
    if (!ticket) return;
    setApproving(true);
    try {
      const updated = await api.approveTicket(ticket.id, {
        final_reply: draftEdit.trim() || null,
        dispatch_action: dispatchAction,
        webhook_url: webhookOverride.trim() || null,
      });
      setTicket(updated);
      triggerRefresh();
      pushToast({
        title: "Ticket approved & closed",
        description: dispatchAction
          ? "Final reply saved and outbound action dispatched."
          : "Final reply saved without outbound dispatch.",
        variant: "success",
      });
    } catch (err) {
      pushToast({
        title: "Approval failed",
        description: getErrorMessage(err),
        variant: "error",
      });
    } finally {
      setApproving(false);
    }
  };

  const confidencePct =
    ticket?.confidence !== null && ticket?.confidence !== undefined
      ? Math.round(Math.max(0, Math.min(1, ticket.confidence)) * 100)
      : null;

  const displayedReply = ticket?.final_reply || ticket?.draft_reply || "";

  return (
    <div className="fixed inset-0 z-40 flex justify-end">
      {/* Backdrop */}
      <div
        className="fixed inset-0 bg-black/70 backdrop-blur-[2px] transition-opacity"
        onClick={onClose}
        aria-hidden="true"
      />

      {/* Drawer Panel */}
      <aside
        role="dialog"
        aria-modal="true"
        aria-label="Ticket Detail"
        className="relative z-10 flex h-full w-full max-w-2xl flex-col border-l border-zinc-800 bg-[#0c0c0f] shadow-2xl"
      >
        {/* Top Header */}
        <div className="flex items-start justify-between gap-4 border-b border-zinc-800 px-5 py-4">
          <div className="min-w-0 flex-1 space-y-2">
            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={handleCopyId}
                title="Copy full Ticket UUID"
                className="inline-flex items-center gap-1.5 rounded border border-zinc-800 bg-zinc-900 px-2 py-0.5 font-mono text-xs text-zinc-300 transition hover:border-zinc-700 hover:text-zinc-100"
              >
                <span>#{shortId(ticketId)}</span>
                {copiedId ? (
                  <Check className="h-3 w-3 text-emerald-400" />
                ) : (
                  <Copy className="h-3 w-3 text-zinc-500" />
                )}
              </button>
              {ticket && (
                <>
                  <SourceBadge source={ticket.source} />
                  <StatusBadge status={ticket.status} />
                  <PriorityBadge priority={ticket.priority} />
                  <CategoryBadge category={ticket.category} />
                </>
              )}
            </div>
            <h2 className="truncate text-base font-semibold text-zinc-100">
              {ticket ? ticket.subject : "Loading ticket..."}
            </h2>
          </div>

          <div className="flex shrink-0 items-center gap-1.5">
            <button
              type="button"
              onClick={() => setReloadNonce((n) => n + 1)}
              title="Refresh ticket detail"
              className="rounded-md border border-zinc-800 bg-zinc-900/80 p-1.5 text-zinc-400 transition hover:border-zinc-700 hover:text-zinc-100"
            >
              <RefreshCw
                className={`h-4 w-4 ${shouldPoll ? "animate-spin text-blue-400" : ""}`}
              />
            </button>
            <button
              type="button"
              onClick={onClose}
              aria-label="Close ticket drawer"
              className="rounded-md border border-zinc-800 bg-zinc-900/80 p-1.5 text-zinc-400 transition hover:border-zinc-700 hover:text-zinc-100"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>

        {/* Scrollable Content */}
        <div className="flex-1 space-y-5 overflow-y-auto px-5 py-5">
          {loading && !ticket && (
            <div className="flex flex-col items-center justify-center gap-2 py-16 text-zinc-400">
              <Loader2 className="h-6 w-6 animate-spin text-zinc-400" />
              <p className="text-sm">Loading ticket trace...</p>
            </div>
          )}

          {error && !ticket && (
            <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 p-4 text-sm text-rose-300">
              <p className="font-medium">Unable to load ticket</p>
              <p className="mt-1 text-xs text-rose-300/80">{error}</p>
            </div>
          )}

          {ticket && (
            <>
              {/* Live Pipeline Executing Banner */}
              {isActiveTicketStatus(ticket.status) && (
                <div className="flex items-center justify-between gap-3 rounded-lg border border-blue-500/30 bg-blue-500/10 px-4 py-3">
                  <div className="flex items-center gap-2.5">
                    <Loader2 className="h-4 w-4 animate-spin text-blue-400" />
                    <div>
                      <p className="text-sm font-medium text-blue-300">
                        AI triage pipeline running...
                      </p>
                      <p className="text-xs text-blue-300/75">
                        Polling live every 1.5s until policy gate & dispatch complete.
                      </p>
                    </div>
                  </div>
                  <span className="font-mono text-xs text-blue-400">LIVE</span>
                </div>
              )}

              {/* Escalation Reason Banner */}
              {ticket.escalation_reason && (
                <div className="flex items-start gap-3 rounded-lg border border-amber-500/35 bg-amber-500/10 px-4 py-3">
                  <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
                  <div>
                    <p className="text-xs font-semibold uppercase tracking-wider text-amber-400">
                      Policy Gate Escalation
                    </p>
                    <p className="mt-0.5 text-sm text-amber-100">
                      {ticket.escalation_reason}
                    </p>
                  </div>
                </div>
              )}

              {/* Original Ticket Content */}
              <section className="rounded-lg border border-zinc-800 bg-[#111114] p-4">
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-zinc-800/80 pb-2.5 text-xs text-zinc-400">
                  <div className="flex items-center gap-3">
                    {ticket.requester_email ? (
                      <span className="inline-flex items-center gap-1.5 text-zinc-300">
                        <Mail className="h-3.5 w-3.5 text-zinc-500" />
                        {ticket.requester_email}
                      </span>
                    ) : (
                      <span className="text-zinc-500">No requester email</span>
                    )}
                    {ticket.external_ref && (
                      <span className="font-mono text-zinc-400">
                        ref: {ticket.external_ref}
                      </span>
                    )}
                  </div>
                  <span className="font-mono text-zinc-500">
                    {formatDateTime(ticket.created_at)}
                  </span>
                </div>
                <p className="mt-3 whitespace-pre-wrap text-sm leading-relaxed text-zinc-200">
                  {ticket.body}
                </p>
              </section>

              {/* Confidence Meter & Cited KB Sources */}
              <section className="grid gap-4 rounded-lg border border-zinc-800 bg-[#111114] p-4 sm:grid-cols-2">
                <div>
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-medium uppercase tracking-wider text-zinc-400">
                      AI Confidence
                    </span>
                    <span className="font-mono text-sm font-semibold text-zinc-100">
                      {confidencePct !== null ? `${confidencePct}%` : "—"}
                    </span>
                  </div>
                  <div className="relative mt-2.5 h-2.5 w-full rounded-full bg-zinc-800">
                    {confidencePct !== null && (
                      <div
                        className={`h-full rounded-full transition-all ${
                          confidencePct >= 80
                            ? "bg-emerald-400"
                            : confidencePct >= 55
                              ? "bg-amber-400"
                              : "bg-rose-400"
                        }`}
                        style={{ width: `${confidencePct}%` }}
                      />
                    )}
                    {/* 80% Auto-Resolution Threshold Marker */}
                    <div
                      className="absolute -top-1 bottom-[-4px] w-0.5 bg-zinc-100/80"
                      style={{ left: "80%" }}
                      title="80% auto-resolution policy threshold"
                    />
                  </div>
                  <div className="mt-1.5 flex items-center justify-between font-mono text-[11px] text-zinc-500">
                    <span>0%</span>
                    <span className="text-zinc-400">Threshold 80%</span>
                    <span>100%</span>
                  </div>
                </div>

                <div>
                  <div className="flex items-center gap-1.5 text-xs font-medium uppercase tracking-wider text-zinc-400">
                    <BookOpen className="h-3.5 w-3.5 text-zinc-500" />
                    <span>Cited KB Sources</span>
                  </div>
                  <div className="mt-2.5 flex flex-wrap gap-1.5">
                    {ticket.citations.length > 0 ? (
                      ticket.citations.map((title) => (
                        <span
                          key={title}
                          className="inline-flex items-center rounded-md border border-emerald-500/25 bg-emerald-500/10 px-2 py-0.5 text-xs font-medium text-emerald-300"
                        >
                          {title}
                        </span>
                      ))
                    ) : (
                      <span className="text-xs text-zinc-500">
                        No knowledge base documents cited.
                      </span>
                    )}
                  </div>
                </div>
              </section>

              {/* Execution Pipeline Timeline (workflow_runs) */}
              <section className="rounded-lg border border-zinc-800 bg-[#111114] p-4">
                <div className="flex items-center justify-between">
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-zinc-400">
                    Execution Pipeline Timeline
                  </h3>
                  <span className="font-mono text-xs text-zinc-500">
                    {ticket.workflow_runs.length} step
                    {ticket.workflow_runs.length === 1 ? "" : "s"}
                  </span>
                </div>

                {ticket.workflow_runs.length === 0 ? (
                  <p className="mt-3 text-xs text-zinc-500">
                    Waiting for pipeline steps to log...
                  </p>
                ) : (
                  <ol className="mt-3.5 space-y-2.5">
                    {ticket.workflow_runs.map((run, idx) => {
                      const isExpanded = Boolean(expandedSteps[run.id]);
                      const hasDetails =
                        Object.keys(run.details || {}).length > 0 ||
                        Boolean(run.error_message);
                      return (
                        <li key={run.id} className="relative pl-6">
                          {/* Vertical connector line */}
                          {idx < ticket.workflow_runs.length - 1 && (
                            <span
                              className="absolute top-5 bottom-[-14px] left-[7px] w-px bg-zinc-800"
                              aria-hidden="true"
                            />
                          )}
                          <span className="absolute top-0.5 left-0 bg-[#111114]">
                            <WorkflowStepIcon status={run.status} />
                          </span>

                          <div className="rounded-md border border-zinc-800/80 bg-zinc-950/60 px-3 py-2">
                            <div className="flex items-center justify-between gap-2">
                              <button
                                type="button"
                                onClick={() => hasDetails && toggleStep(run.id)}
                                className={`flex items-center gap-1.5 text-left text-xs font-medium text-zinc-200 ${
                                  hasDetails ? "cursor-pointer hover:text-white" : "cursor-default"
                                }`}
                              >
                                {hasDetails &&
                                  (isExpanded ? (
                                    <ChevronDown className="h-3.5 w-3.5 text-zinc-500" />
                                  ) : (
                                    <ChevronRight className="h-3.5 w-3.5 text-zinc-500" />
                                  ))}
                                <span>{formatStepName(run.step_name)}</span>
                                <span className="font-mono text-[11px] text-zinc-500">
                                  ({run.step_name})
                                </span>
                              </button>
                              <div className="flex items-center gap-2.5 font-mono text-xs">
                                <span
                                  className={
                                    run.status === "failed"
                                      ? "text-rose-400"
                                      : run.status === "success"
                                        ? "text-emerald-400"
                                        : "text-zinc-400"
                                  }
                                >
                                  {run.status}
                                </span>
                                <span className="rounded bg-zinc-900 px-1.5 py-0.5 text-zinc-300">
                                  {formatLatency(run.latency_ms)}
                                </span>
                              </div>
                            </div>

                            {run.error_message && (
                              <div className="mt-2 flex items-start gap-2 rounded border border-rose-500/30 bg-rose-500/10 px-2.5 py-1.5 font-mono text-xs text-rose-300">
                                <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-rose-400" />
                                <span className="break-all">{run.error_message}</span>
                              </div>
                            )}

                            {isExpanded && Object.keys(run.details || {}).length > 0 && (
                              <pre className="mt-2 overflow-x-auto rounded border border-zinc-800 bg-[#09090b] p-2.5 font-mono text-[11px] leading-relaxed text-zinc-300">
                                {JSON.stringify(run.details, null, 2)}
                              </pre>
                            )}
                          </div>
                        </li>
                      );
                    })}
                  </ol>
                )}
              </section>

              {/* Human-in-the-Loop Review / Final Reply Panel */}
              <section className="rounded-lg border border-zinc-800 bg-[#111114] p-4">
                <div className="flex items-center justify-between gap-2">
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-zinc-400">
                    {ticket.status === "escalated"
                      ? "Human-in-the-Loop Review & Approval"
                      : ticket.status === "closed"
                        ? "Approved Final Reply"
                        : "AI Generated Resolution Reply"}
                  </h3>
                  {ticket.status !== "escalated" && displayedReply && (
                    <button
                      type="button"
                      onClick={() => void handleCopyReply(displayedReply)}
                      className="inline-flex items-center gap-1 rounded border border-zinc-800 bg-zinc-900 px-2 py-1 text-xs text-zinc-300 transition hover:border-zinc-700 hover:text-zinc-100"
                    >
                      {copiedReply ? (
                        <>
                          <Check className="h-3 w-3 text-emerald-400" />
                          <span>Copied</span>
                        </>
                      ) : (
                        <>
                          <Copy className="h-3 w-3 text-zinc-500" />
                          <span>Copy Reply</span>
                        </>
                      )}
                    </button>
                  )}
                </div>

                {ticket.status === "escalated" ? (
                  <div className="mt-3 space-y-3">
                    <div>
                      <label
                        htmlFor="hitl-reply"
                        className="mb-1.5 block text-xs text-zinc-400"
                      >
                        Edit reply before sending to requester
                      </label>
                      <textarea
                        id="hitl-reply"
                        rows={6}
                        value={draftEdit}
                        onChange={(e) => setDraftEdit(e.target.value)}
                        placeholder="Write the final human-verified response..."
                        className="w-full rounded-md border border-zinc-800 bg-[#09090b] px-3 py-2.5 text-sm leading-relaxed text-zinc-100 placeholder:text-zinc-600 focus:border-amber-500/60 focus:outline-none"
                      />
                    </div>

                    <div>
                      <label
                        htmlFor="hitl-webhook"
                        className="mb-1.5 block text-xs text-zinc-400"
                      >
                        Outbound Webhook URL Override{" "}
                        <span className="text-zinc-600">(optional)</span>
                      </label>
                      <input
                        id="hitl-webhook"
                        type="url"
                        value={webhookOverride}
                        onChange={(e) => setWebhookOverride(e.target.value)}
                        placeholder="https://webhook.site/... or Discord webhook URL"
                        className="w-full rounded-md border border-zinc-800 bg-[#09090b] px-3 py-2 font-mono text-xs text-zinc-100 placeholder:text-zinc-600 focus:border-zinc-600 focus:outline-none"
                      />
                    </div>

                    <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
                      <label className="inline-flex cursor-pointer items-center gap-2 text-xs text-zinc-300">
                        <input
                          type="checkbox"
                          checked={dispatchAction}
                          onChange={(e) => setDispatchAction(e.target.checked)}
                          className="h-4 w-4 rounded border-zinc-700 bg-zinc-900 accent-emerald-500"
                        />
                        <span>Dispatch outbound webhook/email</span>
                      </label>

                      <button
                        type="button"
                        disabled={approving}
                        onClick={() => void handleApprove()}
                        className="inline-flex items-center gap-2 rounded-md bg-emerald-500 px-4 py-2 text-xs font-semibold text-zinc-950 transition hover:bg-emerald-400 disabled:cursor-not-allowed disabled:opacity-60"
                      >
                        {approving ? (
                          <Loader2 className="h-3.5 w-3.5 animate-spin" />
                        ) : (
                          <Send className="h-3.5 w-3.5" />
                        )}
                        <span>Approve & Close Ticket</span>
                      </button>
                    </div>
                  </div>
                ) : displayedReply ? (
                  <div className="mt-3 whitespace-pre-wrap rounded-md border border-zinc-800/80 bg-[#09090b] p-3.5 text-sm leading-relaxed text-zinc-200">
                    {displayedReply}
                  </div>
                ) : (
                  <p className="mt-3 text-xs text-zinc-500">
                    No draft reply generated yet.
                  </p>
                )}
              </section>

              {/* Delivery History */}
              <section className="rounded-lg border border-zinc-800 bg-[#111114] p-4">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-zinc-400">
                    <Webhook className="h-3.5 w-3.5 text-zinc-500" />
                    <span>Delivery History</span>
                  </div>
                  <span className="font-mono text-xs text-zinc-500">
                    {ticket.webhook_deliveries.length}
                  </span>
                </div>

                {ticket.webhook_deliveries.length === 0 ? (
                  <p className="mt-2.5 text-xs text-zinc-500">
                    No outbound webhook or email deliveries recorded for this ticket.
                  </p>
                ) : (
                  <div className="mt-3 space-y-2">
                    {ticket.webhook_deliveries.map((delivery) => (
                      <div
                        key={delivery.id}
                        className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-zinc-800/80 bg-zinc-950/60 px-3 py-2 text-xs"
                      >
                        <div className="flex min-w-0 items-center gap-2">
                          <ChannelBadge channel={delivery.channel} />
                          <span className="max-w-[220px] truncate font-mono text-zinc-300">
                            {delivery.target}
                          </span>
                        </div>
                        <div className="flex items-center gap-2">
                          <HttpStatusBadge code={delivery.http_status} />
                          <span className="font-mono text-zinc-400">
                            {delivery.attempt_count}/3
                          </span>
                          <DeliveryStatusBadge status={delivery.status} />
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </section>
            </>
          )}
        </div>
      </aside>
    </div>
  );
}

export function TicketDetailDrawer() {
  const { selectedTicketId, closeTicketDrawer } = useOps();

  if (!selectedTicketId) {
    return null;
  }

  return (
    <TicketDrawerContent
      key={selectedTicketId}
      ticketId={selectedTicketId}
      onClose={closeTicketDrawer}
    />
  );
}
