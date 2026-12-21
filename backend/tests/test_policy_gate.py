"""Unit tests for the deterministic TriageFlow Policy Gate."""

from __future__ import annotations

from app.models.schemas import TriageDecision
from app.services.policy_gate import evaluate_policy


def _make_decision(**overrides: object) -> TriageDecision:
    base: dict[str, object] = {
        "category": "network",
        "priority": "medium",
        "confidence": 0.91,
        "draft_reply": "Follow the VPN Password Reset Guide in Okta.",
        "citations": ["VPN Password Reset Guide"],
        "recommended_action": "auto_reply",
        "reasoning": "Direct KB match explains exact reset steps.",
    }
    base.update(overrides)
    return TriageDecision(**base)


def test_policy_gate_auto_resolves_happy_path() -> None:
    decision = _make_decision(priority="medium", confidence=0.91, recommended_action="auto_reply")
    chunks = [{"doc_title": "VPN Password Reset Guide", "similarity": 0.86}]

    result = evaluate_policy(
        decision=decision,
        matched_chunks=chunks,
        confidence_threshold=0.80,
        similarity_threshold=0.72,
    )

    assert result.status == "auto_resolved"
    assert result.escalation_reason is None
    assert result.matched_chunk_count == 1
    assert result.max_similarity == 0.86


def test_policy_gate_auto_resolves_at_exact_thresholds_and_trigger_webhook() -> None:
    decision = _make_decision(
        priority="high",
        confidence=0.80,
        recommended_action="trigger_webhook",
    )
    chunks = [
        {"doc_title": "Doc A", "similarity": 0.55},
        {"doc_title": "Doc B", "similarity": 0.72},
    ]

    result = evaluate_policy(
        decision=decision,
        matched_chunks=chunks,
        confidence_threshold=0.80,
        similarity_threshold=0.72,
    )

    assert result.status == "auto_resolved"
    assert result.escalation_reason is None
    assert result.max_similarity == 0.72


def test_policy_gate_escalates_critical_priority_override() -> None:
    decision = _make_decision(
        priority="critical",
        confidence=0.99,
        recommended_action="auto_reply",
    )
    chunks = [{"doc_title": "Production Outage Runbook", "similarity": 0.99}]

    result = evaluate_policy(
        decision=decision,
        matched_chunks=chunks,
        confidence_threshold=0.80,
        similarity_threshold=0.72,
    )

    assert result.status == "escalated"
    assert result.escalation_reason == "Critical priority ticket requires mandatory human review"


def test_policy_gate_escalates_when_kb_chunks_empty() -> None:
    decision = _make_decision(priority="low", confidence=0.95, recommended_action="auto_reply")

    result = evaluate_policy(
        decision=decision,
        matched_chunks=[],
        confidence_threshold=0.80,
        similarity_threshold=0.72,
    )

    assert result.status == "escalated"
    assert result.escalation_reason == "No knowledge base match above similarity threshold"
    assert result.matched_chunk_count == 0
    assert result.max_similarity == 0.0


def test_policy_gate_escalates_when_similarity_below_threshold() -> None:
    decision = _make_decision(priority="medium", confidence=0.95, recommended_action="auto_reply")
    chunks = [
        {"doc_title": "Weak Match 1", "similarity": 0.61},
        {"doc_title": "Weak Match 2", "similarity": 0.71},
    ]

    result = evaluate_policy(
        decision=decision,
        matched_chunks=chunks,
        confidence_threshold=0.80,
        similarity_threshold=0.72,
    )

    assert result.status == "escalated"
    assert result.escalation_reason == "No knowledge base match above similarity threshold"
    assert result.max_similarity == 0.71


def test_policy_gate_escalates_when_confidence_below_threshold() -> None:
    decision = _make_decision(priority="medium", confidence=0.79, recommended_action="auto_reply")
    chunks = [{"doc_title": "Billing FAQ", "similarity": 0.88}]

    result = evaluate_policy(
        decision=decision,
        matched_chunks=chunks,
        confidence_threshold=0.80,
        similarity_threshold=0.72,
    )

    assert result.status == "escalated"
    assert result.escalation_reason == "AI confidence below auto-resolution threshold"


def test_policy_gate_escalates_on_explicit_agent_recommendation() -> None:
    decision = _make_decision(
        priority="low",
        confidence=0.93,
        recommended_action="escalate_human",
    )
    chunks = [{"doc_title": "Access Policy", "similarity": 0.90}]

    result = evaluate_policy(
        decision=decision,
        matched_chunks=chunks,
        confidence_threshold=0.80,
        similarity_threshold=0.72,
    )

    assert result.status == "escalated"
    assert result.escalation_reason == "Triage agent flagged ticket for human escalation"
