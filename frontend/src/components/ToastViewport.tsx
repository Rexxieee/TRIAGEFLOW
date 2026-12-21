"use client";

import { AlertTriangle, CheckCircle2, Info, X, XCircle } from "lucide-react";
import { useOps, type ToastVariant } from "@/components/OpsContext";

const VARIANT_STYLES: Record<
  ToastVariant,
  { border: string; icon: typeof CheckCircle2; iconClass: string }
> = {
  success: {
    border: "border-emerald-500/30 bg-[#111114]/95",
    icon: CheckCircle2,
    iconClass: "text-emerald-400",
  },
  error: {
    border: "border-rose-500/40 bg-[#111114]/95",
    icon: XCircle,
    iconClass: "text-rose-400",
  },
  warning: {
    border: "border-amber-500/40 bg-[#111114]/95",
    icon: AlertTriangle,
    iconClass: "text-amber-400",
  },
  info: {
    border: "border-blue-500/30 bg-[#111114]/95",
    icon: Info,
    iconClass: "text-blue-400",
  },
};

export function ToastViewport() {
  const { toasts, dismissToast } = useOps();

  if (toasts.length === 0) {
    return null;
  }

  return (
    <div
      aria-live="polite"
      className="pointer-events-none fixed right-4 bottom-4 z-50 flex w-full max-w-sm flex-col gap-2.5"
    >
      {toasts.map((toast) => {
        const cfg = VARIANT_STYLES[toast.variant];
        const Icon = cfg.icon;
        return (
          <div
            key={toast.id}
            className={`pointer-events-auto flex items-start gap-3 rounded-lg border px-3.5 py-3 shadow-xl backdrop-blur ${cfg.border}`}
          >
            <Icon className={`mt-0.5 h-4 w-4 shrink-0 ${cfg.iconClass}`} />
            <div className="min-w-0 flex-1">
              <p className="text-sm font-medium text-zinc-100">{toast.title}</p>
              {toast.description && (
                <p className="mt-0.5 text-xs leading-relaxed text-zinc-400">
                  {toast.description}
                </p>
              )}
            </div>
            <button
              type="button"
              onClick={() => dismissToast(toast.id)}
              aria-label="Dismiss notification"
              className="rounded p-0.5 text-zinc-500 transition hover:bg-zinc-800 hover:text-zinc-200"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
        );
      })}
    </div>
  );
}
