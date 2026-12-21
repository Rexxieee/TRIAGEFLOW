"""Ticket submission, listing, inspection, and human-in-the-loop approval endpoints."""

from __future__ import annotations

import asyncio
import time
from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Body, Depends, HTTPException, Query, status

from app.api.v1.deps import (
    get_action_dispatcher,
    get_triage_pipeline,
    get_triage_repository,
    serialize_ticket,
    serialize_ticket_detail,
)
from app.core.rate_limit import enforce_ticket_rate_limit
from app.models.schemas import (
    TicketApproveRequest,
    TicketCategory,
    TicketCreate,
    TicketDetailOut,
    TicketOut,
    TicketPriority,
    TicketStatus,
)
from app.services.dispatcher import ActionDispatcher
from app.services.pipeline import TriagePipeline
from app.services.repositories import TriageRepository

router = APIRouter(prefix="/tickets", tags=["tickets"])


@router.post(
    "",
    response_model=TicketOut,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(enforce_ticket_rate_limit)],
    summary="Submit a support ticket for automated background triage",
)
async def create_ticket(
    payload: TicketCreate,
    background_tasks: BackgroundTasks,
    repository: TriageRepository = Depends(get_triage_repository),
    pipeline: TriagePipeline = Depends(get_triage_pipeline),
) -> TicketOut:
    """Persist a pending ticket and enqueue asynchronous triage execution."""
    record = {
        "source": payload.source,
        "external_ref": payload.external_ref,
        "subject": payload.subject,
        "body": payload.body,
        "requester_email": str(payload.requester_email) if payload.requester_email else None,
        "status": "pending",
        "citations": [],
    }
    created = await asyncio.to_thread(repository.create_ticket, record)
    background_tasks.add_task(pipeline.process_ticket, str(created["id"]), payload.webhook_url)
    return serialize_ticket(created)


@router.get(
    "",
    response_model=list[TicketOut],
    summary="List support tickets with optional filters",
)
async def list_tickets(
    ticket_status: TicketStatus | None = Query(default=None, alias="status"),
    priority: TicketPriority | None = Query(default=None),
    category: TicketCategory | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    repository: TriageRepository = Depends(get_triage_repository),
) -> list[TicketOut]:
    """List tickets ordered by `created_at desc`."""
    rows = await asyncio.to_thread(
        repository.list_tickets,
        status=ticket_status,
        priority=priority,
        category=category,
        limit=limit,
    )
    return [serialize_ticket(row) for row in rows]


@router.get(
    "/{ticket_id}",
    response_model=TicketDetailOut,
    summary="Get full ticket detail including workflow trace and delivery logs",
)
async def get_ticket_detail(
    ticket_id: UUID,
    repository: TriageRepository = Depends(get_triage_repository),
) -> TicketDetailOut:
    """Fetch a single ticket along with its ordered workflow_runs and webhook_deliveries."""
    tid = str(ticket_id)
    ticket_row = await asyncio.to_thread(repository.get_ticket, tid)
    if ticket_row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Ticket '{ticket_id}' not found.",
        )

    runs = await asyncio.to_thread(repository.list_workflow_runs_for_ticket, tid)
    deliveries = await asyncio.to_thread(repository.list_deliveries_for_ticket, tid)
    return serialize_ticket_detail(ticket_row, runs, deliveries)


@router.post(
    "/{ticket_id}/approve",
    response_model=TicketDetailOut,
    summary="Human-in-the-loop approval and closure for a ticket",
)
async def approve_ticket(
    ticket_id: UUID,
    payload: TicketApproveRequest = Body(default_factory=TicketApproveRequest),
    repository: TriageRepository = Depends(get_triage_repository),
    dispatcher: ActionDispatcher = Depends(get_action_dispatcher),
) -> TicketDetailOut:
    """Close a ticket with a human-approved reply and optionally dispatch outbound actions."""
    tid = str(ticket_id)
    ticket_row = await asyncio.to_thread(repository.get_ticket, tid)
    if ticket_row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Ticket '{ticket_id}' not found.",
        )

    final_reply = (
        payload.final_reply
        if payload.final_reply is not None
        else str(ticket_row.get("draft_reply") or "")
    )
    now_iso = datetime.now(timezone.utc).isoformat()
    updated_ticket = await asyncio.to_thread(
        repository.update_ticket,
        tid,
        {
            "status": "closed",
            "final_reply": final_reply,
            "updated_at": now_iso,
        },
    )
    if updated_ticket is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Ticket '{ticket_id}' not found.",
        )

    await asyncio.to_thread(
        repository.create_workflow_run,
        {
            "ticket_id": tid,
            "step_name": "human_approved",
            "status": "success",
            "latency_ms": 0,
            "details": {
                "dispatch_action": payload.dispatch_action,
                "custom_reply_provided": payload.final_reply is not None,
            },
            "error_message": None,
        },
    )

    if payload.dispatch_action:
        dispatch_start = time.perf_counter()
        deliveries = await dispatcher.dispatch(
            ticket=updated_ticket,
            reply_text=final_reply,
            webhook_url=payload.webhook_url,
            event_type="ticket.human_approved",
        )
        latency_ms = max(0, int((time.perf_counter() - dispatch_start) * 1000))
        failed = [d for d in deliveries if d.get("status") == "failed"]
        step_status = "failed" if failed else ("success" if deliveries else "skipped")
        err_msg = (
            "; ".join(str(d.get("error_message") or "Delivery failed") for d in failed)
            if failed
            else None
        )
        await asyncio.to_thread(
            repository.create_workflow_run,
            {
                "ticket_id": tid,
                "step_name": "action_dispatch",
                "status": step_status,
                "latency_ms": latency_ms,
                "details": {
                    "trigger": "human_approved",
                    "delivery_count": len(deliveries),
                    "delivery_ids": [str(d["id"]) for d in deliveries],
                    "statuses": [str(d["status"]) for d in deliveries],
                },
                "error_message": err_msg,
            },
        )

    runs = await asyncio.to_thread(repository.list_workflow_runs_for_ticket, tid)
    deliveries_list = await asyncio.to_thread(repository.list_deliveries_for_ticket, tid)
    return serialize_ticket_detail(updated_ticket, runs, deliveries_list)
