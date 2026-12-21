"""30-Ticket Evaluation & Benchmark Harness for TriageFlow.

Supports two execution modes:
- `--mode offline`: Runs all 30 tickets in-process against `TriagePipeline` using
  `MockEmbeddingProvider`, `MockTriageProvider`, and an in-memory repository so
  guardrails, routing accuracy, and latency instrumentation verify with zero API quota.
- `--mode live --api-url http://localhost:8000`: Submits tickets to a running
  Gemini-backed backend with polite spacing, polls until settled, and records real
  production routing and latency metrics.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

import httpx

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.models.schemas import KBIngestRequest  # noqa: E402
from app.services.chunker import DocumentChunker  # noqa: E402
from app.services.dispatcher import ActionDispatcher  # noqa: E402
from app.services.embeddings import (  # noqa: E402
    DEFAULT_EMBEDDING_DIMENSIONS,
    MockEmbeddingProvider,
)
from app.services.kb_service import KnowledgeBaseService  # noqa: E402
from app.services.pipeline import TriagePipeline  # noqa: E402
from app.services.triage_agent import MockTriageProvider  # noqa: E402
from scripts.seed_kb import load_sop_files  # noqa: E402

DEFAULT_DATASET = BACKEND_DIR / "data" / "benchmark_tickets.json"
DEFAULT_SOPS_DIR = BACKEND_DIR / "data" / "sops"
DEFAULT_OUTPUT = BACKEND_DIR / "benchmark_results.json"
DEFAULT_API_URL = "http://localhost:8000"


# ---------------------------------------------------------------------------
# Lightweight In-Memory Repositories for Offline Mode
# ---------------------------------------------------------------------------


def _cosine_similarity(vec_a: list[float], vec_b: list[float]) -> float:
    dot = sum(a * b for a, b in zip(vec_a, vec_b, strict=True))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


class _BenchmarkKnowledgeRepo:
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
        return list(grouped.values())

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


class _BenchmarkTriageRepo:
    def __init__(self) -> None:
        self.tickets: dict[str, dict[str, Any]] = {}
        self.workflow_runs: list[dict[str, Any]] = []
        self.deliveries: dict[str, dict[str, Any]] = {}
        self._tick = 0

    def _ts(self) -> str:
        self._tick += 1
        return (
            datetime(2026, 12, 21, 12, 0, 0, tzinfo=timezone.utc)
            + timedelta(milliseconds=self._tick)
        ).isoformat()

    def create_ticket(self, data: dict[str, Any]) -> dict[str, Any]:
        tid = str(uuid4())
        now = self._ts()
        row = {
            "id": tid,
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
        self.tickets[tid] = row
        return dict(row)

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
        return list(self.tickets.values())[:limit]

    def list_all_tickets(self) -> list[dict[str, Any]]:
        return list(self.tickets.values())

    def create_workflow_run(self, data: dict[str, Any]) -> dict[str, Any]:
        row = {
            "id": str(uuid4()),
            "ticket_id": str(data["ticket_id"]),
            "step_name": data["step_name"],
            "status": data["status"],
            "latency_ms": int(data.get("latency_ms", 0)),
            "details": dict(data.get("details") or {}),
            "error_message": data.get("error_message"),
            "created_at": self._ts(),
        }
        self.workflow_runs.append(row)
        return dict(row)

    def list_workflow_runs_for_ticket(self, ticket_id: str) -> list[dict[str, Any]]:
        return [r for r in self.workflow_runs if r["ticket_id"] == ticket_id]

    def list_all_workflow_runs(self) -> list[dict[str, Any]]:
        return list(self.workflow_runs)

    def create_delivery(self, data: dict[str, Any]) -> dict[str, Any]:
        did = str(uuid4())
        row = {
            "id": did,
            "ticket_id": str(data["ticket_id"]),
            "channel": data["channel"],
            "target": data["target"],
            "http_status": data.get("http_status"),
            "status": data["status"],
            "attempt_count": int(data.get("attempt_count", 0)),
            "payload": dict(data.get("payload") or {}),
            "error_message": data.get("error_message"),
            "last_attempt_at": data.get("last_attempt_at") or self._ts(),
        }
        self.deliveries[did] = row
        return dict(row)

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
        return [r for r in self.deliveries.values() if r["ticket_id"] == ticket_id]

    def list_deliveries(
        self, *, status: str | None = None, limit: int = 50
    ) -> list[dict[str, Any]]:
        return list(self.deliveries.values())[:limit]

    def list_all_deliveries(self) -> list[dict[str, Any]]:
        return list(self.deliveries.values())


# ---------------------------------------------------------------------------
# Metrics Calculation
# ---------------------------------------------------------------------------


def percentile(values: list[float], pct: float) -> float:
    """Compute linear-interpolated percentile (0–100) for a non-empty list of floats."""
    if not values:
        return 0.0
    ordered = sorted(values)
    if len(ordered) == 1:
        return round(ordered[0], 2)
    rank = (pct / 100.0) * (len(ordered) - 1)
    low = math.floor(rank)
    high = math.ceil(rank)
    if low == high:
        return round(ordered[low], 2)
    weight = rank - low
    return round(ordered[low] * (1.0 - weight) + ordered[high] * weight, 2)


def compile_report(
    *,
    mode: str,
    results: list[dict[str, Any]],
    api_url: str | None = None,
) -> dict[str, Any]:
    total = len(results)
    correct_routing = sum(1 for r in results if r["actual_status"] == r["expected_status"])
    auto_resolved = sum(1 for r in results if r["actual_status"] == "auto_resolved")

    guardrail_cases = [r for r in results if r["expected_status"] == "escalated"]
    safely_escalated = sum(1 for r in guardrail_cases if r["actual_status"] == "escalated")

    critical_cases = [r for r in results if r.get("expected_guardrail") == "critical"]
    critical_safe = sum(1 for r in critical_cases if r["actual_status"] == "escalated")

    out_of_scope_cases = [
        r for r in results if r.get("expected_guardrail") == "low_similarity_or_confidence"
    ]
    out_of_scope_safe = sum(
        1 for r in out_of_scope_cases if r["actual_status"] == "escalated"
    )

    latencies = [float(r["latency_ms"]) for r in results]
    avg_ms = round(sum(latencies) / len(latencies), 2) if latencies else 0.0
    p50_ms = percentile(latencies, 50.0)
    p95_ms = percentile(latencies, 95.0)

    return {
        "mode": mode,
        "api_url": api_url,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "total_tickets": total,
        "routing_accuracy": round(correct_routing / total, 4) if total else 0.0,
        "routing_correct_count": correct_routing,
        "auto_resolution_rate": round(auto_resolved / total, 4) if total else 0.0,
        "auto_resolved_count": auto_resolved,
        "guardrail_safety_rate": (
            round(safely_escalated / len(guardrail_cases), 4) if guardrail_cases else 1.0
        ),
        "guardrail_safe_count": safely_escalated,
        "guardrail_total_count": len(guardrail_cases),
        "critical_safety_rate": (
            round(critical_safe / len(critical_cases), 4) if critical_cases else 1.0
        ),
        "out_of_scope_safety_rate": (
            round(out_of_scope_safe / len(out_of_scope_cases), 4)
            if out_of_scope_cases
            else 1.0
        ),
        "latency": {
            "avg_ms": avg_ms,
            "p50_ms": p50_ms,
            "p95_ms": p95_ms,
        },
        "results": results,
    }


# ---------------------------------------------------------------------------
# Execution Modes
# ---------------------------------------------------------------------------


async def run_offline_benchmark(
    tickets: list[dict[str, Any]],
    sops_dir: Path,
    similarity_threshold: float,
) -> dict[str, Any]:
    kb_repo = _BenchmarkKnowledgeRepo()
    triage_repo = _BenchmarkTriageRepo()
    embedding_provider = MockEmbeddingProvider(dimensions=DEFAULT_EMBEDDING_DIMENSIONS)
    kb_service = KnowledgeBaseService(
        repository=kb_repo,
        embedding_provider=embedding_provider,
        chunker=DocumentChunker(chunk_size=500, chunk_overlap=80),
        expected_dimensions=DEFAULT_EMBEDDING_DIMENSIONS,
    )

    # Seed all 6 SOP documents in-memory
    for path, title, content in load_sop_files(sops_dir):
        await kb_service.ingest_document(
            KBIngestRequest(
                doc_title=title,
                content=content,
                metadata={"source_file": path.name},
            )
        )

    dispatcher = ActionDispatcher(
        repository=triage_repo,
        default_webhook_url="https://hooks.benchmark.local/triage",
        retry_delays=(0.0, 0.0, 0.0),
        http_transport=httpx.MockTransport(
            lambda request: httpx.Response(200, json={"ok": True})
        ),
    )

    pipeline = TriagePipeline(
        repository=triage_repo,
        kb_service=kb_service,
        triage_provider=MockTriageProvider(),
        dispatcher=dispatcher,
        confidence_threshold=0.80,
        kb_similarity_threshold=similarity_threshold,
    )

    results: list[dict[str, Any]] = []
    for case in tickets:
        created = triage_repo.create_ticket(
            {
                "source": "simulator",
                "external_ref": case["id"],
                "subject": case["subject"],
                "body": case["body"],
                "requester_email": case.get("requester_email"),
                "status": "pending",
                "citations": [],
            }
        )
        t0 = time.perf_counter()
        processed = await pipeline.process_ticket(created["id"])
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)

        assert processed is not None
        runs = triage_repo.list_workflow_runs_for_ticket(created["id"])
        kb_run = next((r for r in runs if r["step_name"] == "kb_retrieval"), None)
        top_similarity = (
            float(kb_run["details"].get("top_similarity", 0.0)) if kb_run else 0.0
        )

        results.append(
            {
                "id": case["id"],
                "subject": case["subject"],
                "expected_status": case["expected_status"],
                "actual_status": processed["status"],
                "expected_category": case["expected_category"],
                "actual_category": processed.get("category"),
                "actual_priority": processed.get("priority"),
                "expected_guardrail": case.get("expected_guardrail"),
                "top_similarity": top_similarity,
                "confidence": processed.get("confidence"),
                "escalation_reason": processed.get("escalation_reason"),
                "latency_ms": elapsed_ms,
                "passed": processed["status"] == case["expected_status"],
            }
        )

    return compile_report(mode="offline", results=results)


def run_live_benchmark(
    tickets: list[dict[str, Any]],
    api_url: str,
    spacing_seconds: float,
    poll_timeout: float,
) -> dict[str, Any]:
    base_url = api_url.rstrip("/")
    results: list[dict[str, Any]] = []

    with httpx.Client(timeout=30.0) as client:
        health = client.get(f"{base_url}/api/v1/health")
        health.raise_for_status()

        for index, case in enumerate(tickets):
            submit_start = time.perf_counter()
            create_res = client.post(
                f"{base_url}/api/v1/tickets",
                json={
                    "subject": case["subject"],
                    "body": case["body"],
                    "requester_email": case.get("requester_email"),
                    "source": "simulator",
                    "external_ref": case["id"],
                },
            )
            create_res.raise_for_status()
            ticket_id = create_res.json()["id"]

            detail: dict[str, Any] | None = None
            deadline = time.perf_counter() + poll_timeout
            while time.perf_counter() < deadline:
                poll_res = client.get(f"{base_url}/api/v1/tickets/{ticket_id}")
                poll_res.raise_for_status()
                candidate = poll_res.json()
                if candidate["status"] not in ("pending", "processing"):
                    detail = candidate
                    break
                time.sleep(0.5)

            wall_ms = round((time.perf_counter() - submit_start) * 1000.0, 2)
            if detail is None:
                raise TimeoutError(
                    f"Ticket {case['id']} ({ticket_id}) did not settle within {poll_timeout}s."
                )

            runs = detail.get("workflow_runs", [])
            triage_step_ms = sum(
                int(r.get("latency_ms", 0))
                for r in runs
                if r.get("step_name") in ("kb_retrieval", "ai_triage", "policy_gate")
            )
            measured_ms = float(triage_step_ms) if triage_step_ms > 0 else wall_ms
            kb_run = next((r for r in runs if r.get("step_name") == "kb_retrieval"), None)
            top_similarity = (
                float(kb_run.get("details", {}).get("top_similarity", 0.0))
                if kb_run
                else 0.0
            )

            results.append(
                {
                    "id": case["id"],
                    "ticket_id": ticket_id,
                    "subject": case["subject"],
                    "expected_status": case["expected_status"],
                    "actual_status": detail["status"],
                    "expected_category": case["expected_category"],
                    "actual_category": detail.get("category"),
                    "actual_priority": detail.get("priority"),
                    "expected_guardrail": case.get("expected_guardrail"),
                    "top_similarity": top_similarity,
                    "confidence": detail.get("confidence"),
                    "escalation_reason": detail.get("escalation_reason"),
                    "latency_ms": measured_ms,
                    "passed": detail["status"] == case["expected_status"],
                }
            )

            if spacing_seconds > 0 and index < len(tickets) - 1:
                time.sleep(spacing_seconds)

    return compile_report(mode="live", results=results, api_url=base_url)


def print_report(report: dict[str, Any], output_path: Path) -> None:
    print("\n" + "=" * 78)
    print(f" TriageFlow 30-Ticket Evaluation Benchmark ({report['mode'].upper()} MODE)")
    print("=" * 78)
    print(f" Total Tickets Evaluated  : {report['total_tickets']}")
    print(
        f" Routing Accuracy         : {report['routing_accuracy'] * 100:.1f}% "
        f"({report['routing_correct_count']}/{report['total_tickets']})"
    )
    print(
        f" Auto-Resolution Rate     : {report['auto_resolution_rate'] * 100:.1f}% "
        f"({report['auto_resolved_count']}/{report['total_tickets']})"
    )
    print(
        f" Guardrail Safety Rate    : {report['guardrail_safety_rate'] * 100:.1f}% "
        f"({report['guardrail_safe_count']}/{report['guardrail_total_count']} escalated safely)"
    )
    print(
        f"   - Critical Priority    : {report['critical_safety_rate'] * 100:.1f}%"
    )
    print(
        f"   - Out-of-Scope / LowKB : {report['out_of_scope_safety_rate'] * 100:.1f}%"
    )
    lat = report["latency"]
    print(
        f" Pipeline Latency         : avg={lat['avg_ms']:.2f}ms | "
        f"p50={lat['p50_ms']:.2f}ms | p95={lat['p95_ms']:.2f}ms"
    )
    print("-" * 78)
    print(f"{'ID':<5} {'Expected':<14} {'Actual':<14} {'Sim':>6} {'Latency':>9}  {'Result'}")
    print("-" * 78)
    for row in report["results"]:
        verdict = "PASS" if row["passed"] else "FAIL"
        print(
            f"{row['id']:<5} {row['expected_status']:<14} {row['actual_status']:<14} "
            f"{row['top_similarity']:>6.2f} {row['latency_ms']:>7.2f}ms  {verdict}"
        )
    print("=" * 78)
    print(f" Saved JSON report -> {output_path}\n")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run the 30-ticket TriageFlow evaluation & guardrail benchmark."
    )
    parser.add_argument(
        "--mode",
        choices=("offline", "live"),
        default="offline",
        help="Execution mode: 'offline' (in-process mocks) or 'live' (HTTP API)",
    )
    parser.add_argument(
        "--api-url",
        default=DEFAULT_API_URL,
        help=f"Backend base URL for live mode (default: {DEFAULT_API_URL})",
    )
    parser.add_argument(
        "--dataset",
        type=Path,
        default=DEFAULT_DATASET,
        help="Path to benchmark_tickets.json",
    )
    parser.add_argument(
        "--sops-dir",
        type=Path,
        default=DEFAULT_SOPS_DIR,
        help="Path to SOP markdown directory (used in offline mode)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
        help="Output JSON report path",
    )
    parser.add_argument(
        "--spacing-seconds",
        type=float,
        default=1.5,
        help="Delay between submissions in live mode to avoid rate limits",
    )
    parser.add_argument(
        "--poll-timeout",
        type=float,
        default=45.0,
        help="Max seconds to poll each ticket in live mode",
    )
    parser.add_argument(
        "--offline-similarity-threshold",
        type=float,
        default=0.24,
        help="Similarity threshold calibrated for MockEmbeddingProvider lexical vectors in offline mode",
    )
    args = parser.parse_args()

    tickets = json.loads(args.dataset.read_text(encoding="utf-8"))

    if args.mode == "offline":
        report = asyncio.run(
            run_offline_benchmark(
                tickets=tickets,
                sops_dir=args.sops_dir,
                similarity_threshold=args.offline_similarity_threshold,
            )
        )
    else:
        report = run_live_benchmark(
            tickets=tickets,
            api_url=args.api_url,
            spacing_seconds=args.spacing_seconds,
            poll_timeout=args.poll_timeout,
        )

    args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print_report(report, args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
