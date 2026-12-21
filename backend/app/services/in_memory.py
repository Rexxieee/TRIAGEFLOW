"""In-memory repository implementations for zero-credential local demo execution.

Activated only when `STORAGE_BACKEND=memory` (production default remains `supabase`).
"""

from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

_kb_repo_singleton: LocalMemoryKnowledgeRepository | None = None
_triage_repo_singleton: LocalMemoryTriageRepository | None = None


def _cosine_similarity(vec_a: list[float], vec_b: list[float]) -> float:
    dot = sum(a * b for a, b in zip(vec_a, vec_b, strict=True))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


class LocalMemoryKnowledgeRepository:
    """In-memory `KnowledgeRepository` for local sandbox runs without Supabase."""

    def __init__(self) -> None:
        self.rows: list[dict[str, Any]] = []

    def insert_chunks(self, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        now = datetime.now(timezone.utc).isoformat()
        inserted: list[dict[str, Any]] = []
        for row in rows:
            stored = {
                "id": str(uuid4()),
                "doc_id": str(row["doc_id"]),
                "doc_title": row["doc_title"],
                "chunk_index": int(row["chunk_index"]),
                "content": row["content"],
                "embedding": list(row["embedding"]),
                "metadata": dict(row.get("metadata") or {}),
                "created_at": now,
            }
            self.rows.append(stored)
            inserted.append(stored)
        return inserted

    def list_documents(self) -> list[dict[str, Any]]:
        grouped: dict[str, dict[str, Any]] = {}
        for row in self.rows:
            doc_id = row["doc_id"]
            if doc_id not in grouped:
                grouped[doc_id] = {
                    "doc_id": doc_id,
                    "doc_title": row["doc_title"],
                    "chunk_count": 1,
                    "created_at": row["created_at"],
                }
            else:
                grouped[doc_id]["chunk_count"] += 1
        documents = list(grouped.values())
        documents.sort(key=lambda item: str(item["created_at"]), reverse=True)
        return documents

    def delete_document(self, doc_id: str) -> int:
        before = len(self.rows)
        self.rows = [row for row in self.rows if row["doc_id"] != doc_id]
        return before - len(self.rows)

    def search_chunks(
        self,
        query_embedding: list[float],
        match_threshold: float,
        match_count: int,
    ) -> list[dict[str, Any]]:
        scored: list[dict[str, Any]] = []
        for row in self.rows:
            sim = _cosine_similarity(query_embedding, row["embedding"])
            if sim >= match_threshold:
                scored.append(
                    {
                        "id": row["id"],
                        "doc_id": row["doc_id"],
                        "doc_title": row["doc_title"],
                        "content": row["content"],
                        "similarity": sim,
                    }
                )
        scored.sort(key=lambda item: item["similarity"], reverse=True)
        return scored[:match_count]


class LocalMemoryTriageRepository:
    """In-memory `TriageRepository` for local sandbox runs without Supabase."""

    def __init__(self) -> None:
        self.tickets: dict[str, dict[str, Any]] = {}
        self.workflow_runs: list[dict[str, Any]] = []
        self.deliveries: dict[str, dict[str, Any]] = {}

    @staticmethod
    def _now_iso() -> str:
        return datetime.now(timezone.utc).isoformat()

    def create_ticket(self, data: dict[str, Any]) -> dict[str, Any]:
        ticket_id = str(uuid4())
        now = self._now_iso()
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

    def create_workflow_run(self, data: dict[str, Any]) -> dict[str, Any]:
        stored = {
            "id": str(uuid4()),
            "ticket_id": str(data["ticket_id"]),
            "step_name": data["step_name"],
            "status": data["status"],
            "latency_ms": int(data.get("latency_ms", 0)),
            "details": dict(data.get("details") or {}),
            "error_message": data.get("error_message"),
            "created_at": self._now_iso(),
        }
        self.workflow_runs.append(stored)
        return dict(stored)

    def list_workflow_runs_for_ticket(self, ticket_id: str) -> list[dict[str, Any]]:
        rows = [r for r in self.workflow_runs if r["ticket_id"] == ticket_id]
        rows.sort(key=lambda r: str(r["created_at"]))
        return [dict(r) for r in rows]

    def list_all_workflow_runs(self) -> list[dict[str, Any]]:
        return [dict(r) for r in self.workflow_runs]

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
            "last_attempt_at": data.get("last_attempt_at") or self._now_iso(),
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


def get_local_kb_repository() -> LocalMemoryKnowledgeRepository:
    global _kb_repo_singleton
    if _kb_repo_singleton is None:
        _kb_repo_singleton = LocalMemoryKnowledgeRepository()
    return _kb_repo_singleton


def get_local_triage_repository() -> LocalMemoryTriageRepository:
    global _triage_repo_singleton
    if _triage_repo_singleton is None:
        _triage_repo_singleton = LocalMemoryTriageRepository()
    return _triage_repo_singleton
