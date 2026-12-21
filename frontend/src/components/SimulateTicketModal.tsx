"use client";

import { useEffect, useState, type FormEvent } from "react";
import {
  AlertOctagon,
  HelpCircle,
  KeyRound,
  Loader2,
  Play,
  ShieldCheck,
  Wifi,
  X,
  Zap,
} from "lucide-react";
import { useOps } from "@/components/OpsContext";
import { api, getErrorMessage } from "@/lib/api";

interface SimulatorPreset {
  id: string;
  label: string;
  expectedOutcome: "auto_resolved" | "escalated";
  expectedHint: string;
  subject: string;
  body: string;
  requesterEmail: string;
  icon: typeof KeyRound;
  accent: string;
}

const PRESETS: SimulatorPreset[] = [
  {
    id: "mfa-reset",
    label: "Routine MFA / Password Reset",
    expectedOutcome: "auto_resolved",
    expectedHint: "High-confidence KB match → auto_resolved",
    subject: "Help resetting my Okta MFA authenticator and corporate password",
    body: "Hi IT team, I upgraded my phone this morning and can no longer receive Okta Verify MFA push codes to log in. Could you share the steps to reset my Okta MFA factor and corporate password?",
    requesterEmail: "alex.rivera@example.com",
    icon: KeyRound,
    accent: "text-emerald-400 border-emerald-500/30 bg-emerald-500/10",
  },
  {
    id: "prod-outage",
    label: "Critical Production Outage",
    expectedOutcome: "escalated",
    expectedHint: "Critical priority guardrail → escalated",
    subject: "URGENT: Production API returning 502 across all regions",
    body: "Our production API gateway started returning HTTP 502 Bad Gateway errors across us-east and eu-west starting 4 minutes ago. Multiple enterprise customers are completely down. Please page on-call SRE immediately.",
    requesterEmail: "oncall-alerts@example.com",
    icon: AlertOctagon,
    accent: "text-rose-400 border-rose-500/30 bg-rose-500/10",
  },
  {
    id: "unknown-policy",
    label: "Unknown Policy Question",
    expectedOutcome: "escalated",
    expectedHint: "Low KB similarity → escalated",
    subject: "Custom enterprise equity discount request",
    body: "We are negotiating a 3-year enterprise license expansion and our procurement team would like to propose a partial equity warrant exchange instead of standard annual net-30 invoicing. Can you approve this structure?",
    requesterEmail: "cfo-office@example.com",
    icon: HelpCircle,
    accent: "text-amber-400 border-amber-500/30 bg-amber-500/10",
  },
  {
    id: "vpn-split-tunnel",
    label: "VPN Split-Tunnel Issue",
    expectedOutcome: "auto_resolved",
    expectedHint: "Routine IT troubleshooting → auto_resolved (with VPN SOP)",
    subject: "Corporate WireGuard VPN split-tunnel DNS not resolving internal staging hosts",
    body: "After connecting to the corporate WireGuard VPN profile on macOS, external sites load fine but internal *.internal.corp staging domains fail DNS lookup. How do I fix VPN split-tunnel DNS routing?",
    requesterEmail: "maya.patel@example.com",
    icon: Wifi,
    accent: "text-cyan-400 border-cyan-500/30 bg-cyan-500/10",
  },
];

