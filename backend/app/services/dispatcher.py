"""Outbound webhook and optional SMTP dispatcher with retry backoff and delivery auditing."""

from __future__ import annotations

import asyncio
import smtplib
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from email.message import EmailMessage
from typing import Any, Protocol, runtime_checkable

import httpx

SIMULATED_WEBHOOK_TARGET = "simulated://internal-dispatch"
DEFAULT_RETRY_DELAYS: tuple[float, ...] = (2.0, 6.0, 18.0)


@runtime_checkable
class DeliveryRepository(Protocol):
    """Minimal persistence contract required by `ActionDispatcher`."""

    def create_delivery(self, data: dict[str, Any]) -> dict[str, Any]:
        """Insert a delivery record and return the stored row."""
        ...

    def get_delivery(self, delivery_id: str) -> dict[str, Any] | None:
        """Fetch a delivery record by ID."""
        ...

    def update_delivery(self, delivery_id: str, updates: dict[str, Any]) -> dict[str, Any] | None:
        """Update an existing delivery record and return the updated row."""
        ...


@dataclass(frozen=True, slots=True)
class _WebhookAttemptResult:
    status: str
    http_status: int | None
    attempt_count: int
    error_message: str | None


class ActionDispatcher:
    """Dispatches outbound webhooks (with retries/backoff) and optional SMTP notifications."""

    def __init__(
        self,
        repository: DeliveryRepository,
        *,
        default_webhook_url: str | None = None,
        smtp_host: str | None = None,
        smtp_port: int = 587,
        smtp_user: str | None = None,
        smtp_password: str | None = None,
        smtp_from: str | None = None,
        retry_delays: Sequence[float] = DEFAULT_RETRY_DELAYS,
        max_attempts: int = 3,
        http_timeout: float = 10.0,
        http_transport: httpx.AsyncBaseTransport | None = None,
        smtp_sender: Callable[[str, str, str], None] | None = None,
    ) -> None:
        if max_attempts < 1:
            raise ValueError("max_attempts must be >= 1.")
        self._repository = repository
        self._default_webhook_url = default_webhook_url.strip() if default_webhook_url else None
        self._smtp_host = smtp_host.strip() if smtp_host else None
        self._smtp_port = smtp_port
        self._smtp_user = smtp_user
        self._smtp_password = smtp_password
        self._smtp_from = smtp_from or smtp_user or "noreply@triageflow.local"
        self._retry_delays = tuple(retry_delays)
        self._max_attempts = max_attempts
        self._http_timeout = http_timeout
        self._http_transport = http_transport
        self._smtp_sender = smtp_sender

    async def _send_webhook_with_retries(
        self,
        url: str,
        payload: dict[str, Any],
    ) -> _WebhookAttemptResult:
        last_status: int | None = None
        last_error: str | None = None

        async with httpx.AsyncClient(
            timeout=self._http_timeout,
            transport=self._http_transport,
        ) as client:
            for attempt in range(1, self._max_attempts + 1):
                try:
                    response = await client.post(url, json=payload)
                    last_status = response.status_code

                    if 200 <= response.status_code < 300:
                        return _WebhookAttemptResult(
                            status="delivered",
                            http_status=response.status_code,
                            attempt_count=attempt,
                            error_message=None,
                        )

                    # Stop immediately on non-retryable 4xx (except 429 Too Many Requests).
                    if 400 <= response.status_code < 500 and response.status_code != 429:
                        snippet = response.text[:300].strip()
                        detail = f"HTTP {response.status_code}"
                        if snippet:
                            detail = f"{detail}: {snippet}"
                        return _WebhookAttemptResult(
                            status="failed",
                            http_status=response.status_code,
                            attempt_count=attempt,
                            error_message=detail,
                        )

                    # Retryable 5xx or 429
                    snippet = response.text[:300].strip()
                    last_error = (
                        f"HTTP {response.status_code}: {snippet}"
                        if snippet
                        else f"HTTP {response.status_code}"
                    )
                except (httpx.TimeoutException, httpx.RequestError) as exc:
                    last_status = None
                    last_error = f"{type(exc).__name__}: {exc}"

                if attempt < self._max_attempts:
                    delay_idx = min(attempt - 1, len(self._retry_delays) - 1) if self._retry_delays else -1
                    delay = self._retry_delays[delay_idx] if delay_idx >= 0 else 0.0
                    if delay > 0:
                        await asyncio.sleep(delay)

        return _WebhookAttemptResult(
            status="failed",
            http_status=last_status,
            attempt_count=self._max_attempts,
            error_message=last_error or "Webhook delivery failed after retries.",
        )

    def _send_smtp_sync(self, recipient: str, subject: str, body: str) -> None:
        if self._smtp_sender is not None:
            self._smtp_sender(recipient, subject, body)
            return

        if not self._smtp_host:
            return

        message = EmailMessage()
        message["Subject"] = subject
        message["From"] = self._smtp_from
        message["To"] = recipient
        message.set_content(body)

        with smtplib.SMTP(self._smtp_host, self._smtp_port, timeout=10.0) as server:
            server.ehlo()
            if self._smtp_port == 587:
                server.starttls()
                server.ehlo()
            if self._smtp_user and self._smtp_password:
                server.login(self._smtp_user, self._smtp_password)
            server.send_message(message)

    async def dispatch_webhook(
        self,
        *,
        ticket_id: str,
        payload: dict[str, Any],
        webhook_url: str | None = None,
    ) -> dict[str, Any]:
        """Send an outbound webhook (or record simulated internal dispatch if no URL configured)."""
        target_url = (webhook_url.strip() if webhook_url else None) or self._default_webhook_url
        now_iso = datetime.now(timezone.utc).isoformat()

        if not target_url:
            record = {
                "ticket_id": ticket_id,
                "channel": "webhook",
                "target": SIMULATED_WEBHOOK_TARGET,
                "http_status": 200,
                "status": "delivered",
                "attempt_count": 1,
                "payload": payload,
                "error_message": None,
                "last_attempt_at": now_iso,
            }
            return await asyncio.to_thread(self._repository.create_delivery, record)

        outcome = await self._send_webhook_with_retries(target_url, payload)
        record = {
            "ticket_id": ticket_id,
            "channel": "webhook",
            "target": target_url,
            "http_status": outcome.http_status,
            "status": outcome.status,
            "attempt_count": outcome.attempt_count,
            "payload": payload,
            "error_message": outcome.error_message,
            "last_attempt_at": datetime.now(timezone.utc).isoformat(),
        }
        return await asyncio.to_thread(self._repository.create_delivery, record)

    async def dispatch_smtp(
        self,
        *,
        ticket_id: str,
        recipient: str | None,
        subject: str,
        body: str,
    ) -> dict[str, Any] | None:
        """Send an optional SMTP notification; skips gracefully if `SMTP_HOST` or recipient is absent."""
        if not self._smtp_host or not recipient:
            return None

        email_subject = f"Re: {subject}"
        payload = {
            "to": recipient,
            "subject": email_subject,
            "body": body,
        }
        status_str = "delivered"
        error_message: str | None = None

        try:
            await asyncio.to_thread(self._send_smtp_sync, recipient, email_subject, body)
        except Exception as exc:  # noqa: BLE001
            status_str = "failed"
            error_message = f"{type(exc).__name__}: {exc}"

        record = {
            "ticket_id": ticket_id,
            "channel": "smtp",
            "target": recipient,
            "http_status": None,
            "status": status_str,
            "attempt_count": 1,
            "payload": payload,
            "error_message": error_message,
            "last_attempt_at": datetime.now(timezone.utc).isoformat(),
        }
        return await asyncio.to_thread(self._repository.create_delivery, record)

    async def dispatch(
        self,
        *,
        ticket: dict[str, Any],
        reply_text: str,
        webhook_url: str | None = None,
        event_type: str = "ticket.auto_resolved",
    ) -> list[dict[str, Any]]:
        """Dispatch outbound webhook and optional SMTP actions for a resolved/approved ticket."""
        ticket_id = str(ticket["id"])
        payload: dict[str, Any] = {
            "event": event_type,
            "ticket_id": ticket_id,
            "external_ref": ticket.get("external_ref"),
            "subject": ticket.get("subject"),
            "category": ticket.get("category"),
            "priority": ticket.get("priority"),
            "status": ticket.get("status"),
            "confidence": ticket.get("confidence"),
            "reply": reply_text,
            "citations": list(ticket.get("citations") or []),
            "requester_email": ticket.get("requester_email"),
        }

        deliveries: list[dict[str, Any]] = []
        webhook_record = await self.dispatch_webhook(
            ticket_id=ticket_id,
            payload=payload,
            webhook_url=webhook_url,
        )
        deliveries.append(webhook_record)

        smtp_record = await self.dispatch_smtp(
            ticket_id=ticket_id,
            recipient=ticket.get("requester_email"),
            subject=str(ticket.get("subject") or "Support Ticket Update"),
            body=reply_text,
        )
        if smtp_record is not None:
            deliveries.append(smtp_record)

        return deliveries

    async def replay_delivery(self, delivery_id: str) -> dict[str, Any] | None:
        """Re-send a previously recorded webhook/SMTP payload and update the delivery audit row."""
        existing = await asyncio.to_thread(self._repository.get_delivery, delivery_id)
        if existing is None:
            return None

        channel = str(existing["channel"])
        target = str(existing["target"])
        payload = dict(existing.get("payload") or {})
        prior_attempts = int(existing.get("attempt_count") or 0)
        now_iso = datetime.now(timezone.utc).isoformat()

        if channel == "webhook":
            if target == SIMULATED_WEBHOOK_TARGET:
                updates = {
                    "http_status": 200,
                    "status": "delivered",
                    "attempt_count": prior_attempts + 1,
                    "error_message": None,
                    "last_attempt_at": now_iso,
                }
            else:
                outcome = await self._send_webhook_with_retries(target, payload)
                updates = {
                    "http_status": outcome.http_status,
                    "status": outcome.status,
                    "attempt_count": prior_attempts + outcome.attempt_count,
                    "error_message": outcome.error_message,
                    "last_attempt_at": datetime.now(timezone.utc).isoformat(),
                }
        elif channel == "smtp":
            if not self._smtp_host:
                updates = {
                    "status": "failed",
                    "attempt_count": prior_attempts + 1,
                    "error_message": "SMTP_HOST is not configured; cannot replay SMTP delivery.",
                    "last_attempt_at": now_iso,
                }
            else:
                try:
                    await asyncio.to_thread(
                        self._send_smtp_sync,
                        target,
                        str(payload.get("subject") or "Support Ticket Update"),
                        str(payload.get("body") or ""),
                    )
                    updates = {
                        "status": "delivered",
                        "attempt_count": prior_attempts + 1,
                        "error_message": None,
                        "last_attempt_at": datetime.now(timezone.utc).isoformat(),
                    }
                except Exception as exc:  # noqa: BLE001
                    updates = {
                        "status": "failed",
                        "attempt_count": prior_attempts + 1,
                        "error_message": f"{type(exc).__name__}: {exc}",
                        "last_attempt_at": datetime.now(timezone.utc).isoformat(),
                    }
        else:
            raise ValueError(f"Unsupported delivery channel '{channel}'.")

        return await asyncio.to_thread(self._repository.update_delivery, delivery_id, updates)
