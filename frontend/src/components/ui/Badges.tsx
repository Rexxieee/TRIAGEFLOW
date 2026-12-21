"use client";

import type {
  DeliveryChannel,
  DeliveryStatus,
  TicketCategory,
  TicketPriority,
  TicketSource,
  TicketStatus,
} from "@/types/triage";

const STATUS_STYLES: Record<
  TicketStatus,
  { label: string; classes: string; pulse?: boolean }
> = {
  auto_resolved: {
    label: "Auto-Resolved",
    classes: "bg-emerald-500/15 text-emerald-400 border-emerald-500/30",
  },
  escalated: {
    label: "Escalated",
    classes: "bg-amber-500/15 text-amber-400 border-amber-500/30",
  },
  pending: {
    label: "Pending",
    classes: "bg-blue-500/15 text-blue-400 border-blue-500/30",
    pulse: true,
  },
  processing: {
    label: "Processing",
    classes: "bg-blue-500/15 text-blue-400 border-blue-500/30",
    pulse: true,
  },
  closed: {
    label: "Closed",
    classes: "bg-zinc-500/15 text-zinc-300 border-zinc-700",
  },
};

export function StatusBadge({ status }: { status: TicketStatus }) {
  const cfg = STATUS_STYLES[status];
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-md border px-2 py-0.5 text-xs font-medium whitespace-nowrap ${cfg.classes}`}
    >
      {cfg.pulse && (
        <span className="h-1.5 w-1.5 rounded-full bg-blue-400 animate-pulse" />
      )}
      {cfg.label}
    </span>
  );
}

const PRIORITY_STYLES: Record<TicketPriority, { label: string; classes: string }> = {
  critical: {
    label: "Critical",
    classes: "bg-rose-500/15 text-rose-400 border-rose-500/30 font-semibold",
  },
  high: {
    label: "High",
    classes: "bg-orange-500/15 text-orange-400 border-orange-500/30",
  },
  medium: {
    label: "Medium",
    classes: "bg-sky-500/15 text-sky-400 border-sky-500/30",
  },
  low: {
    label: "Low",
    classes: "bg-zinc-800/80 text-zinc-400 border-zinc-700/80",
  },
};

export function PriorityBadge({ priority }: { priority: TicketPriority | null }) {
  if (!priority) {
    return (
      <span className="inline-flex items-center rounded-md border border-zinc-800 bg-zinc-900 px-2 py-0.5 font-mono text-xs text-zinc-500">
        —
      </span>
    );
  }
  const cfg = PRIORITY_STYLES[priority];
  return (
    <span
      className={`inline-flex items-center rounded-md border px-2 py-0.5 text-xs font-medium whitespace-nowrap ${cfg.classes}`}
    >
      {cfg.label}
    </span>
  );
}

export function CategoryBadge({ category }: { category: TicketCategory | null }) {
  if (!category) {
    return <span className="font-mono text-xs text-zinc-500">—</span>;
  }
  return (
    <span className="inline-flex items-center rounded-md border border-zinc-800 bg-zinc-900/90 px-2 py-0.5 text-xs font-medium capitalize text-zinc-300">
      {category}
    </span>
  );
}

const SOURCE_LABELS: Record<TicketSource, string> = {
  web: "web",
  webhook: "webhook",
  simulator: "simulator",
};

export function SourceBadge({ source }: { source: TicketSource }) {
  const accent =
    source === "simulator"
      ? "border-violet-500/30 bg-violet-500/10 text-violet-300"
      : source === "webhook"
        ? "border-cyan-500/30 bg-cyan-500/10 text-cyan-300"
        : "border-zinc-700/80 bg-zinc-800/70 text-zinc-300";

  return (
    <span
      className={`inline-flex items-center rounded border px-1.5 py-0.5 font-mono text-[11px] ${accent}`}
    >
      {SOURCE_LABELS[source]}
    </span>
  );
}

export function DeliveryStatusBadge({ status }: { status: DeliveryStatus }) {
  const map: Record<DeliveryStatus, string> = {
    delivered: "bg-emerald-500/15 text-emerald-400 border-emerald-500/30",
    failed: "bg-rose-500/15 text-rose-400 border-rose-500/30",
    pending: "bg-blue-500/15 text-blue-400 border-blue-500/30",
  };
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-md border px-2 py-0.5 text-xs font-medium capitalize ${map[status]}`}
    >
      {status === "pending" && (
        <span className="h-1.5 w-1.5 rounded-full bg-blue-400 animate-pulse" />
      )}
      {status}
    </span>
  );
}

export function ChannelBadge({ channel }: { channel: DeliveryChannel }) {
  const style =
    channel === "webhook"
      ? "border-cyan-500/30 bg-cyan-500/10 text-cyan-300"
      : "border-indigo-500/30 bg-indigo-500/10 text-indigo-300";
  return (
    <span
      className={`inline-flex items-center rounded border px-2 py-0.5 font-mono text-[11px] uppercase tracking-wider ${style}`}
    >
      {channel}
    </span>
  );
}

export function HttpStatusBadge({ code }: { code: number | null }) {
  if (code === null) {
    return <span className="font-mono text-xs text-zinc-500">—</span>;
  }
  const style =
    code >= 200 && code < 300
      ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-400"
      : code >= 400 && code < 500
        ? "border-amber-500/30 bg-amber-500/10 text-amber-400"
        : "border-rose-500/30 bg-rose-500/10 text-rose-400";
  return (
    <span
      className={`inline-flex items-center rounded border px-1.5 py-0.5 font-mono text-xs ${style}`}
    >
      {code}
    </span>
  );
}

export function CompactConfidenceMeter({
  confidence,
}: {
  confidence: number | null;
}) {
  if (confidence === null) {
    return <span className="font-mono text-xs text-zinc-500">—</span>;
  }
  const pct = Math.round(Math.max(0, Math.min(1, confidence)) * 100);
  const barColor =
    pct >= 80
      ? "bg-emerald-400"
      : pct >= 55
        ? "bg-amber-400"
        : "bg-rose-400";
  return (
    <div className="flex items-center gap-2">
      <div className="h-1.5 w-14 overflow-hidden rounded-full bg-zinc-800">
        <div
          className={`h-full rounded-full transition-all ${barColor}`}
          style={{ width: `${pct}%` }}
        />
      </div>
      <span className="font-mono text-xs text-zinc-300">{pct}%</span>
    </div>
  );
}
