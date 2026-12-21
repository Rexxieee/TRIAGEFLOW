"""End-to-end offline tests for the TriageFlow pipeline and Phase 2 REST API."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient

from app.api.v1.deps import (
    get_action_dispatcher,
    get_triage_pipeline,
    get_triage_repository,
)
from app.api.v1.knowledge import get_kb_service
from app.core.config import Settings
from app.main import create_app
from app.models.schemas import TriageDecision
from app.services.chunker import DocumentChunker
from app.services.dispatcher import ActionDispatcher
from app.services.embeddings import DEFAULT_EMBEDDING_DIMENSIONS, MockEmbeddingProvider
from app.services.kb_service import KnowledgeBaseService
from app.services.pipeline import AI_ERROR_ESCALATION_REASON, TriagePipeline
from app.services.repositories import TriageRepository
from app.services.triage_agent import GeminiTriageProvider, MockTriageProvider, TriageProvider
from tests.test_kb import InMemoryKnowledgeRepository


class InMemoryTriageRepository:
    """In-memory mock implementing `TriageRepository` for offline end-to-end tests."""

    def __init__(self) -> None:
        self.tickets: dict[str, dict[str, Any]] = {}
        self.workflow_runs: list[dict[str, Any]] = []
        self.deliveries: dict[str, dict[str, Any]] = {}
        self._tick = 0

    def _next_timestamp(self) -> str:
        self._tick += 1
        base = datetime(2026, 12, 21, 12, 0, 0, tzinfo=timezone.utc)
        return (base + timedelta(seconds=self._tick)).isoformat()

    # Tickets
    def create_ticket(self, data: dict[str, Any]) -> dict[str, Any]:
        ticket_id = str(uuid4())
        now = self._next_timestamp()
        stored = {
            "id": ticket_id,
            "source": data["source"],
            "external_ref": data.get("external_ref"),
            "subject": data["subject"],
            "body": data["body"],
            "requester_email": data.get("requester_email"),
            "category": data.get("category"),
            "priority": data.get("priority"),
            "confidence": data.get("confidence"),
            "status": data.get("status", "pending"),
            "escalation_reason": data.get("escalation_reason"),
            "draft_reply": data.get("draft_reply"),
            "final_reply": data.get("final_reply"),
            "citations": list(data.get("citations") or []),
            "created_at": now,
            "updated_at": now,
        }
        self.tickets[ticket_id] = stored
        return dict(stored)

    def get_ticket(self, ticket_id: str) -> dict[str, Any] | None:
        row = self.tickets.get(ticket_id)
        return dict(row) if row is not None else None

    def update_ticket(self, ticket_id: str, updates: dict[str, Any]) -> dict[str, Any] | None:
        row = self.tickets.get(ticket_id)
        if row is None:
            return None
        row.update(updates)
        return dict(row)

    def list_tickets(
        self,
        *,
        status: str | None = None,
        priority: str | None = None,
        category: str | None = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        rows = list(self.tickets.values())
        if status is not None:
            rows = [r for r in rows if r["status"] == status]
        if priority is not None:
            rows = [r for r in rows if r["priority"] == priority]
        if category is not None:
            rows = [r for r in rows if r["category"] == category]
        rows.sort(key=lambda r: str(r["created_at"]), reverse=True)
        return [dict(r) for r in rows[:limit]]

    def list_all_tickets(self) -> list[dict[str, Any]]:
        return [dict(r) for r in self.tickets.values()]

    # Workflow Runs
    def create_workflow_run(self, data: dict[str, Any]) -> dict[str, Any]:
        stored = {
            "id": str(uuid4()),
            "ticket_id": str(data["ticket_id"]),
            "step_name": data["step_name"],
            "status": data["status"],
            "latency_ms": int(data.get("latency_ms", 0)),
            "details": dict(data.get("details") or {}),
            "error_message": data.get("error_message"),
            "created_at": self._next_timestamp(),
        }
        self.workflow_runs.append(stored)
        return dict(stored)

    def list_workflow_runs_for_ticket(self, ticket_id: str) -> list[dict[str, Any]]:
        rows = [r for r in self.workflow_runs if r["ticket_id"] == ticket_id]
        rows.sort(key=lambda r: str(r["created_at"]))
        return [dict(r) for r in rows]

    def list_all_workflow_runs(self) -> list[dict[str, Any]]:
        return [dict(r) for r in self.workflow_runs]

    # Deliveries
    def create_delivery(self, data: dict[str, Any]) -> dict[str, Any]:
        delivery_id = str(uuid4())
        stored = {
            "id": delivery_id,
            "ticket_id": str(data["ticket_id"]),
            "channel": data["channel"],
            "target": data["target"],
            "http_status": data.get("http_status"),
            "status": data["status"],
            "attempt_count": int(data.get("attempt_count", 0)),
            "payload": dict(data.get("payload") or {}),
            "error_message": data.get("error_message"),
            "last_attempt_at": data.get("last_attempt_at") or self._next_timestamp(),
        }
        self.deliveries[delivery_id] = stored
        return dict(stored)

    def get_delivery(self, delivery_id: str) -> dict[str, Any] | None:
        row = self.deliveries.get(delivery_id)
        return dict(row) if row is not None else None

    def update_delivery(self, delivery_id: str, updates: dict[str, Any]) -> dict[str, Any] | None:
        row = self.deliveries.get(delivery_id)
        if row is None:
            return None
        row.update(updates)
        return dict(row)

    def list_deliveries_for_ticket(self, ticket_id: str) -> list[dict[str, Any]]:
        rows = [r for r in self.deliveries.values() if r["ticket_id"] == ticket_id]
        rows.sort(key=lambda r: str(r["last_attempt_at"]), reverse=True)
        return [dict(r) for r in rows]

    def list_deliveries(
        self,
        *,
        status: str | None = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        rows = list(self.deliveries.values())
        if status is not None:
            rows = [r for r in rows if r["status"] == status]
        rows.sort(key=lambda r: str(r["last_attempt_at"]), reverse=True)
        return [dict(r) for r in rows[:limit]]

    def list_all_deliveries(self) -> list[dict[str, Any]]:
        return [dict(r) for r in self.deliveries.values()]


def _build_test_env(
    *,
    triage_provider: TriageProvider | None = None,
    rate_limit_per_hour: int = 0,
    webhook_api_key: str = "test-webhook-secret",
    webhook_handler: Any = None,
    default_webhook_url: str | None = "https://hooks.example.test/default",
    kb_similarity_threshold: float = 0.72,
) -> tuple[TestClient, InMemoryTriageRepository, InMemoryKnowledgeRepository]:
    settings = Settings(
        embedding_provider="mock",
        triage_provider="mock",
        webhook_api_key=webhook_api_key,
        rate_limit_per_hour=rate_limit_per_hour,
        default_outbound_webhook_url=default_webhook_url,
        kb_similarity_threshold=kb_similarity_threshold,
        triage_confidence_threshold=0.80,
    )
    app = create_app(settings)

    triage_repo = InMemoryTriageRepository()
    assert isinstance(triage_repo, TriageRepository)
    kb_repo = InMemoryKnowledgeRepository()
    embedding_provider = MockEmbeddingProvider(dimensions=DEFAULT_EMBEDDING_DIMENSIONS)
    kb_service = KnowledgeBaseService(
        repository=kb_repo,
        embedding_provider=embedding_provider,
        chunker=DocumentChunker(chunk_size=500, chunk_overlap=80),
        expected_dimensions=DEFAULT_EMBEDDING_DIMENSIONS,
    )

    transport = httpx.MockTransport(
        webhook_handler or (lambda request: httpx.Response(200, json={"ok": True}))
    )
    dispatcher = ActionDispatcher(
        repository=triage_repo,
        default_webhook_url=default_webhook_url,
        retry_delays=(0.0, 0.0, 0.0),
        http_transport=transport,
    )
    pipeline = TriagePipeline(
        repository=triage_repo,
        kb_service=kb_service,
        triage_provider=triage_provider or MockTriageProvider(),
        dispatcher=dispatcher,
        confidence_threshold=settings.triage_confidence_threshold,
        kb_similarity_threshold=settings.kb_similarity_threshold,
    )

    app.dependency_overrides[get_kb_service] = lambda: kb_service
    app.dependency_overrides[get_triage_repository] = lambda: triage_repo
    app.dependency_overrides[get_action_dispatcher] = lambda: dispatcher
    app.dependency_overrides[get_triage_pipeline] = lambda: pipeline

    return TestClient(app), triage_repo, kb_repo


def test_post_ticket_returns_202_and_completes_auto_resolved_pipeline() -> None:
    webhook_payloads: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        webhook_payloads.append(request.read().decode("utf-8"))
        return httpx.Response(200, json={"received": True})

    client, _, _ = _build_test_env(webhook_handler=handler)
    with client:
        ingest = client.post(
            "/api/v1/kb/ingest",
            json={
                "doc_title": "VPN Password Reset Guide",
                "content": (
                    "Reset corporate VPN password in Okta MFA portal by opening VPN "
                    "credentials and generating a new VPN password token."
                ),
            },
        )
        assert ingest.status_code == 201

        create_res = client.post(
            "/api/v1/tickets",
            json={
                "subject": "Reset corporate VPN password Okta MFA",
                "body": (
                    "How do I reset corporate VPN password in Okta MFA portal and "
                    "generate a new VPN password token?"
                ),
                "requester_email": "user@example.com",
            },
        )
        assert create_res.status_code == 202
        created = create_res.json()
        assert created["status"] == "pending"
        ticket_id = created["id"]

        detail_res = client.get(f"/api/v1/tickets/{ticket_id}")
        assert detail_res.status_code == 200
        detail = detail_res.json()
        assert detail["status"] == "auto_resolved"
        assert detail["escalation_reason"] is None
        assert detail["citations"] == ["VPN Password Reset Guide"]
        assert detail["confidence"] >= 0.80
        assert detail["draft_reply"]

        steps = [run["step_name"] for run in detail["workflow_runs"]]
        assert steps == ["kb_retrieval", "ai_triage", "policy_gate", "action_dispatch"]
        assert all(run["status"] == "success" for run in detail["workflow_runs"])
        assert len(detail["webhook_deliveries"]) == 1
        assert detail["webhook_deliveries"][0]["status"] == "delivered"
        assert len(webhook_payloads) == 1


def test_post_ticket_escalates_when_no_kb_match() -> None:
    client, _, _ = _build_test_env()
    with client:
        create_res = client.post(
            "/api/v1/tickets",
            json={
                "subject": "Custom ERP tax audit integration",
                "body": "We need bespoke SAP reconciliation configuration for EMEA.",
            },
        )
        assert create_res.status_code == 202
        ticket_id = create_res.json()["id"]

        detail = client.get(f"/api/v1/tickets/{ticket_id}").json()
        assert detail["status"] == "escalated"
        assert detail["escalation_reason"] == "No knowledge base match above similarity threshold"
        steps = [run["step_name"] for run in detail["workflow_runs"]]
        assert steps == ["kb_retrieval", "ai_triage", "policy_gate"]
        assert detail["webhook_deliveries"] == []


def test_llm_runtime_exception_triggers_safe_escalation_fallback() -> None:
    failing_provider = MockTriageProvider(raise_error=RuntimeError("Gemini upstream timeout"))
    client, _, _ = _build_test_env(triage_provider=failing_provider)
    with client:
        create_res = client.post(
            "/api/v1/tickets",
            json={
                "subject": "SSO login error",
                "body": "Getting 502 error when signing into dashboard.",
            },
        )
        assert create_res.status_code == 202
        ticket_id = create_res.json()["id"]

        detail = client.get(f"/api/v1/tickets/{ticket_id}").json()
        assert detail["status"] == "escalated"
        assert detail["escalation_reason"] == AI_ERROR_ESCALATION_REASON

        ai_runs = [r for r in detail["workflow_runs"] if r["step_name"] == "ai_triage"]
        assert len(ai_runs) == 1
        assert ai_runs[0]["status"] == "failed"
        assert "Gemini upstream timeout" in (ai_runs[0]["error_message"] or "")
        assert detail["webhook_deliveries"] == []


def test_webhook_ingest_auth_enforced_and_forces_webhook_source() -> None:
    client, _, _ = _build_test_env(webhook_api_key="super-secret-key")
    payload = {
        "subject": "Webhook alert: billing discrepancy",
        "body": "Customer invoice #4401 shows duplicate charge.",
        "source": "web",  # Should be overridden to "webhook"
        "external_ref": "EXT-4401",
    }

    with client:
        missing_key = client.post("/api/v1/webhooks/ingest", json=payload)
        assert missing_key.status_code == 401

        wrong_key = client.post(
            "/api/v1/webhooks/ingest",
            json=payload,
            headers={"X-API-Key": "wrong-key"},
        )
        assert wrong_key.status_code == 401

        valid = client.post(
            "/api/v1/webhooks/ingest",
            json=payload,
            headers={"X-API-Key": "super-secret-key"},
        )
        assert valid.status_code == 202
        body = valid.json()
        assert body["source"] == "webhook"
        assert body["external_ref"] == "EXT-4401"


def test_approve_ticket_closes_escalated_ticket_and_logs_human_approved() -> None:
    client, _, _ = _build_test_env()
    with client:
        create_res = client.post(
            "/api/v1/tickets",
            json={
                "subject": "Critical production outage on EU cluster",
                "body": "Production down across all EU API gateways.",
                "requester_email": "ops@example.com",
            },
        )
        assert create_res.status_code == 202
        ticket_id = create_res.json()["id"]

        before = client.get(f"/api/v1/tickets/{ticket_id}").json()
        assert before["status"] == "escalated"

        approve_res = client.post(
            f"/api/v1/tickets/{ticket_id}/approve",
            json={
                "final_reply": "On-call SRE engaged and failover completed.",
                "dispatch_action": True,
            },
        )
        assert approve_res.status_code == 200
        approved = approve_res.json()
        assert approved["status"] == "closed"
        assert approved["final_reply"] == "On-call SRE engaged and failover completed."

        step_names = [run["step_name"] for run in approved["workflow_runs"]]
        assert "human_approved" in step_names
        assert "action_dispatch" in step_names
        assert len(approved["webhook_deliveries"]) == 1
        assert approved["webhook_deliveries"][0]["status"] == "delivered"

        missing = client.post(f"/api/v1/tickets/{uuid4()}/approve", json={})
        assert missing.status_code == 404


def test_approve_ticket_defaults_final_reply_to_draft_and_can_skip_dispatch() -> None:
    client, _, _ = _build_test_env()
    with client:
        create_res = client.post(
            "/api/v1/tickets",
            json={
                "subject": "Unmatched request for enterprise SLA",
                "body": "Please provide custom SLA language for legal review.",
            },
        )
        assert create_res.status_code == 202
        ticket_id = create_res.json()["id"]

        before = client.get(f"/api/v1/tickets/{ticket_id}").json()
        assert before["status"] == "escalated"
        assert before["draft_reply"]

        approve_res = client.post(
            f"/api/v1/tickets/{ticket_id}/approve",
            json={"dispatch_action": False},
        )
        assert approve_res.status_code == 200
        approved = approve_res.json()
        assert approved["status"] == "closed"
        assert approved["final_reply"] == before["draft_reply"]
        assert approved["webhook_deliveries"] == []
        step_names = [run["step_name"] for run in approved["workflow_runs"]]
        assert "human_approved" in step_names
        assert "action_dispatch" not in step_names


def test_tickets_list_filters_metrics_and_delivery_logs_replay() -> None:
    fail_webhook = {"should_fail": False}

    def handler(request: httpx.Request) -> httpx.Response:
        if fail_webhook["should_fail"]:
            return httpx.Response(500, text="Temporary webhook failure")
        return httpx.Response(200, json={"ok": True})

    client, triage_repo, _ = _build_test_env(webhook_handler=handler)
    with client:
        # Ingest KB doc for VPN auto-resolution
        client.post(
            "/api/v1/kb/ingest",
            json={
                "doc_title": "VPN Password Reset Guide",
                "content": (
                    "Reset corporate VPN password in Okta MFA portal by opening VPN "
                    "credentials and generating a new VPN password token."
                ),
            },
        )

        # Ticket 1: auto_resolved with successful webhook
        t1 = client.post(
            "/api/v1/tickets",
            json={
                "subject": "Reset corporate VPN password Okta MFA",
                "body": "Reset corporate VPN password in Okta MFA portal VPN password token",
            },
        )
        assert t1.status_code == 202

        # Ticket 2: auto_resolved but outbound webhook fails -> logged as failed
        fail_webhook["should_fail"] = True
        t2 = client.post(
            "/api/v1/tickets",
            json={
                "subject": "Reset corporate VPN password Okta MFA second",
                "body": "Reset corporate VPN password in Okta MFA portal VPN password token",
            },
        )
        assert t2.status_code == 202

        # Ticket 3: escalated (no KB match)
        t3 = client.post(
            "/api/v1/tickets",
            json={
                "subject": "Refund my enterprise annual invoice",
                "body": "Need custom legal billing addendum for multi-year contract.",
            },
        )
        assert t3.status_code == 202

        # Set deterministic latencies on ai_triage runs to assert exact average
        triage_runs = [r for r in triage_repo.workflow_runs if r["step_name"] == "ai_triage"]
        assert len(triage_runs) == 3
        triage_runs[0]["latency_ms"] = 100
        triage_runs[1]["latency_ms"] = 200
        triage_runs[2]["latency_ms"] = 300

        # Verify GET /api/v1/tickets filtering
        escalated_list = client.get("/api/v1/tickets", params={"status": "escalated"}).json()
        assert len(escalated_list) == 1
        assert escalated_list[0]["id"] == t3.json()["id"]

        billing_list = client.get("/api/v1/tickets", params={"category": "billing"}).json()
        assert len(billing_list) == 1

        # Verify GET /api/v1/metrics
        metrics = client.get("/api/v1/metrics").json()
        assert metrics["total_tickets"] == 3
        assert metrics["pending_count"] == 0
        assert metrics["auto_resolved_count"] == 2
        assert metrics["escalated_count"] == 1
        assert metrics["closed_count"] == 0
        assert metrics["auto_resolution_rate"] == pytest.approx(2 / 3, abs=1e-4)
        assert metrics["avg_triage_latency_ms"] == 200.0
        assert metrics["webhook_success_rate"] == 0.5
        assert metrics["category_breakdown"]["billing"] == 1

        # Verify GET /api/v1/logs/deliveries & replay
        failed_logs = client.get("/api/v1/logs/deliveries", params={"status": "failed"}).json()
        assert len(failed_logs) == 1
        failed_delivery_id = failed_logs[0]["id"]

        fail_webhook["should_fail"] = False
        replay_res = client.post(f"/api/v1/logs/deliveries/{failed_delivery_id}/replay")
        assert replay_res.status_code == 200
        replayed = replay_res.json()
        assert replayed["status"] == "delivered"
        assert replayed["http_status"] == 200
        assert replayed["attempt_count"] == 4

        # After replay, webhook_success_rate rises to 1.0
        metrics_after = client.get("/api/v1/metrics").json()
        assert metrics_after["webhook_success_rate"] == 1.0


def test_rate_limiter_returns_429_when_hourly_limit_exceeded() -> None:
    client, _, _ = _build_test_env(rate_limit_per_hour=2)
    payload = {
        "subject": "Quick support question",
        "body": "How do I update my profile name?",
    }

    with client:
        r1 = client.post("/api/v1/tickets", json=payload)
        r2 = client.post("/api/v1/tickets", json=payload)
        r3 = client.post("/api/v1/tickets", json=payload)

        assert r1.status_code == 202
        assert r2.status_code == 202
        assert r3.status_code == 429
        assert "Retry-After" in r3.headers


def test_gemini_triage_provider_requests_structured_json_output() -> None:
    expected = TriageDecision(
        category="access",
        priority="medium",
        confidence=0.90,
        draft_reply="Reset your Okta MFA factor in the portal.",
        citations=["Okta MFA Reset Guide"],
        recommended_action="auto_reply",
        reasoning="KB snippet provides the exact MFA reset workflow.",
    )
    fake_response = MagicMock()
    fake_response.parsed = expected

    fake_client = MagicMock()
    fake_client.aio.models.generate_content = AsyncMock(return_value=fake_response)

    with patch("app.services.triage_agent.genai.Client", return_value=fake_client):
        provider = GeminiTriageProvider(api_key="test-key-placeholder")
        result = asyncio.run(
            provider.analyze(
                subject="MFA reset",
                body="Lost my authenticator phone",
                kb_chunks=[{"doc_title": "Okta MFA Reset Guide", "content": "Reset MFA.", "similarity": 0.9}],
            )
        )

    assert result == expected
    call_kwargs = fake_client.aio.models.generate_content.call_args.kwargs
    assert call_kwargs["model"] == "gemini-2.5-flash"
    assert call_kwargs["config"].response_mime_type == "application/json"
    assert call_kwargs["config"].response_schema is TriageDecision
    assert "never invent" in call_kwargs["config"].system_instruction.lower()
