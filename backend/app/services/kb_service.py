"""Knowledge Base repository abstraction and service layer."""

from __future__ import annotations

import asyncio
from datetime import datetime
from typing import Any, Protocol, runtime_checkable
from uuid import UUID, uuid4

from supabase import Client

from app.models.schemas import (
    KBDocumentSummary,
    KBIngestRequest,
    KBIngestResponse,
    KBSearchRequest,
    KBSearchResult,
)
from app.services.chunker import DocumentChunker
from app.services.embeddings import DEFAULT_EMBEDDING_DIMENSIONS, EmbeddingProvider


@runtime_checkable
class KnowledgeRepository(Protocol):
    """Persistence contract for `knowledge_chunks` storage and vector search."""

    def insert_chunks(self, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Persist a batch of chunk records and return inserted rows."""
        ...

    def list_documents(self) -> list[dict[str, Any]]:
        """Return distinct document summaries with doc_id, doc_title, chunk_count, created_at."""
        ...

    def delete_document(self, doc_id: str) -> int:
        """Delete all chunks for `doc_id` and return the count of deleted rows."""
        ...

    def search_chunks(
        self,
        query_embedding: list[float],
        match_threshold: float,
        match_count: int,
    ) -> list[dict[str, Any]]:
        """Execute vector similarity search and return ranked chunk rows."""
        ...


class SupabaseKnowledgeRepository:
    """Supabase/PostgREST implementation of `KnowledgeRepository`."""

    TABLE_NAME = "knowledge_chunks"
    SEARCH_RPC = "match_knowledge_chunks"

    def __init__(self, client: Client) -> None:
        self._client = client

    def insert_chunks(self, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if not rows:
            return []
        response = self._client.table(self.TABLE_NAME).insert(rows).execute()
        return list(response.data or [])

    def list_documents(self) -> list[dict[str, Any]]:
        response = (
            self._client.table(self.TABLE_NAME)
            .select("doc_id, doc_title, created_at")
            .order("created_at", desc=True)
            .execute()
        )
        rows = list(response.data or [])
        grouped: dict[str, dict[str, Any]] = {}

        for row in rows:
            doc_id = str(row["doc_id"])
            created_at = row["created_at"]
            if doc_id not in grouped:
                grouped[doc_id] = {
                    "doc_id": doc_id,
                    "doc_title": row["doc_title"],
                    "chunk_count": 1,
                    "created_at": created_at,
                }
            else:
                grouped[doc_id]["chunk_count"] += 1
                if str(created_at) < str(grouped[doc_id]["created_at"]):
                    grouped[doc_id]["created_at"] = created_at

        documents = list(grouped.values())
        documents.sort(key=lambda item: str(item["created_at"]), reverse=True)
        return documents

    def delete_document(self, doc_id: str) -> int:
        response = (
            self._client.table(self.TABLE_NAME)
            .delete()
            .eq("doc_id", doc_id)
            .execute()
        )
        return len(response.data or [])

    def search_chunks(
        self,
        query_embedding: list[float],
        match_threshold: float,
        match_count: int,
    ) -> list[dict[str, Any]]:
        response = self._client.rpc(
            self.SEARCH_RPC,
            {
                "query_embedding": query_embedding,
                "match_threshold": match_threshold,
                "match_count": match_count,
            },
        ).execute()
        return list(response.data or [])


class KnowledgeBaseService:
    """Coordinates document chunking, embedding generation, and vector persistence/search."""

    def __init__(
        self,
        repository: KnowledgeRepository,
        embedding_provider: EmbeddingProvider,
        chunker: DocumentChunker | None = None,
        expected_dimensions: int = DEFAULT_EMBEDDING_DIMENSIONS,
    ) -> None:
        self._repository = repository
        self._embedding_provider = embedding_provider
        self._chunker = chunker or DocumentChunker()
        self._expected_dimensions = expected_dimensions

    async def ingest_document(self, request: KBIngestRequest) -> KBIngestResponse:
        """Chunk a document, generate 768-dim embeddings, and persist chunks."""
        chunks = self._chunker.chunk(request.content)
        embeddings = await self._embedding_provider.embed_batch(chunks)

        if len(embeddings) != len(chunks):
            raise RuntimeError(
                f"Embedding count mismatch: expected {len(chunks)}, received {len(embeddings)}."
            )
        for vector in embeddings:
            if len(vector) != self._expected_dimensions:
                raise RuntimeError(
                    f"Embedding dimension mismatch: expected {self._expected_dimensions}, "
                    f"received {len(vector)}."
                )

        doc_id = uuid4()
        rows: list[dict[str, Any]] = [
            {
                "doc_id": str(doc_id),
                "doc_title": request.doc_title,
                "chunk_index": index,
                "content": chunk_content,
                "embedding": embedding,
                "metadata": request.metadata,
            }
            for index, (chunk_content, embedding) in enumerate(zip(chunks, embeddings, strict=True))
        ]

        await asyncio.to_thread(self._repository.insert_chunks, rows)

        return KBIngestResponse(
            doc_id=doc_id,
            doc_title=request.doc_title,
            chunk_count=len(chunks),
        )

    async def list_documents(self) -> list[KBDocumentSummary]:
        """List distinct documents stored in the Knowledge Base."""
        rows = await asyncio.to_thread(self._repository.list_documents)
        return [
            KBDocumentSummary(
                doc_id=UUID(str(row["doc_id"])),
                doc_title=str(row["doc_title"]),
                chunk_count=int(row["chunk_count"]),
                created_at=(
                    row["created_at"]
                    if isinstance(row["created_at"], datetime)
                    else datetime.fromisoformat(str(row["created_at"]).replace("Z", "+00:00"))
                ),
            )
            for row in rows
        ]

    async def delete_document(self, doc_id: UUID) -> int:
        """Delete all chunks belonging to `doc_id`."""
        return await asyncio.to_thread(self._repository.delete_document, str(doc_id))

    async def search(self, request: KBSearchRequest) -> list[KBSearchResult]:
        """Embed the search query and return ranked matching chunks."""
        query_embedding = await self._embedding_provider.embed_text(request.query)
        if len(query_embedding) != self._expected_dimensions:
            raise RuntimeError(
                f"Query embedding dimension mismatch: expected {self._expected_dimensions}, "
                f"received {len(query_embedding)}."
            )

        rows = await asyncio.to_thread(
            self._repository.search_chunks,
            query_embedding,
            request.match_threshold,
            request.match_count,
        )

        results = [
            KBSearchResult(
                id=UUID(str(row["id"])),
                doc_id=UUID(str(row["doc_id"])),
                doc_title=str(row["doc_title"]),
                content=str(row["content"]),
                similarity=float(row["similarity"]),
            )
            for row in rows
        ]
        results.sort(key=lambda item: item.similarity, reverse=True)
        return results
