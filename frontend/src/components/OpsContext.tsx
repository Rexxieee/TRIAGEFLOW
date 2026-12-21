"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { api } from "@/lib/api";

export type ToastVariant = "success" | "error" | "info" | "warning";

export interface ToastItem {
  id: string;
  title: string;
  description?: string;
  variant: ToastVariant;
}

export type HealthState = "checking" | "online" | "offline";

interface OpsContextValue {
  selectedTicketId: string | null;
  openTicketDrawer: (ticketId: string) => void;
  closeTicketDrawer: () => void;
  isSimulatorOpen: boolean;
  openSimulator: () => void;
  closeSimulator: () => void;
  refreshTick: number;
  triggerRefresh: () => void;
  healthStatus: HealthState;
  recheckHealth: () => Promise<void>;
  toasts: ToastItem[];
  pushToast: (toast: Omit<ToastItem, "id">) => void;
  dismissToast: (id: string) => void;
}

const OpsContext = createContext<OpsContextValue | null>(null);

export function OpsProvider({ children }: { children: ReactNode }) {
  const [selectedTicketId, setSelectedTicketId] = useState<string | null>(null);
  const [isSimulatorOpen, setIsSimulatorOpen] = useState(false);
  const [refreshTick, setRefreshTick] = useState(0);
  const [healthStatus, setHealthStatus] = useState<HealthState>("checking");
  const [toasts, setToasts] = useState<ToastItem[]>([]);

  const recheckHealth = useCallback(async () => {
    try {
      const res = await api.health();
      setHealthStatus(res.status === "ok" ? "online" : "offline");
    } catch {
      setHealthStatus("offline");
    }
  }, []);

  useEffect(() => {
    let active = true;
    const pollHealth = async () => {
      try {
        const res = await api.health();
        if (active) {
          setHealthStatus(res.status === "ok" ? "online" : "offline");
        }
      } catch {
        if (active) {
          setHealthStatus("offline");
        }
      }
    };

    void pollHealth();
    const interval = window.setInterval(() => {
      void pollHealth();
    }, 15000);

    return () => {
      active = false;
      window.clearInterval(interval);
    };
  }, []);

  const openTicketDrawer = useCallback((ticketId: string) => {
    setSelectedTicketId(ticketId);
  }, []);

  const closeTicketDrawer = useCallback(() => {
    setSelectedTicketId(null);
  }, []);

  const openSimulator = useCallback(() => {
    setIsSimulatorOpen(true);
  }, []);

  const closeSimulator = useCallback(() => {
    setIsSimulatorOpen(false);
  }, []);

  const triggerRefresh = useCallback(() => {
    setRefreshTick((prev) => prev + 1);
    void recheckHealth();
  }, [recheckHealth]);

  const dismissToast = useCallback((id: string) => {
    setToasts((prev) => prev.filter((item) => item.id !== id));
  }, []);

  const pushToast = useCallback(
    (toast: Omit<ToastItem, "id">) => {
      const id = `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
      setToasts((prev) => [...prev.slice(-3), { ...toast, id }]);
      window.setTimeout(() => {
        setToasts((prev) => prev.filter((item) => item.id !== id));
      }, 4500);
    },
    []
  );

  const value = useMemo<OpsContextValue>(
    () => ({
      selectedTicketId,
      openTicketDrawer,
      closeTicketDrawer,
      isSimulatorOpen,
      openSimulator,
      closeSimulator,
      refreshTick,
      triggerRefresh,
      healthStatus,
      recheckHealth,
      toasts,
      pushToast,
      dismissToast,
    }),
    [
      selectedTicketId,
      openTicketDrawer,
      closeTicketDrawer,
      isSimulatorOpen,
      openSimulator,
      closeSimulator,
      refreshTick,
      triggerRefresh,
      healthStatus,
      recheckHealth,
      toasts,
      pushToast,
      dismissToast,
    ]
  );

  return <OpsContext.Provider value={value}>{children}</OpsContext.Provider>;
}

export function useOps(): OpsContextValue {
  const ctx = useContext(OpsContext);
  if (!ctx) {
    throw new Error("useOps must be used inside <OpsProvider>.");
  }
  return ctx;
}
