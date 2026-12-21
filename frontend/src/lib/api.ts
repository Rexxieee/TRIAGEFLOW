import type {
  DashboardMetricsOut,
  DeliveryStatus,
  HealthResponse,
  KBDeleteResponse,
  KBDocumentListResponse,
  KBIngestRequest,
  KBIngestResponse,
  KBSearchRequest,
  KBSearchResponse,
  TicketApproveRequest,
  TicketCategory,
  TicketCreate,
  TicketDetailOut,
  TicketOut,
  TicketPriority,
  TicketStatus,
  WebhookDeliveryOut,
} from "@/types/triage";

const RAW_API_URL =
  process.env.NEXT_PUBLIC_API_URL !== undefined
    ? process.env.NEXT_PUBLIC_API_URL
    : process.env.NODE_ENV === "development"
      ? "http://localhost:8000"
      : "";
export const API_BASE_URL = RAW_API_URL.replace(/\/+$/, "");

export class ApiError extends Error {
  readonly status: number;
  readonly isOffline: boolean;
  readonly isRateLimited: boolean;
  readonly retryAfterSeconds?: number;

  constructor(
    message: string,
    options: {
      status: number;
      isOffline?: boolean;
      isRateLimited?: boolean;
      retryAfterSeconds?: number;
    }
  ) {
    super(message);
    this.name = "ApiError";
    this.status = options.status;
    this.isOffline = Boolean(options.isOffline);
    this.isRateLimited = Boolean(options.isRateLimited);
    this.retryAfterSeconds = options.retryAfterSeconds;
  }
}

function extractErrorDetail(payload: unknown): string | null {
  if (!payload || typeof payload !== "object") {
    return null;
  }
  const record = payload as Record<string, unknown>;
  const detail = record.detail;
  if (typeof detail === "string" && detail.trim()) {
    return detail.trim();
  }
  if (Array.isArray(detail)) {
    const messages = detail
      .map((item) => {
        if (item && typeof item === "object") {
          const entry = item as Record<string, unknown>;
          const loc = Array.isArray(entry.loc)
            ? entry.loc.filter((part) => part !== "body").join(".")
            : "";
          const msg = typeof entry.msg === "string" ? entry.msg : "";
          return loc && msg ? `${loc}: ${msg}` : msg;
        }
        return "";
      })
      .filter(Boolean);
    if (messages.length > 0) {
      return messages.join("; ");
    }
  }
  return null;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const url = `${API_BASE_URL}${path}`;
  let response: Response;

  try {
    response = await fetch(url, {
      ...init,
      headers: {
        ...(init?.body ? { "Content-Type": "application/json" } : {}),
        ...(init?.headers || {}),
      },
      cache: "no-store",
    });
  } catch {
    throw new ApiError(
      `Cannot reach TriageFlow API at ${API_BASE_URL}. Ensure the FastAPI server is running.`,
      { status: 0, isOffline: true }
    );
  }

  let data: unknown = null;
  const contentType = response.headers.get("content-type") || "";
  if (contentType.includes("application/json")) {
    try {
      data = await response.json();
    } catch {
      data = null;
    }
  }

  if (!response.ok) {
    if (response.status === 429) {
      const retryHeader = response.headers.get("retry-after");
      const retryAfterSeconds = retryHeader ? Number.parseInt(retryHeader, 10) : undefined;
      const retryHint =
        retryAfterSeconds && Number.isFinite(retryAfterSeconds)
          ? ` Please retry in ${retryAfterSeconds}s.`
          : " Please wait a moment before submitting another ticket.";
      throw new ApiError(
        `Hourly sandbox rate limit reached.${retryHint}`,
        {
          status: 429,
          isRateLimited: true,
          retryAfterSeconds:
            retryAfterSeconds && Number.isFinite(retryAfterSeconds)
              ? retryAfterSeconds
              : undefined,
        }
      );
    }

    const detail =
      extractErrorDetail(data) ||
      `Request failed with HTTP ${response.status} (${response.statusText || "Error"}).`;
    throw new ApiError(detail, { status: response.status });
  }

  return data as T;
}

export function getErrorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    return error.message;
  }
  if (error instanceof Error) {
    return error.message;
  }
  return "An unexpected error occurred.";
}

export const api = {
  health(): Promise<HealthResponse> {
    return request<HealthResponse>("/api/v1/health");
  },

  getMetrics(): Promise<DashboardMetricsOut> {
    return request<DashboardMetricsOut>("/api/v1/metrics");
  },

  listTickets(params?: {
    status?: TicketStatus;
    priority?: TicketPriority;
    category?: TicketCategory;
    limit?: number;
  }): Promise<TicketOut[]> {
    const query = new URLSearchParams();
    if (params?.status) query.set("status", params.status);
    if (params?.priority) query.set("priority", params.priority);
    if (params?.category) query.set("category", params.category);
    if (params?.limit) query.set("limit", String(params.limit));
    const qs = query.toString();
    return request<TicketOut[]>(`/api/v1/tickets${qs ? `?${qs}` : ""}`);
  },

  getTicketDetail(ticketId: string): Promise<TicketDetailOut> {
    return request<TicketDetailOut>(`/api/v1/tickets/${encodeURIComponent(ticketId)}`);
  },

  createTicket(payload: TicketCreate): Promise<TicketOut> {
    return request<TicketOut>("/api/v1/tickets", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  approveTicket(
    ticketId: string,
    payload: TicketApproveRequest
  ): Promise<TicketDetailOut> {
    return request<TicketDetailOut>(
      `/api/v1/tickets/${encodeURIComponent(ticketId)}/approve`,
      {
        method: "POST",
        body: JSON.stringify(payload),
      }
    );
  },

  ingestKB(payload: KBIngestRequest): Promise<KBIngestResponse> {
    return request<KBIngestResponse>("/api/v1/kb/ingest", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  listKBDocuments(): Promise<KBDocumentListResponse> {
    return request<KBDocumentListResponse>("/api/v1/kb/documents");
  },

  deleteKBDocument(docId: string): Promise<KBDeleteResponse> {
    return request<KBDeleteResponse>(
      `/api/v1/kb/documents/${encodeURIComponent(docId)}`,
      {
        method: "DELETE",
      }
    );
  },

  searchKB(payload: KBSearchRequest): Promise<KBSearchResponse> {
    return request<KBSearchResponse>("/api/v1/kb/search", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  listDeliveries(params?: {
    status?: DeliveryStatus;
    limit?: number;
  }): Promise<WebhookDeliveryOut[]> {
    const query = new URLSearchParams();
    if (params?.status) query.set("status", params.status);
    if (params?.limit) query.set("limit", String(params.limit));
    const qs = query.toString();
    return request<WebhookDeliveryOut[]>(
      `/api/v1/logs/deliveries${qs ? `?${qs}` : ""}`
    );
  },

  replayDelivery(deliveryId: string): Promise<WebhookDeliveryOut> {
    return request<WebhookDeliveryOut>(
      `/api/v1/logs/deliveries/${encodeURIComponent(deliveryId)}/replay`,
      {
        method: "POST",
      }
    );
  },
};
