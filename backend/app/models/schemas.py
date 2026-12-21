"""Pydantic v2 request and response schemas for TriageFlow."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field, field_validator

# ---------------------------------------------------------------------------
# Phase 1: Health & Knowledge Base Schemas
# ---------------------------------------------------------------------------


class HealthResponse(BaseModel):
    """Health check response payload."""

    status: str = "ok"
    service: str = "triageflow-api"


class KBIngestRequest(BaseModel):
    """Request payload for ingesting a Knowledge Base document."""

    doc_title: str = Field(..., min_length=1, max_length=500, description="Title of the document")
    content: str = Field(..., min_length=1, description="Markdown or plain-text document body")
    metadata: dict[str, Any] = Field(default_factory=dict, description="Optional arbitrary metadata")

    @field_validator("doc_title")
    @classmethod
    def validate_doc_title(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("doc_title must not be blank.")
        return stripped

    @field_validator("content")
    @classmethod
    def validate_content(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("content must not be empty or whitespace-only.")
        return value


class KBIngestResponse(BaseModel):
    """Response payload returned after ingesting a Knowledge Base document."""

    doc_id: UUID
    doc_title: str
    chunk_count: int = Field(..., ge=1)


class KBDocumentSummary(BaseModel):
    """Summary metadata for a distinct Knowledge Base document."""

    doc_id: UUID
    doc_title: str
    chunk_count: int = Field(..., ge=1)
    created_at: datetime


class KBDocumentListResponse(BaseModel):
    """Response payload listing distinct ingested Knowledge Base documents."""

    documents: list[KBDocumentSummary]
    total: int = Field(..., ge=0)


class KBDeleteResponse(BaseModel):
    """Response payload confirming deletion of a Knowledge Base document."""

    doc_id: UUID
    deleted_chunks: int = Field(..., ge=0)


class KBSearchRequest(BaseModel):
    """Request payload for vector similarity search across Knowledge Base chunks."""

    query: str = Field(..., min_length=1, description="Search query text")
    match_threshold: float = Field(default=0.70, ge=0.0, le=1.0)
    match_count: int = Field(default=4, ge=1, le=50)

    @field_validator("query")
    @classmethod
    def validate_query(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("query must not be empty or whitespace-only.")
        return stripped


class KBSearchResult(BaseModel):
    """Single ranked Knowledge Base chunk match."""

    id: UUID
    doc_id: UUID
    doc_title: str
    content: str
    similarity: float


class KBSearchResponse(BaseModel):
    """Response payload containing ranked vector search matches."""

    query: str
    results: list[KBSearchResult]
    total: int = Field(..., ge=0)


# ---------------------------------------------------------------------------
# Phase 2: Triage, Tickets, Workflow Runs, Deliveries & Metrics Schemas
# ---------------------------------------------------------------------------

TicketSource = Literal["web", "webhook", "simulator"]
TicketCategory = Literal["billing", "access", "bug", "network", "general"]
TicketPriority = Literal["low", "medium", "high", "critical"]
TicketStatus = Literal["pending", "processing", "auto_resolved", "escalated", "closed"]
RecommendedAction = Literal["auto_reply", "escalate_human", "trigger_webhook"]
WorkflowStepStatus = Literal["started", "success", "failed", "skipped"]
DeliveryChannel = Literal["webhook", "smtp"]
DeliveryStatus = Literal["pending", "delivered", "failed"]


class TriageDecision(BaseModel):
    """Structured triage decision returned by the AI triage agent."""

    category: TicketCategory
    priority: TicketPriority
    confidence: float = Field(..., ge=0.0, le=1.0)
    draft_reply: str = Field(..., min_length=1)
    citations: list[str] = Field(default_factory=list)
    recommended_action: RecommendedAction
    reasoning: str = Field(..., min_length=1)


class TicketCreate(BaseModel):
    """Request payload for creating a support ticket."""

    subject: str = Field(..., min_length=1, max_length=500)
    body: str = Field(..., min_length=1)
    requester_email: EmailStr | None = None
    source: TicketSource = "web"
    external_ref: str | None = Field(default=None, max_length=255)
    webhook_url: str | None = None

    @field_validator("subject")
    @classmethod
    def validate_subject(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("subject must not be blank.")
        return stripped

    @field_validator("body")
    @classmethod
    def validate_body(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("body must not be blank.")
        return stripped

    @field_validator("external_ref", "webhook_url", mode="before")
    @classmethod
    def normalize_optional_strings(cls, value: Any) -> Any:
        if isinstance(value, str):
            stripped = value.strip()
            return stripped if stripped else None
        return value

    @field_validator("webhook_url")
    @classmethod
    def validate_webhook_url(cls, value: str | None) -> str | None:
        if value is not None and not value.startswith(("http://", "https://")):
            raise ValueError("webhook_url must start with http:// or https://")
        return value


class TicketApproveRequest(BaseModel):
    """Request payload for human-in-the-loop approval of a ticket."""

    final_reply: str | None = None
    dispatch_action: bool = True
    webhook_url: str | None = None

    @field_validator("final_reply", "webhook_url", mode="before")
    @classmethod
    def normalize_optional_strings(cls, value: Any) -> Any:
        if isinstance(value, str):
            stripped = value.strip()
            return stripped if stripped else None
        return value

    @field_validator("webhook_url")
    @classmethod
    def validate_webhook_url(cls, value: str | None) -> str | None:
        if value is not None and not value.startswith(("http://", "https://")):
            raise ValueError("webhook_url must start with http:// or https://")
        return value


class WorkflowRunOut(BaseModel):
    """Serialized workflow pipeline step execution log."""

    id: UUID
    ticket_id: UUID
    step_name: str
    status: WorkflowStepStatus
    latency_ms: int = 0
    details: dict[str, Any] = Field(default_factory=dict)
    error_message: str | None = None
    created_at: datetime


class WebhookDeliveryOut(BaseModel):
    """Serialized outbound webhook or SMTP delivery audit record."""

    id: UUID
    ticket_id: UUID
    channel: DeliveryChannel
    target: str
    http_status: int | None = None
    status: DeliveryStatus
    attempt_count: int = 0
    payload: dict[str, Any] = Field(default_factory=dict)
    error_message: str | None = None
    last_attempt_at: datetime


class TicketOut(BaseModel):
    """Serialized support ticket record."""

    id: UUID
    source: TicketSource
    external_ref: str | None = None
    subject: str
    body: str
    requester_email: str | None = None
    category: TicketCategory | None = None
    priority: TicketPriority | None = None
    confidence: float | None = None
    status: TicketStatus
    escalation_reason: str | None = None
    draft_reply: str | None = None
    final_reply: str | None = None
    citations: list[str] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class TicketDetailOut(TicketOut):
    """Detailed ticket view including workflow execution trace and delivery audit log."""

    workflow_runs: list[WorkflowRunOut] = Field(default_factory=list)
    webhook_deliveries: list[WebhookDeliveryOut] = Field(default_factory=list)


class DashboardMetricsOut(BaseModel):
    """Aggregated operational KPIs across tickets, workflow runs, and deliveries."""

    total_tickets: int = Field(..., ge=0)
    pending_count: int = Field(..., ge=0)
    auto_resolved_count: int = Field(..., ge=0)
    escalated_count: int = Field(..., ge=0)
    closed_count: int = Field(..., ge=0)
    auto_resolution_rate: float = Field(..., ge=0.0, le=1.0)
    avg_triage_latency_ms: float = Field(..., ge=0.0)
    webhook_success_rate: float = Field(..., ge=0.0, le=1.0)
    category_breakdown: dict[str, int] = Field(default_factory=dict)
