/**
 * TypeScript domain contracts aligned 1:1 with `backend/app/models/schemas.py`.
 */

// ---------------------------------------------------------------------------
// Health & Knowledge Base
// ---------------------------------------------------------------------------

export interface HealthResponse {
  status: string;
  service: string;
}

export interface KBIngestRequest {
  doc_title: string;
  content: string;
  metadata?: Record<string, unknown>;
}

export interface KBIngestResponse {
  doc_id: string;
  doc_title: string;
  chunk_count: number;
}

export interface KBDocumentSummary {
  doc_id: string;
  doc_title: string;
  chunk_count: number;
  created_at: string;
}

export interface KBDocumentListResponse {
  documents: KBDocumentSummary[];
  total: number;
}

export interface KBDeleteResponse {
  doc_id: string;
  deleted_chunks: number;
}

export interface KBSearchRequest {
  query: string;
  match_threshold?: number;
  match_count?: number;
}

export interface KBSearchResult {
  id: string;
  doc_id: string;
  doc_title: string;
  content: string;
  similarity: number;
}

export interface KBSearchResponse {
  query: string;
  results: KBSearchResult[];
  total: number;
}

// ---------------------------------------------------------------------------
// Tickets, Triage, Workflow Runs, Deliveries & Metrics
// ---------------------------------------------------------------------------

export type TicketSource = "web" | "webhook" | "simulator";
export type TicketCategory = "billing" | "access" | "bug" | "network" | "general";
export type TicketPriority = "low" | "medium" | "high" | "critical";
export type TicketStatus =
  | "pending"
  | "processing"
  | "auto_resolved"
  | "escalated"
  | "closed";
export type RecommendedAction = "auto_reply" | "escalate_human" | "trigger_webhook";
export type WorkflowStepStatus = "started" | "success" | "failed" | "skipped";
export type DeliveryChannel = "webhook" | "smtp";
export type DeliveryStatus = "pending" | "delivered" | "failed";

export interface TriageDecision {
  category: TicketCategory;
  priority: TicketPriority;
  confidence: number;
  draft_reply: string;
  citations: string[];
  recommended_action: RecommendedAction;
  reasoning: string;
}

export interface TicketCreate {
  subject: string;
  body: string;
  requester_email?: string | null;
  source?: TicketSource;
  external_ref?: string | null;
  webhook_url?: string | null;
}

export interface TicketApproveRequest {
  final_reply?: string | null;
  dispatch_action?: boolean;
  webhook_url?: string | null;
}

export interface WorkflowRunOut {
  id: string;
  ticket_id: string;
  step_name: string;
  status: WorkflowStepStatus;
  latency_ms: number;
  details: Record<string, unknown>;
  error_message: string | null;
  created_at: string;
}

export interface WebhookDeliveryOut {
  id: string;
  ticket_id: string;
  channel: DeliveryChannel;
  target: string;
  http_status: number | null;
  status: DeliveryStatus;
  attempt_count: number;
  payload: Record<string, unknown>;
  error_message: string | null;
  last_attempt_at: string;
}

export interface TicketOut {
  id: string;
  source: TicketSource;
  external_ref: string | null;
  subject: string;
  body: string;
  requester_email: string | null;
  category: TicketCategory | null;
  priority: TicketPriority | null;
  confidence: number | null;
  status: TicketStatus;
  escalation_reason: string | null;
  draft_reply: string | null;
  final_reply: string | null;
  citations: string[];
  created_at: string;
  updated_at: string;
}

export interface TicketDetailOut extends TicketOut {
  workflow_runs: WorkflowRunOut[];
  webhook_deliveries: WebhookDeliveryOut[];
}

export interface DashboardMetricsOut {
  total_tickets: number;
  pending_count: number;
  auto_resolved_count: number;
  escalated_count: number;
  closed_count: number;
  auto_resolution_rate: number;
  avg_triage_latency_ms: number;
  webhook_success_rate: number;
  category_breakdown: Record<string, number>;
}