function SimulateModalContent({ onClose }: { onClose: () => void }) {
  const { openTicketDrawer, pushToast, triggerRefresh } = useOps();

  const [subject, setSubject] = useState("");
  const [body, setBody] = useState("");
  const [requesterEmail, setRequesterEmail] = useState("");
  const [webhookUrl, setWebhookUrl] = useState("");
  const [submittingId, setSubmittingId] = useState<string | null>(null);
  const [formError, setFormError] = useState<string | null>(null);

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        onClose();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [onClose]);

  const submitTicket = async (
    data: {
      subject: string;
      body: string;
      requesterEmail?: string;
      webhookUrl?: string;
    },
    tag: string
  ) => {
    setFormError(null);
    setSubmittingId(tag);
    try {
      const created = await api.createTicket({
        subject: data.subject.trim(),
        body: data.body.trim(),
        requester_email: data.requesterEmail?.trim() || null,
        webhook_url: data.webhookUrl?.trim() || null,
        source: "simulator",
      });
      onClose();
      triggerRefresh();
      pushToast({
        title: "Simulated ticket queued",
        description: `Ticket #${created.id.slice(0, 8)} accepted (202). Watching live AI pipeline...`,
        variant: "info",
      });
      openTicketDrawer(created.id);
    } catch (err) {
      const msg = getErrorMessage(err);
      setFormError(msg);
      pushToast({
        title: "Failed to submit ticket",
        description: msg,
        variant: "error",
      });
    } finally {
      setSubmittingId(null);
    }
  };

  const handlePresetClick = (preset: SimulatorPreset) => {
    setSubject(preset.subject);
    setBody(preset.body);
    setRequesterEmail(preset.requesterEmail);
    void submitTicket(
      {
        subject: preset.subject,
        body: preset.body,
        requesterEmail: preset.requesterEmail,
        webhookUrl,
      },
      preset.id
    );
  };

  const handleCustomSubmit = (event: FormEvent) => {
    event.preventDefault();
    if (!subject.trim() || !body.trim()) {
      setFormError("Both subject and message body are required.");
      return;
    }
    void submitTicket(
      {
        subject,
        body,
        requesterEmail,
        webhookUrl,
      },
      "custom"
    );
  };

  const busy = submittingId !== null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
      <div
        className="fixed inset-0 bg-black/75 backdrop-blur-[2px]"
        onClick={onClose}
        aria-hidden="true"
      />

      <div
        role="dialog"
        aria-modal="true"
        aria-label="Simulate Ticket"
        className="relative z-10 flex max-h-[90vh] w-full max-w-2xl flex-col overflow-hidden rounded-xl border border-zinc-800 bg-[#0d0d10] shadow-2xl"
      >
        {/* Header */}
        <div className="flex items-center justify-between border-b border-zinc-800 px-5 py-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg border border-emerald-500/30 bg-emerald-500/15 text-emerald-400">
              <Zap className="h-4 w-4" />
            </div>
            <div>
              <h2 className="text-sm font-semibold text-zinc-100">
                Simulate Support Ticket
              </h2>
              <p className="text-xs text-zinc-400">
                Launch a one-click preset or custom ticket and trace the AI pipeline live.
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close modal"
            className="rounded-md border border-zinc-800 bg-zinc-900 p-1.5 text-zinc-400 transition hover:border-zinc-700 hover:text-zinc-100"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Body */}
        <div className="space-y-5 overflow-y-auto px-5 py-5">
          {/* 4 One-Click Presets */}
          <div>
            <div className="mb-2.5 flex items-center justify-between">
              <span className="text-xs font-semibold uppercase tracking-wider text-zinc-400">
                One-Click Recruiter Presets
              </span>
              <span className="font-mono text-[11px] text-zinc-500">
                source: simulator
              </span>
            </div>
            <div className="grid gap-2.5 sm:grid-cols-2">
              {PRESETS.map((preset) => {
                const Icon = preset.icon;
                const isRunning = submittingId === preset.id;
                return (
                  <button
                    key={preset.id}
                    type="button"
                    disabled={busy}
                    onClick={() => handlePresetClick(preset)}
                    className="group flex flex-col items-start gap-2 rounded-lg border border-zinc-800 bg-[#111114] p-3.5 text-left transition hover:border-zinc-700 hover:bg-zinc-900/90 disabled:cursor-not-allowed disabled:opacity-60"
                  >
                    <div className="flex w-full items-center justify-between gap-2">
                      <span
                        className={`inline-flex h-7 w-7 items-center justify-center rounded-md border ${preset.accent}`}
                      >
                        {isRunning ? (
                          <Loader2 className="h-3.5 w-3.5 animate-spin" />
                        ) : (
                          <Icon className="h-3.5 w-3.5" />
                        )}
                      </span>
                      <span className="inline-flex items-center gap-1 font-mono text-[11px] text-zinc-500 transition group-hover:text-zinc-200">
                        <Play className="h-3 w-3" />
                        Run
                      </span>
                    </div>
                    <div>
                      <p className="text-sm font-medium text-zinc-100">
                        {preset.label}
                      </p>
                      <p className="mt-0.5 text-xs text-zinc-400">
                        {preset.expectedHint}
                      </p>
                    </div>
                  </button>
                );
              })}
            </div>
          </div>

          <div className="relative flex items-center">
            <div className="flex-grow border-t border-zinc-800" />
            <span className="mx-3 shrink text-[11px] font-medium uppercase tracking-wider text-zinc-500">
              or submit a custom ticket
            </span>
            <div className="flex-grow border-t border-zinc-800" />
          </div>

          {formError && (
            <div className="rounded-lg border border-rose-500/35 bg-rose-500/10 px-3.5 py-2.5 text-xs text-rose-300">
              {formError}
            </div>
          )}

          {/* Custom Form */}
          <form onSubmit={handleCustomSubmit} className="space-y-3.5">
            <div>
              <label
                htmlFor="sim-subject"
                className="mb-1.5 block text-xs font-medium text-zinc-300"
              >
                Subject <span className="text-rose-400">*</span>
              </label>
              <input
                id="sim-subject"
                type="text"
                required
                value={subject}
                onChange={(e) => setSubject(e.target.value)}
                placeholder="e.g., Cannot access AWS SSO console after password rotation"
                className="w-full rounded-md border border-zinc-800 bg-[#09090b] px-3 py-2 text-sm text-zinc-100 placeholder:text-zinc-600 focus:border-zinc-600 focus:outline-none"
              />
            </div>

            <div>
              <label
                htmlFor="sim-body"
                className="mb-1.5 block text-xs font-medium text-zinc-300"
              >
                Ticket Message <span className="text-rose-400">*</span>
              </label>
              <textarea
                id="sim-body"
                required
                rows={4}
                value={body}
                onChange={(e) => setBody(e.target.value)}
                placeholder="Describe the IT or SaaS support issue..."
                className="w-full rounded-md border border-zinc-800 bg-[#09090b] px-3 py-2 text-sm text-zinc-100 placeholder:text-zinc-600 focus:border-zinc-600 focus:outline-none"
              />
            </div>

            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label
                  htmlFor="sim-email"
                  className="mb-1.5 block text-xs font-medium text-zinc-300"
                >
                  Requester Email{" "}
                  <span className="text-zinc-600">(optional)</span>
                </label>
                <input
                  id="sim-email"
                  type="email"
                  value={requesterEmail}
                  onChange={(e) => setRequesterEmail(e.target.value)}
                  placeholder="user@example.com"
                  className="w-full rounded-md border border-zinc-800 bg-[#09090b] px-3 py-2 text-sm text-zinc-100 placeholder:text-zinc-600 focus:border-zinc-600 focus:outline-none"
                />
              </div>

              <div>
                <label
                  htmlFor="sim-webhook"
                  className="mb-1.5 block text-xs font-medium text-zinc-300"
                >
                  Outbound Webhook URL{" "}
                  <span className="text-zinc-600">(optional)</span>
                </label>
                <input
                  id="sim-webhook"
                  type="url"
                  value={webhookUrl}
                  onChange={(e) => setWebhookUrl(e.target.value)}
                  placeholder="https://webhook.site/... or Discord URL"
                  className="w-full rounded-md border border-zinc-800 bg-[#09090b] px-3 py-2 font-mono text-xs text-zinc-100 placeholder:text-zinc-600 focus:border-zinc-600 focus:outline-none"
                />
              </div>
            </div>

            <div className="flex items-center justify-between gap-3 border-t border-zinc-800/80 pt-4">
              <span className="inline-flex items-center gap-1.5 text-xs text-zinc-500">
                <ShieldCheck className="h-3.5 w-3.5 text-emerald-500/80" />
                Applies live RAG + Policy Gate guardrails
              </span>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={onClose}
                  className="rounded-md border border-zinc-800 bg-zinc-900 px-3.5 py-2 text-xs font-medium text-zinc-300 transition hover:border-zinc-700 hover:text-zinc-100"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={busy}
                  className="inline-flex items-center gap-2 rounded-md bg-zinc-100 px-4 py-2 text-xs font-semibold text-zinc-950 transition hover:bg-white disabled:cursor-not-allowed disabled:opacity-60"
                >
                  {submittingId === "custom" ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  ) : (
                    <Zap className="h-3.5 w-3.5" />
                  )}
                  <span>Submit Ticket</span>
                </button>
              </div>
            </div>
          </form>
        </div>
      </div>
    </div>
  );
}

export function SimulateTicketModal() {
  const { isSimulatorOpen, closeSimulator } = useOps();

  if (!isSimulatorOpen) {
    return null;
  }

  return <SimulateModalContent onClose={closeSimulator} />;
}
