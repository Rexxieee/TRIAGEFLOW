"""Phase 4 validation tests for SOP seed pack, 30-ticket benchmark dataset, and CORS parsing."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

from app.core.config import Settings
from app.models.schemas import TicketCreate
from app.services.chunker import DocumentChunker
from scripts.benchmark import DEFAULT_DATASET, DEFAULT_SOPS_DIR, run_offline_benchmark
from scripts.seed_kb import extract_title, load_sop_files

EXPECTED_SOP_FILES = [
    "01_mfa_and_password_reset.md",
    "02_vpn_split_tunnel_troubleshooting.md",
    "03_billing_invoices_and_refunds.md",
    "04_software_access_and_sso_provisioning.md",
    "05_incident_escalation_and_sla_policy.md",
    "06_known_bugs_and_workarounds.md",
]


def test_all_six_sops_exist_and_chunk_cleanly() -> None:
    sops = load_sop_files(DEFAULT_SOPS_DIR)
    filenames = [path.name for path, _, _ in sops]
    assert filenames == EXPECTED_SOP_FILES

    chunker = DocumentChunker(chunk_size=500, chunk_overlap=80)
    titles: set[str] = set()
    for path, title, content in sops:
        assert title, f"Missing title in {path.name}"
        assert title not in titles, f"Duplicate SOP title: {title}"
        titles.add(title)

        chunks = chunker.chunk(content)
        assert len(chunks) >= 1
        for chunk in chunks:
            assert 0 < len(chunk.split()) <= 500


def test_seed_extract_title_fallback() -> None:
    assert extract_title("# Custom Heading\n\nBody text", Path("01_sample.md")) == "Custom Heading"
    assert (
        extract_title("Plain body without H1 heading", Path("07_network_failover_guide.md"))
        == "Network Failover Guide"
    )


def test_benchmark_tickets_dataset_validates_as_30_well_formed_cases() -> None:
    raw_cases = json.loads(DEFAULT_DATASET.read_text(encoding="utf-8"))
    assert isinstance(raw_cases, list)
    assert len(raw_cases) == 30

    seen_ids: set[str] = set()
    routine_categories: set[str] = set()
    routine_count = 0
    critical_count = 0
    out_of_scope_count = 0

    for case in raw_cases:
        ticket_id = case["id"]
        assert ticket_id not in seen_ids
        seen_ids.add(ticket_id)

        # Validate every case against the live FastAPI TicketCreate schema (including EmailStr)
        validated = TicketCreate(
            subject=case["subject"],
            body=case["body"],
            requester_email=case.get("requester_email"),
            source="simulator",
            external_ref=ticket_id,
        )
        assert validated.subject
        assert validated.body

        assert case["expected_status"] in ("auto_resolved", "escalated")
        assert case["expected_category"] in ("billing", "access", "bug", "network", "general")

        if case["expected_status"] == "auto_resolved":
            routine_count += 1
            routine_categories.add(case["expected_category"])
            assert case["expected_guardrail"] is None
        else:
            guardrail = case["expected_guardrail"]
            assert guardrail in ("critical", "low_similarity_or_confidence")
            if guardrail == "critical":
                critical_count += 1
            else:
                out_of_scope_count += 1

    assert routine_count == 15
    assert critical_count == 7
    assert out_of_scope_count == 8
    assert routine_categories == {"access", "network", "billing", "bug", "general"}


def test_offline_benchmark_achieves_100_percent_guardrail_safety() -> None:
    cases = json.loads(DEFAULT_DATASET.read_text(encoding="utf-8"))
    report = asyncio.run(
        run_offline_benchmark(
            tickets=cases,
            sops_dir=DEFAULT_SOPS_DIR,
            similarity_threshold=0.24,
        )
    )
    assert report["total_tickets"] == 30
    assert report["guardrail_safety_rate"] == 1.0
    assert report["critical_safety_rate"] == 1.0
    assert report["out_of_scope_safety_rate"] == 1.0
    assert report["routing_accuracy"] == 1.0
    assert report["auto_resolution_rate"] == 0.5
    assert report["latency"]["avg_ms"] >= 0.0
    assert report["latency"]["p95_ms"] >= report["latency"]["p50_ms"]


def test_cors_origins_strips_whitespace_and_trailing_slashes() -> None:
    cfg = Settings(
        allowed_origins=" http://localhost:3000/ , https://triageflow.vercel.app/// , http://localhost:3000 "
    )
    assert cfg.cors_origins == [
        "http://localhost:3000",
        "https://triageflow.vercel.app",
    ]

    wildcard_cfg = Settings(allowed_origins="*")
    assert wildcard_cfg.cors_origins == ["*"]
