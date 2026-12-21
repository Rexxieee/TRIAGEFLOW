"""FastAPI application entry point for TriageFlow."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1 import health, knowledge, logs, metrics, tickets, webhooks
from app.core.config import Settings, get_settings
from app.core.rate_limit import SlidingWindowRateLimiter
from app.models.schemas import KBIngestRequest
from app.services.chunker import DocumentChunker
from app.services.embeddings import get_embedding_provider
from app.services.in_memory import get_local_kb_repository
from app.services.kb_service import KnowledgeBaseService


async def _seed_local_memory_sops(cfg: Settings) -> None:
    """Auto-seed the 6 SOP Markdown docs when running in `STORAGE_BACKEND=memory`."""
    repo = get_local_kb_repository()
    if repo.rows:
        return

    sops_dir = Path(__file__).resolve().parent.parent / "data" / "sops"
    if not sops_dir.exists():
        return

    kb_service = KnowledgeBaseService(
        repository=repo,
        embedding_provider=get_embedding_provider(cfg),
        chunker=DocumentChunker(
            chunk_size=cfg.chunk_size_words,
            chunk_overlap=cfg.chunk_overlap_words,
        ),
        expected_dimensions=cfg.embedding_dimensions,
    )

    for path in sorted(sops_dir.glob("*.md")):
        content = path.read_text(encoding="utf-8").strip()
        if not content:
            continue
        title = path.stem.lstrip("0123456789_- ").replace("_", " ").title()
        for line in content.splitlines():
            stripped = line.strip()
            if stripped.startswith("# "):
                title = stripped[2:].strip()
                break
        await kb_service.ingest_document(
            KBIngestRequest(
                doc_title=title,
                content=content,
                metadata={"source_file": path.name, "seed_pack": "triageflow-sops-v1"},
            )
        )


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and configure the FastAPI application instance."""
    cfg = settings or get_settings()

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        if cfg.storage_backend == "memory":
            await _seed_local_memory_sops(cfg)
        yield

    application = FastAPI(
        title=cfg.app_name,
        version="0.2.0",
        description="AI-powered IT & SaaS Workflow Automation and Ticket Triage Engine",
        lifespan=lifespan,
    )

    application.state.settings = cfg
    application.state.rate_limiter = SlidingWindowRateLimiter(
        max_requests=cfg.rate_limit_per_hour,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    application.include_router(health.router, prefix=cfg.api_v1_prefix)
    application.include_router(knowledge.router, prefix=cfg.api_v1_prefix)
    application.include_router(tickets.router, prefix=cfg.api_v1_prefix)
    application.include_router(webhooks.router, prefix=cfg.api_v1_prefix)
    application.include_router(metrics.router, prefix=cfg.api_v1_prefix)
    application.include_router(logs.router, prefix=cfg.api_v1_prefix)

    return application


app = create_app()
