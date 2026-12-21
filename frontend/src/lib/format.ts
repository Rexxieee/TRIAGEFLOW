import type { TicketStatus } from "@/types/triage";

export function shortId(id: string): string {
  return id.slice(0, 8);
}

export function isActiveTicketStatus(status: TicketStatus): boolean {
  return status === "pending" || status === "processing";
}

export function formatPercent(value: number, decimals = 1): string {
  const clamped = Math.max(0, Math.min(1, value));
  return `${(clamped * 100).toFixed(decimals)}%`;
}

export function formatLatency(ms: number): string {
  if (ms >= 1000) {
    return `${(ms / 1000).toFixed(2)}s`;
  }
  return `${Math.round(ms)}ms`;
}

export function formatDateTime(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) {
    return iso;
  }
  return new Intl.DateTimeFormat("en-US", {
    month: "short",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: false,
  }).format(date);
}

export function formatRelativeTime(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) {
    return iso;
  }
  const diffSec = Math.floor((Date.now() - date.getTime()) / 1000);
  if (diffSec < 10) return "just now";
  if (diffSec < 60) return `${diffSec}s ago`;
  const diffMin = Math.floor(diffSec / 60);
  if (diffMin < 60) return `${diffMin}m ago`;
  const diffHr = Math.floor(diffMin / 60);
  if (diffHr < 24) return `${diffHr}h ago`;
  const diffDay = Math.floor(diffHr / 24);
  if (diffDay < 7) return `${diffDay}d ago`;
  return formatDateTime(iso);
}

const STEP_LABELS: Record<string, string> = {
  kb_retrieval: "KB Vector Retrieval",
  ai_triage: "Gemini AI Triage",
  policy_gate: "Deterministic Policy Gate",
  action_dispatch: "Outbound Action Dispatch",
  human_approved: "Human Review & Approval",
};

export function formatStepName(stepName: string): string {
  return STEP_LABELS[stepName] || stepName.replace(/_/g, " ");
}
