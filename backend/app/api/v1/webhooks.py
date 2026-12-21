"""Authenticated inbound webhook ticket ingestion endpoint."""

from __future__ import annotations

import asyncio
import hmac

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, status

from app.api.v1.deps import (
    get_app_settings,
    get_triage_pipeline,
    get_triage_repository,
    serialize_ticket,
)
from app.core.config import Settings
from app.models.schemas import TicketCreate, TicketOut
from app.services.pipeline import TriagePipeline
from app.services.repositories import TriageRepository

router = APIRouter(prefix="/webhooks", tags=["webhooks"])


@router.post(
    "/ingest",
    response_model=TicketOut,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Ingest a ticket via authenticated inbound webhook",
)
async def ingest_webhook_ticket(
    payload: TicketCreate,
    background_tasks: BackgroundTasks,
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
    settings: Settings = Depends(get_app_settings),
    repository: TriageRepository = Depends(get_triage_repository),
    pipeline: TriagePipeline = Depends(get_triage_pipeline),
) -> TicketOut:
    """Validate `X-API-Key`, persist a webhook-sourced ticket, and queue background triage."""
    if not x_api_key or not hmac.compare_digest(x_api_key, settings.webhook_api_key):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing X-API-Key header.",
        )

    record = {
        "source": "webhook",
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
