"""Shared FastAPI dependency factories and record serializers for v1 endpoints."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from fastapi import Depends, Request

from app.api.v1.knowledge import get_kb_service
from app.core.config import Settings, get_settings
from app.core.database import get_supabase_client
from app.models.schemas import (
    TicketDetailOut,
    TicketOut,
    WebhookDeliveryOut,
    WorkflowRunOut,
)
from app.services.dispatcher import ActionDispatcher
from app.services.in_memory import get_local_triage_repository
from app.services.kb_service import KnowledgeBaseService
from app.services.pipeline import TriagePipeline
from app.services.repositories import SupabaseTriageRepository, TriageRepository
from app.services.triage_agent import get_triage_provider


def get_app_settings(request: Request) -> Settings:
    """Return Settings attached to the FastAPI app state, falling back to `get_settings()`."""
    return getattr(request.app.state, "settings", None) or get_settings()


def get_triage_repository(
    settings: Settings = Depends(get_app_settings),
) -> TriageRepository:
    """Construct the configured `TriageRepository`."""
    if settings.storage_backend == "memory":
        return get_local_triage_repository()
    client = get_supabase_client(settings)
    return SupabaseTriageRepository(client)


def get_action_dispatcher(
    settings: Settings = Depends(get_app_settings),
    repository: TriageRepository = Depends(get_triage_repository),
) -> ActionDispatcher:
    """Construct the outbound webhook & SMTP `ActionDispatcher`."""
    return ActionDispatcher(
        repository=repository,
        default_webhook_url=settings.default_outbound_webhook_url,
        smtp_host=settings.smtp_host,
        smtp_port=settings.smtp_port,
        smtp_user=settings.smtp_user,
        smtp_password=settings.smtp_password,
        smtp_from=settings.smtp_from,
    )


def get_triage_pipeline(
    settings: Settings = Depends(get_app_settings),
    repository: TriageRepository = Depends(get_triage_repository),
    kb_service: KnowledgeBaseService = Depends(get_kb_service),
    dispatcher: ActionDispatcher = Depends(get_action_dispatcher),
) -> TriagePipeline:
    """Construct the full `TriagePipeline`."""
    triage_provider = get_triage_provider(settings)
    return TriagePipeline(
        repository=repository,
        kb_service=kb_service,
        triage_provider=triage_provider,
        dispatcher=dispatcher,
        confidence_threshold=settings.triage_confidence_threshold,
        kb_similarity_threshold=settings.kb_similarity_threshold,
    )


def _parse_datetime(value: Any) -> datetime:
    if isinstance(value, datetime):
        return value
    return datetime.fromisoformat(str(value).replace("Z", "+00:00"))


def serialize_ticket(row: dict[str, Any]) -> TicketOut:
    """Convert a raw repository ticket dict into `TicketOut`."""
    return TicketOut(
        id=UUID(str(row["id"])),
        source=row["source"],
        external_ref=row.get("external_ref"),
        subject=str(row["subject"]),
        body=str(row["body"]),
        requester_email=row.get("requester_email"),
        category=row.get("category"),
        priority=row.get("priority"),
        confidence=float(row["confidence"]) if row.get("confidence") is not None else None,
        status=row["status"],
        escalation_reason=row.get("escalation_reason"),
        draft_reply=row.get("draft_reply"),
        final_reply=row.get("final_reply"),
        citations=list(row.get("citations") or []),
        created_at=_parse_datetime(row["created_at"]),
        updated_at=_parse_datetime(row["updated_at"]),
    )


def serialize_workflow_run(row: dict[str, Any]) -> WorkflowRunOut:
    """Convert a raw repository workflow_run dict into `WorkflowRunOut`."""
    return WorkflowRunOut(
        id=UUID(str(row["id"])),
        ticket_id=UUID(str(row["ticket_id"])),
        step_name=str(row["step_name"]),
        status=row["status"],
        latency_ms=int(row.get("latency_ms") or 0),
        details=dict(row.get("details") or {}),
        error_message=row.get("error_message"),
        created_at=_parse_datetime(row["created_at"]),
    )


def serialize_delivery(row: dict[str, Any]) -> WebhookDeliveryOut:
    """Convert a raw repository webhook_delivery dict into `WebhookDeliveryOut`."""
    return WebhookDeliveryOut(
        id=UUID(str(row["id"])),
        ticket_id=UUID(str(row["ticket_id"])),
        channel=row["channel"],
        target=str(row["target"]),
        http_status=int(row["http_status"]) if row.get("http_status") is not None else None,
        status=row["status"],
        attempt_count=int(row.get("attempt_count") or 0),
        payload=dict(row.get("payload") or {}),
        error_message=row.get("error_message"),
        last_attempt_at=_parse_datetime(row["last_attempt_at"]),
    )


def serialize_ticket_detail(
    ticket_row: dict[str, Any],
    run_rows: list[dict[str, Any]],
    delivery_rows: list[dict[str, Any]],
) -> TicketDetailOut:
    """Convert a ticket with its workflow runs and deliveries into `TicketDetailOut`."""
    base = serialize_ticket(ticket_row)
    return TicketDetailOut(
        **base.model_dump(),
        workflow_runs=[serialize_workflow_run(row) for row in run_rows],
        webhook_deliveries=[serialize_delivery(row) for row in delivery_rows],
    )
