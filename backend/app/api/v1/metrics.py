"""Operational KPI metrics endpoint."""

from __future__ import annotations

import asyncio
from collections import Counter

from fastapi import APIRouter, Depends

from app.api.v1.deps import get_triage_repository
from app.models.schemas import DashboardMetricsOut
from app.services.repositories import TriageRepository

router = APIRouter(prefix="/metrics", tags=["metrics"])


@router.get(
    "",
    response_model=DashboardMetricsOut,
    summary="Compute live operational KPIs across tickets, runs, and deliveries",
)
async def get_dashboard_metrics(
    repository: TriageRepository = Depends(get_triage_repository),
) -> DashboardMetricsOut:
    """Aggregate live metrics from tickets, workflow_runs, and webhook_deliveries."""
    tickets, runs, deliveries = await asyncio.gather(
        asyncio.to_thread(repository.list_all_tickets),
        asyncio.to_thread(repository.list_all_workflow_runs),
        asyncio.to_thread(repository.list_all_deliveries),
    )

    total_tickets = len(tickets)
    status_counts = Counter(str(row.get("status") or "") for row in tickets)
    pending_count = status_counts.get("pending", 0)
    auto_resolved_count = status_counts.get("auto_resolved", 0)
    escalated_count = status_counts.get("escalated", 0)
    closed_count = status_counts.get("closed", 0)

    auto_resolution_rate = (
        round(auto_resolved_count / total_tickets, 4) if total_tickets > 0 else 0.0
    )

    triage_latencies = [
        int(row.get("latency_ms") or 0)
        for row in runs
        if row.get("step_name") == "ai_triage"
    ]
    avg_triage_latency_ms = (
        round(sum(triage_latencies) / len(triage_latencies), 2)
        if triage_latencies
        else 0.0
    )

    webhook_rows = [row for row in deliveries if row.get("channel") == "webhook"]
    delivered_webhooks = sum(1 for row in webhook_rows if row.get("status") == "delivered")
    webhook_success_rate = (
        round(delivered_webhooks / len(webhook_rows), 4) if webhook_rows else 0.0
    )

    category_counts = Counter(
        str(row["category"]) for row in tickets if row.get("category") is not None
    )

    return DashboardMetricsOut(
        total_tickets=total_tickets,
        pending_count=pending_count,
        auto_resolved_count=auto_resolved_count,
        escalated_count=escalated_count,
        closed_count=closed_count,
        auto_resolution_rate=auto_resolution_rate,
        avg_triage_latency_ms=avg_triage_latency_ms,
        webhook_success_rate=webhook_success_rate,
        category_breakdown=dict(category_counts),
    )
