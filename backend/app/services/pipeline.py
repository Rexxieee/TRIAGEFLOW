"""End-to-end automated ticket triage orchestration pipeline."""

from __future__ import annotations

import asyncio
import time
from datetime import datetime, timezone
from typing import Any

from app.models.schemas import KBSearchRequest
from app.services.dispatcher import ActionDispatcher
from app.services.kb_service import KnowledgeBaseService
from app.services.policy_gate import evaluate_policy
from app.services.repositories import TriageRepository
from app.services.triage_agent import TriageProvider

AI_ERROR_ESCALATION_REASON = "AI triage error - safely routed to human review"


def _elapsed_ms(start: float) -> int:
    return max(0, int((time.perf_counter() - start) * 1000))


class TriagePipeline:
    """Orchestrates KB retrieval, AI triage, deterministic policy gating, and action dispatch."""

    def __init__(
        self,
        *,
        repository: TriageRepository,
        kb_service: KnowledgeBaseService,
        triage_provider: TriageProvider,
        dispatcher: ActionDispatcher,
        confidence_threshold: float = 0.80,
        kb_similarity_threshold: float = 0.72,
        kb_match_count: int = 4,
    ) -> None:
        self._repository = repository
        self._kb_service = kb_service
        self._triage_provider = triage_provider
        self._dispatcher = dispatcher
        self._confidence_threshold = confidence_threshold
        self._kb_similarity_threshold = kb_similarity_threshold
        self._kb_match_count = kb_match_count

    async def _log_step(
        self,
        *,
        ticket_id: str,
        step_name: str,
        status: str,
        latency_ms: int = 0,
        details: dict[str, Any] | None = None,
        error_message: str | None = None,
    ) -> dict[str, Any]:
        record = {
            "ticket_id": ticket_id,
            "step_name": step_name,
            "status": status,
            "latency_ms": latency_ms,
            "details": details or {},
            "error_message": error_message,
        }
        return await asyncio.to_thread(self._repository.create_workflow_run, record)

    async def process_ticket(
        self,
        ticket_id: str,
        webhook_url: str | None = None,
    ) -> dict[str, Any] | None:
        """Execute the full triage pipeline for a ticket, logging every step cleanly."""
        ticket = await asyncio.to_thread(self._repository.get_ticket, ticket_id)
        if ticket is None:
            return None

        # 1. Mark ticket as processing
        await asyncio.to_thread(
            self._repository.update_ticket,
            ticket_id,
            {
                "status": "processing",
                "updated_at": datetime.now(timezone.utc).isoformat(),
            },
        )

        subject = str(ticket["subject"])
        body = str(ticket["body"])

        # 2. Knowledge Base vector retrieval
        kb_start = time.perf_counter()
        matched_chunks: list[dict[str, Any]] = []
        relevant_chunks: list[dict[str, Any]] = []
        try:
            search_query = f"{subject}\n\n{body}"
            search_results = await self._kb_service.search(
                KBSearchRequest(
                    query=search_query,
                    match_threshold=0.0,
                    match_count=self._kb_match_count,
                )
            )
            matched_chunks = [
                {
                    "id": str(item.id),
                    "doc_id": str(item.doc_id),
                    "doc_title": item.doc_title,
                    "content": item.content,
                    "similarity": float(item.similarity),
                }
                for item in search_results
            ]
            relevant_chunks = [
                chunk
                for chunk in matched_chunks
                if chunk["similarity"] >= self._kb_similarity_threshold
            ]
            top_similarity = max(
                (chunk["similarity"] for chunk in matched_chunks),
                default=0.0,
            )
            await self._log_step(
                ticket_id=ticket_id,
                step_name="kb_retrieval",
                status="success",
                latency_ms=_elapsed_ms(kb_start),
                details={
                    "match_count": len(relevant_chunks),
                    "retrieved_count": len(matched_chunks),
                    "top_similarity": round(top_similarity, 4),
                    "doc_titles": [chunk["doc_title"] for chunk in relevant_chunks],
                },
            )
        except Exception as exc:  # noqa: BLE001
            await self._log_step(
                ticket_id=ticket_id,
                step_name="kb_retrieval",
                status="failed",
                latency_ms=_elapsed_ms(kb_start),
                details={"match_count": 0},
                error_message=str(exc),
            )
            matched_chunks = []
            relevant_chunks = []

        # 3. AI triage with fail-safe fallback
        triage_start = time.perf_counter()
        try:
            decision = await self._triage_provider.analyze(
                subject=subject,
                body=body,
                kb_chunks=relevant_chunks,
            )
            await self._log_step(
                ticket_id=ticket_id,
                step_name="ai_triage",
                status="success",
                latency_ms=_elapsed_ms(triage_start),
                details={
                    "category": decision.category,
                    "priority": decision.priority,
                    "confidence": decision.confidence,
                    "recommended_action": decision.recommended_action,
                    "citations": decision.citations,
                    "reasoning": decision.reasoning,
                },
            )
        except Exception as exc:  # noqa: BLE001
            await self._log_step(
                ticket_id=ticket_id,
                step_name="ai_triage",
                status="failed",
                latency_ms=_elapsed_ms(triage_start),
                details={"exception_type": type(exc).__name__},
                error_message=str(exc),
            )
            return await asyncio.to_thread(
                self._repository.update_ticket,
                ticket_id,
                {
                    "status": "escalated",
                    "escalation_reason": AI_ERROR_ESCALATION_REASON,
                    "updated_at": datetime.now(timezone.utc).isoformat(),
                },
            )

        # 4. Deterministic Policy Gate
        gate_start = time.perf_counter()
        policy_result = evaluate_policy(
            decision=decision,
            matched_chunks=matched_chunks,
            confidence_threshold=self._confidence_threshold,
            similarity_threshold=self._kb_similarity_threshold,
        )
        await self._log_step(
            ticket_id=ticket_id,
            step_name="policy_gate",
            status="success",
            latency_ms=_elapsed_ms(gate_start),
            details={
                "outcome": policy_result.status,
                "escalation_reason": policy_result.escalation_reason,
                "confidence": decision.confidence,
                "confidence_threshold": self._confidence_threshold,
                "max_similarity": round(policy_result.max_similarity, 4),
                "similarity_threshold": self._kb_similarity_threshold,
            },
        )

        # 5. Persist triage fields and status
        updated_ticket = await asyncio.to_thread(
            self._repository.update_ticket,
            ticket_id,
            {
                "category": decision.category,
                "priority": decision.priority,
                "confidence": decision.confidence,
                "status": policy_result.status,
                "escalation_reason": policy_result.escalation_reason,
                "draft_reply": decision.draft_reply,
                "citations": decision.citations,
                "updated_at": datetime.now(timezone.utc).isoformat(),
            },
        )

        # 6. Action dispatch on auto_resolved tickets
        if policy_result.status == "auto_resolved" and updated_ticket is not None:
            dispatch_start = time.perf_counter()
            try:
                deliveries = await self._dispatcher.dispatch(
                    ticket=updated_ticket,
                    reply_text=decision.draft_reply,
                    webhook_url=webhook_url,
                    event_type="ticket.auto_resolved",
                )
                failed = [d for d in deliveries if d.get("status") == "failed"]
                if not deliveries:
                    step_status = "skipped"
                    err_msg = None
                elif failed:
                    step_status = "failed"
                    err_msg = "; ".join(
                        str(d.get("error_message") or "Delivery failed") for d in failed
                    )
                else:
                    step_status = "success"
                    err_msg = None

                await self._log_step(
                    ticket_id=ticket_id,
                    step_name="action_dispatch",
                    status=step_status,
                    latency_ms=_elapsed_ms(dispatch_start),
                    details={
                        "delivery_count": len(deliveries),
                        "delivery_ids": [str(d["id"]) for d in deliveries],
                        "channels": [str(d["channel"]) for d in deliveries],
                        "statuses": [str(d["status"]) for d in deliveries],
                    },
                    error_message=err_msg,
                )
            except Exception as exc:  # noqa: BLE001
                await self._log_step(
                    ticket_id=ticket_id,
                    step_name="action_dispatch",
                    status="failed",
                    latency_ms=_elapsed_ms(dispatch_start),
                    details={"exception_type": type(exc).__name__},
                    error_message=str(exc),
                )

        return updated_ticket
