"""Offline tests for ActionDispatcher webhook retries, backoff, replay, and SMTP fallback."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

import httpx
import pytest

from app.services.dispatcher import ActionDispatcher, SIMULATED_WEBHOOK_TARGET


class InMemoryDeliveryRepository:
    """Minimal in-memory repository for unit testing `ActionDispatcher`."""

    def __init__(self) -> None:
        self.deliveries: dict[str, dict[str, Any]] = {}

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
            "last_attempt_at": data.get("last_attempt_at")
            or datetime.now(timezone.utc).isoformat(),
        }
        self.deliveries[delivery_id] = stored
        return stored

    def get_delivery(self, delivery_id: str) -> dict[str, Any] | None:
        return self.deliveries.get(delivery_id)

    def update_delivery(self, delivery_id: str, updates: dict[str, Any]) -> dict[str, Any] | None:
        existing = self.deliveries.get(delivery_id)
        if existing is None:
            return None
        existing.update(updates)
        return existing


def _sample_ticket() -> dict[str, Any]:
    return {
        "id": str(uuid4()),
        "subject": "VPN Reset Help",
        "category": "network",
        "priority": "medium",
        "status": "auto_resolved",
        "confidence": 0.92,
        "citations": ["VPN Password Reset Guide"],
        "requester_email": "alice@example.com",
        "external_ref": "ZD-1001",
    }


@pytest.mark.asyncio
async def test_webhook_succeeds_on_first_attempt() -> None:
    repo = InMemoryDeliveryRepository()
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        assert str(request.url) == "https://hooks.example.test/triage"
        return httpx.Response(200, json={"ok": True})

    dispatcher = ActionDispatcher(
        repository=repo,
        retry_delays=(0.0, 0.0, 0.0),
        http_transport=httpx.MockTransport(handler),
    )

    deliveries = await dispatcher.dispatch(
        ticket=_sample_ticket(),
        reply_text="Use Okta to reset your VPN password.",
        webhook_url="https://hooks.example.test/triage",
    )

    assert calls == 1
    assert len(deliveries) == 1
    record = deliveries[0]
    assert record["channel"] == "webhook"
    assert record["status"] == "delivered"
    assert record["http_status"] == 200
    assert record["attempt_count"] == 1
    assert record["error_message"] is None


@pytest.mark.asyncio
async def test_webhook_retries_after_transient_503_and_recovers() -> None:
    repo = InMemoryDeliveryRepository()
    responses = [
        httpx.Response(503, text="Service Unavailable"),
        httpx.Response(200, json={"accepted": True}),
    ]
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        resp = responses[calls]
        calls += 1
        return resp

    dispatcher = ActionDispatcher(
        repository=repo,
        retry_delays=(0.0, 0.0, 0.0),
        http_transport=httpx.MockTransport(handler),
    )

    record = await dispatcher.dispatch_webhook(
        ticket_id=str(uuid4()),
        payload={"event": "ticket.auto_resolved"},
        webhook_url="https://hooks.example.test/flaky",
    )

    assert calls == 2
    assert record["status"] == "delivered"
    assert record["http_status"] == 200
    assert record["attempt_count"] == 2
    assert record["error_message"] is None


@pytest.mark.asyncio
async def test_webhook_retries_on_timeout_and_429() -> None:
    repo = InMemoryDeliveryRepository()
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise httpx.ReadTimeout("Timed out waiting for webhook peer")
        if calls == 2:
            return httpx.Response(429, text="Too Many Requests")
        return httpx.Response(202, json={"ok": True})

    dispatcher = ActionDispatcher(
        repository=repo,
        retry_delays=(0.0, 0.0, 0.0),
        http_transport=httpx.MockTransport(handler),
    )

    record = await dispatcher.dispatch_webhook(
        ticket_id=str(uuid4()),
        payload={"event": "ticket.auto_resolved"},
        webhook_url="https://hooks.example.test/slow",
    )

    assert calls == 3
    assert record["status"] == "delivered"
    assert record["http_status"] == 202
    assert record["attempt_count"] == 3


@pytest.mark.asyncio
async def test_webhook_permanently_fails_after_three_consecutive_500s() -> None:
    repo = InMemoryDeliveryRepository()
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(500, text="Internal Server Error")

    dispatcher = ActionDispatcher(
        repository=repo,
        retry_delays=(0.0, 0.0, 0.0),
        http_transport=httpx.MockTransport(handler),
    )

    record = await dispatcher.dispatch_webhook(
        ticket_id=str(uuid4()),
        payload={"event": "ticket.auto_resolved"},
        webhook_url="https://hooks.example.test/down",
    )

    assert calls == 3
    assert record["status"] == "failed"
    assert record["http_status"] == 500
    assert record["attempt_count"] == 3
    assert "500" in (record["error_message"] or "")


@pytest.mark.asyncio
async def test_webhook_stops_immediately_on_non_retryable_400() -> None:
    repo = InMemoryDeliveryRepository()
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(400, text="Malformed payload")

    dispatcher = ActionDispatcher(
        repository=repo,
        retry_delays=(0.0, 0.0, 0.0),
        http_transport=httpx.MockTransport(handler),
    )

    record = await dispatcher.dispatch_webhook(
        ticket_id=str(uuid4()),
        payload={"event": "ticket.auto_resolved"},
        webhook_url="https://hooks.example.test/bad-request",
    )

    assert calls == 1
    assert record["status"] == "failed"
    assert record["http_status"] == 400
    assert record["attempt_count"] == 1
    assert "400" in (record["error_message"] or "")


@pytest.mark.asyncio
async def test_smtp_skips_gracefully_when_unconfigured() -> None:
    repo = InMemoryDeliveryRepository()
    dispatcher = ActionDispatcher(
        repository=repo,
        smtp_host=None,
        retry_delays=(0.0, 0.0, 0.0),
    )

    smtp_result = await dispatcher.dispatch_smtp(
        ticket_id=str(uuid4()),
        recipient="alice@example.com",
        subject="VPN Reset",
        body="Reset instructions attached.",
    )
    assert smtp_result is None
    assert len(repo.deliveries) == 0

    # Full dispatch without webhook URL or SMTP still succeeds cleanly via simulated record.
    deliveries = await dispatcher.dispatch(
        ticket=_sample_ticket(),
        reply_text="Reset instructions attached.",
    )
    assert len(deliveries) == 1
    assert deliveries[0]["channel"] == "webhook"
    assert deliveries[0]["target"] == SIMULATED_WEBHOOK_TARGET
    assert deliveries[0]["status"] == "delivered"


@pytest.mark.asyncio
async def test_replay_delivery_resends_and_updates_record() -> None:
    repo = InMemoryDeliveryRepository()
    mode = {"fail": True}

    def handler(request: httpx.Request) -> httpx.Response:
        if mode["fail"]:
            return httpx.Response(500, text="Downstream error")
        return httpx.Response(200, json={"replayed": True})

    dispatcher = ActionDispatcher(
        repository=repo,
        retry_delays=(0.0, 0.0, 0.0),
        http_transport=httpx.MockTransport(handler),
    )

    initial = await dispatcher.dispatch_webhook(
        ticket_id=str(uuid4()),
        payload={"event": "ticket.auto_resolved", "ticket_id": "t-1"},
        webhook_url="https://hooks.example.test/replay",
    )
    assert initial["status"] == "failed"
    assert initial["attempt_count"] == 3

    mode["fail"] = False
    replayed = await dispatcher.replay_delivery(initial["id"])
    assert replayed is not None
    assert replayed["status"] == "delivered"
    assert replayed["http_status"] == 200
    assert replayed["attempt_count"] == 4
    assert replayed["error_message"] is None
