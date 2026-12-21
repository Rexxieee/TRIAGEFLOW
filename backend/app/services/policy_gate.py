"""Deterministic Policy Gate governing auto-resolution vs. human escalation."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

from app.models.schemas import TriageDecision


@dataclass(frozen=True, slots=True)
class PolicyResult:
    """Deterministic routing outcome produced by `evaluate_policy`."""

    status: Literal["auto_resolved", "escalated"]
    escalation_reason: str | None = None
    matched_chunk_count: int = 0
    max_similarity: float = 0.0


def evaluate_policy(
    decision: TriageDecision,
    matched_chunks: list[dict[str, Any]],
    confidence_threshold: float,
    similarity_threshold: float,
) -> PolicyResult:
    """Evaluate routing guardrails in strict priority order.

    Rules:
    1. Critical priority always escalates to mandatory human review.
    2. Empty KB matches or max similarity below `similarity_threshold` escalates.
    3. AI confidence below `confidence_threshold` escalates.
    4. Explicit `escalate_human` agent recommendation escalates.
    5. Otherwise the ticket qualifies for `auto_resolved`.
    """
    chunk_count = len(matched_chunks)
    max_similarity = max(
        (float(chunk.get("similarity", 0.0)) for chunk in matched_chunks),
        default=0.0,
    )

    if decision.priority == "critical":
        return PolicyResult(
            status="escalated",
            escalation_reason="Critical priority ticket requires mandatory human review",
            matched_chunk_count=chunk_count,
            max_similarity=max_similarity,
        )

    if chunk_count == 0 or max_similarity < similarity_threshold:
        return PolicyResult(
            status="escalated",
            escalation_reason="No knowledge base match above similarity threshold",
            matched_chunk_count=chunk_count,
            max_similarity=max_similarity,
        )

    if decision.confidence < confidence_threshold:
        return PolicyResult(
            status="escalated",
            escalation_reason="AI confidence below auto-resolution threshold",
            matched_chunk_count=chunk_count,
            max_similarity=max_similarity,
        )

    if decision.recommended_action == "escalate_human":
        return PolicyResult(
            status="escalated",
            escalation_reason="Triage agent flagged ticket for human escalation",
            matched_chunk_count=chunk_count,
            max_similarity=max_similarity,
        )

    return PolicyResult(
        status="auto_resolved",
        escalation_reason=None,
        matched_chunk_count=chunk_count,
        max_similarity=max_similarity,
    )
