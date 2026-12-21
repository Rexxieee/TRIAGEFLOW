"""Knowledge Base ingestion, management, and semantic search endpoints."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status

from app.core.config import get_settings
from app.core.database import get_supabase_client
from app.models.schemas import (
    KBDeleteResponse,
    KBDocumentListResponse,
    KBIngestRequest,
    KBIngestResponse,
    KBSearchRequest,
    KBSearchResponse,
)
from app.services.chunker import DocumentChunker
from app.services.embeddings import get_embedding_provider
from app.services.in_memory import get_local_kb_repository
from app.services.kb_service import (
    KnowledgeBaseService,
    KnowledgeRepository,
    SupabaseKnowledgeRepository,
)

router = APIRouter(prefix="/kb", tags=["knowledge-base"])


def get_kb_service() -> KnowledgeBaseService:
    """Dependency factory constructing the configured `KnowledgeBaseService`."""
    settings = get_settings()
    repository: KnowledgeRepository
    if settings.storage_backend == "memory":
        repository = get_local_kb_repository()
    else:
        client = get_supabase_client(settings)
        repository = SupabaseKnowledgeRepository(client)
    embedding_provider = get_embedding_provider(settings)
    chunker = DocumentChunker(
        chunk_size=settings.chunk_size_words,
        chunk_overlap=settings.chunk_overlap_words,
    )
    return KnowledgeBaseService(
        repository=repository,
        embedding_provider=embedding_provider,
        chunker=chunker,
        expected_dimensions=settings.embedding_dimensions,
    )


@router.post(
    "/ingest",
    response_model=KBIngestResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Ingest a Knowledge Base document",
)
async def ingest_document(
    payload: KBIngestRequest,
    kb_service: KnowledgeBaseService = Depends(get_kb_service),
) -> KBIngestResponse:
    """Chunk, embed, and store a Knowledge Base document."""
    try:
        return await kb_service.ingest_document(payload)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc


@router.get(
    "/documents",
    response_model=KBDocumentListResponse,
    summary="List distinct Knowledge Base documents",
)
async def list_documents(
    kb_service: KnowledgeBaseService = Depends(get_kb_service),
) -> KBDocumentListResponse:
    """List distinct ingested documents with chunk counts and timestamps."""
    documents = await kb_service.list_documents()
    return KBDocumentListResponse(documents=documents, total=len(documents))


@router.delete(
    "/documents/{doc_id}",
    response_model=KBDeleteResponse,
    summary="Delete a Knowledge Base document",
)
async def delete_document(
    doc_id: UUID,
    kb_service: KnowledgeBaseService = Depends(get_kb_service),
) -> KBDeleteResponse:
    """Delete all chunks belonging to the specified document ID."""
    deleted_chunks = await kb_service.delete_document(doc_id)
    if deleted_chunks == 0:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document '{doc_id}' not found.",
        )
    return KBDeleteResponse(doc_id=doc_id, deleted_chunks=deleted_chunks)


@router.post(
    "/search",
    response_model=KBSearchResponse,
    summary="Search Knowledge Base chunks via vector similarity",
)
async def search_knowledge_base(
    payload: KBSearchRequest,
    kb_service: KnowledgeBaseService = Depends(get_kb_service),
) -> KBSearchResponse:
    """Embed a query and retrieve ranked Knowledge Base chunks."""
    results = await kb_service.search(payload)
    return KBSearchResponse(query=payload.query, results=results, total=len(results))
