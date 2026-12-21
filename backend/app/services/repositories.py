"""Persistence protocols and Supabase repository for tickets, workflow runs, and deliveries."""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable

from supabase import Client


@runtime_checkable
class TriageRepository(Protocol):
    """Persistence contract for tickets, workflow_runs, and webhook_deliveries."""

    # Tickets
    def create_ticket(self, data: dict[str, Any]) -> dict[str, Any]:
        """Insert a ticket row and return the persisted record."""
        ...

    def get_ticket(self, ticket_id: str) -> dict[str, Any] | None:
        """Fetch a ticket by UUID string or return None if missing."""
        ...

    def update_ticket(self, ticket_id: str, updates: dict[str, Any]) -> dict[str, Any] | None:
        """Update fields on an existing ticket and return the updated record."""
        ...

    def list_tickets(
        self,
        *,
        status: str | None = None,
        priority: str | None = None,
        category: str | None = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        """List tickets ordered by `created_at desc` with optional filters."""
        ...

    def list_all_tickets(self) -> list[dict[str, Any]]:
        """Return all tickets for KPI metric aggregation."""
        ...

    # Workflow Runs
    def create_workflow_run(self, data: dict[str, Any]) -> dict[str, Any]:
        """Insert a workflow step execution log."""
        ...

    def list_workflow_runs_for_ticket(self, ticket_id: str) -> list[dict[str, Any]]:
        """Return ordered workflow runs for a given ticket."""
        ...

    def list_all_workflow_runs(self) -> list[dict[str, Any]]:
        """Return all workflow runs for latency metric aggregation."""
        ...

    # Webhook Deliveries
    def create_delivery(self, data: dict[str, Any]) -> dict[str, Any]:
        """Insert a webhook/SMTP delivery audit record."""
        ...

    def get_delivery(self, delivery_id: str) -> dict[str, Any] | None:
        """Fetch a delivery record by UUID string or return None."""
        ...

    def update_delivery(self, delivery_id: str, updates: dict[str, Any]) -> dict[str, Any] | None:
        """Update an existing delivery record and return the updated row."""
        ...

    def list_deliveries_for_ticket(self, ticket_id: str) -> list[dict[str, Any]]:
        """Return delivery records for a given ticket."""
        ...

    def list_deliveries(
        self,
        *,
        status: str | None = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        """List recent deliveries ordered by `last_attempt_at desc`."""
        ...

    def list_all_deliveries(self) -> list[dict[str, Any]]:
        """Return all deliveries for KPI metric aggregation."""
        ...


class SupabaseTriageRepository:
    """Supabase/PostgREST implementation of `TriageRepository`."""

    TICKETS_TABLE = "tickets"
    WORKFLOW_RUNS_TABLE = "workflow_runs"
    DELIVERIES_TABLE = "webhook_deliveries"

    def __init__(self, client: Client) -> None:
        self._client = client

    # ------------------------------------------------------------------
    # Tickets
    # ------------------------------------------------------------------

    def create_ticket(self, data: dict[str, Any]) -> dict[str, Any]:
        response = self._client.table(self.TICKETS_TABLE).insert(data).execute()
        rows = list(response.data or [])
        if not rows:
            raise RuntimeError("Supabase failed to return created ticket row.")
        return rows[0]

    def get_ticket(self, ticket_id: str) -> dict[str, Any] | None:
        response = (
            self._client.table(self.TICKETS_TABLE)
            .select("*")
            .eq("id", ticket_id)
            .limit(1)
            .execute()
        )
        rows = list(response.data or [])
        return rows[0] if rows else None

    def update_ticket(self, ticket_id: str, updates: dict[str, Any]) -> dict[str, Any] | None:
        response = (
            self._client.table(self.TICKETS_TABLE)
            .update(updates)
            .eq("id", ticket_id)
            .execute()
        )
        rows = list(response.data or [])
        return rows[0] if rows else None

    def list_tickets(
        self,
        *,
        status: str | None = None,
        priority: str | None = None,
        category: str | None = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        query = self._client.table(self.TICKETS_TABLE).select("*")
        if status is not None:
            query = query.eq("status", status)
        if priority is not None:
            query = query.eq("priority", priority)
        if category is not None:
            query = query.eq("category", category)
        response = query.order("created_at", desc=True).limit(limit).execute()
        return list(response.data or [])

    def list_all_tickets(self) -> list[dict[str, Any]]:
        response = (
            self._client.table(self.TICKETS_TABLE)
            .select("id, status, category, priority, created_at")
            .execute()
        )
        return list(response.data or [])

    # ------------------------------------------------------------------
    # Workflow Runs
    # ------------------------------------------------------------------

    def create_workflow_run(self, data: dict[str, Any]) -> dict[str, Any]:
        response = self._client.table(self.WORKFLOW_RUNS_TABLE).insert(data).execute()
        rows = list(response.data or [])
        if not rows:
            raise RuntimeError("Supabase failed to return created workflow_run row.")
        return rows[0]

    def list_workflow_runs_for_ticket(self, ticket_id: str) -> list[dict[str, Any]]:
        response = (
            self._client.table(self.WORKFLOW_RUNS_TABLE)
            .select("*")
            .eq("ticket_id", ticket_id)
            .order("created_at", desc=False)
            .execute()
        )
        return list(response.data or [])

    def list_all_workflow_runs(self) -> list[dict[str, Any]]:
        response = (
            self._client.table(self.WORKFLOW_RUNS_TABLE)
            .select("id, ticket_id, step_name, status, latency_ms")
            .execute()
        )
        return list(response.data or [])

    # ------------------------------------------------------------------
    # Webhook Deliveries
    # ------------------------------------------------------------------

    def create_delivery(self, data: dict[str, Any]) -> dict[str, Any]:
        response = self._client.table(self.DELIVERIES_TABLE).insert(data).execute()
        rows = list(response.data or [])
        if not rows:
            raise RuntimeError("Supabase failed to return created webhook_delivery row.")
        return rows[0]

    def get_delivery(self, delivery_id: str) -> dict[str, Any] | None:
        response = (
            self._client.table(self.DELIVERIES_TABLE)
            .select("*")
            .eq("id", delivery_id)
            .limit(1)
            .execute()
        )
        rows = list(response.data or [])
        return rows[0] if rows else None

    def update_delivery(self, delivery_id: str, updates: dict[str, Any]) -> dict[str, Any] | None:
        response = (
            self._client.table(self.DELIVERIES_TABLE)
            .update(updates)
            .eq("id", delivery_id)
            .execute()
        )
        rows = list(response.data or [])
        return rows[0] if rows else None

    def list_deliveries_for_ticket(self, ticket_id: str) -> list[dict[str, Any]]:
        response = (
            self._client.table(self.DELIVERIES_TABLE)
            .select("*")
            .eq("ticket_id", ticket_id)
            .order("last_attempt_at", desc=True)
            .execute()
        )
        return list(response.data or [])

    def list_deliveries(
        self,
        *,
        status: str | None = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        query = self._client.table(self.DELIVERIES_TABLE).select("*")
        if status is not None:
            query = query.eq("status", status)
        response = query.order("last_attempt_at", desc=True).limit(limit).execute()
        return list(response.data or [])

    def list_all_deliveries(self) -> list[dict[str, Any]]:
        response = (
            self._client.table(self.DELIVERIES_TABLE)
            .select("id, channel, status")
            .execute()
        )
        return list(response.data or [])
