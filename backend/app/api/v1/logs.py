"""Delivery audit logs and webhook replay endpoints."""

from __future__ import annotations

import asyncio
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.api.v1.deps import (
    get_action_dispatcher,
    get_triage_repository,
    serialize_delivery,
)
from app.models.schemas import DeliveryStatus, WebhookDeliveryOut
from app.services.dispatcher import ActionDispatcher
from app.services.repositories import TriageRepository

router = APIRouter(prefix="/logs", tags=["logs"])


@router.get(
    "/deliveries",
    response_model=list[WebhookDeliveryOut],
    summary="List recent outbound webhook and SMTP deliveries",
)
async def list_deliveries(
    delivery_status: DeliveryStatus | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=200),
    repository: TriageRepository = Depends(get_triage_repository),
) -> list[WebhookDeliveryOut]:
    """Return recent delivery audit records ordered by `last_attempt_at desc`."""
    rows = await asyncio.to_thread(
        repository.list_deliveries,
        status=delivery_status,
        limit=limit,
    )
    return [serialize_delivery(row) for row in rows]


@router.post(
    "/deliveries/{delivery_id}/replay",
    response_model=WebhookDeliveryOut,
    summary="Replay a previously recorded webhook delivery",
)
async def replay_delivery(
    delivery_id: UUID,
    dispatcher: ActionDispatcher = Depends(get_action_dispatcher),
) -> WebhookDeliveryOut:
    """Re-send a stored delivery payload and return the updated delivery audit record."""
    updated = await dispatcher.replay_delivery(str(delivery_id))
    if updated is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Delivery '{delivery_id}' not found.",
        )
    return serialize_delivery(updated)
