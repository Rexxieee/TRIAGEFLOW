"""Automated offline tests for TriageFlow Phase 1 (Health, Chunker, Embeddings, KB API)."""

from __future__ import annotations

import asyncio
import math
from datetime import datetime, timezone
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from app.api.v1.knowledge import get_kb_service
from app.main import create_app
from app.services.chunker import DocumentChunker, chunk_text
from app.services.embeddings import (
    DEFAULT_EMBEDDING_DIMENSIONS,
    EmbeddingProvider,
    GeminiEmbeddingProvider,
    MockEmbeddingProvider,
)
from app.services.kb_service import (
    KnowledgeBaseService,
    KnowledgeRepository,
    SupabaseKnowledgeRepository,
)


def _cosine_similarity(vec_a: list[float], vec_b: list[float]) -> float:
    dot = sum(a * b for a, b in zip(vec_a, vec_b, strict=True))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


class InMemoryKnowledgeRepository:
    """Mocked Supabase repository simulating `knowledge_chunks` and `match_knowledge_chunks`."""

    def __init__(self) -> None:
        self.rows: list[dict[str, Any]] = []

    def insert_chunks(self, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        now = datetime.now(timezone.utc)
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
                "created_at": now.isoformat(),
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
        documents.sort(key=lambda item: item["created_at"], reverse=True)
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
            similarity = _cosine_similarity(query_embedding, row["embedding"])
            if similarity >= match_threshold:
                scored.append(
                    {
                        "id": row["id"],
                        "doc_id": row["doc_id"],
                        "doc_title": row["doc_title"],
                        "content": row["content"],
                        "similarity": similarity,
                    }
                )
        scored.sort(key=lambda item: item["similarity"], reverse=True)
        return scored[:match_count]


@pytest.fixture
def mock_repo() -> InMemoryKnowledgeRepository:
    repo = InMemoryKnowledgeRepository()
    assert isinstance(repo, KnowledgeRepository)
    return repo


@pytest.fixture
def mock_embeddings() -> MockEmbeddingProvider:
    provider = MockEmbeddingProvider(dimensions=DEFAULT_EMBEDDING_DIMENSIONS)
    assert isinstance(provider, EmbeddingProvider)
    return provider


@pytest.fixture
def client(
    mock_repo: InMemoryKnowledgeRepository,
    mock_embeddings: MockEmbeddingProvider,
) -> TestClient:
    app = create_app()
    kb_service = KnowledgeBaseService(
        repository=mock_repo,
        embedding_provider=mock_embeddings,
        chunker=DocumentChunker(chunk_size=500, chunk_overlap=80),
        expected_dimensions=DEFAULT_EMBEDDING_DIMENSIONS,
    )
    app.dependency_overrides[get_kb_service] = lambda: kb_service
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# 1. Health Endpoint
# ---------------------------------------------------------------------------


def test_health_endpoint_returns_200(client: TestClient) -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "triageflow-api"}


# ---------------------------------------------------------------------------
# 2. Chunker Unit Tests
# ---------------------------------------------------------------------------


def test_chunker_handles_short_text() -> None:
    short_doc = "# VPN Quick Start\n\nOpen the VPN client and sign in with Okta SSO."
    chunks = chunk_text(short_doc, chunk_size=500, chunk_overlap=80)
    assert len(chunks) == 1
    assert chunks[0] == short_doc


def test_chunker_multi_paragraph_preserves_boundaries() -> None:
    paragraphs = [
        f"## Section {i}\n" + " ".join(f"p{i}_word{w}" for w in range(120))
        for i in range(8)
    ]
    document = "\n\n".join(paragraphs)

    chunks = chunk_text(document, chunk_size=500, chunk_overlap=80)

    assert len(chunks) >= 2
    for chunk in chunks:
        assert len(chunk.split()) <= 500

    # First chunk should contain complete initial paragraphs joined with blank lines.
    assert "\n\n" in chunks[0]
    assert paragraphs[0] in chunks[0]
    assert paragraphs[1] in chunks[0]
    # Final paragraph must be preserved in the final chunk.
    assert paragraphs[-1] in chunks[-1]


def test_chunker_enforces_overlap_boundaries() -> None:
    paragraphs = [
        " ".join(f"para{i}_tok{w}" for w in range(150))
        for i in range(6)
    ]
    document = "\n\n".join(paragraphs)

    chunks = chunk_text(document, chunk_size=500, chunk_overlap=80)
    assert len(chunks) == 3

    for previous_chunk, next_chunk in zip(chunks, chunks[1:], strict=False):
        prev_tail = previous_chunk.split()[-80:]
        next_head = next_chunk.split()[:80]
        assert prev_tail == next_head


def test_chunker_handles_single_oversized_paragraph() -> None:
    long_paragraph = " ".join(f"token{i}" for i in range(1100))
    chunks = chunk_text(long_paragraph, chunk_size=500, chunk_overlap=80)

    assert len(chunks) >= 3
    for chunk in chunks:
        assert len(chunk.split()) <= 500
    for previous_chunk, next_chunk in zip(chunks, chunks[1:], strict=False):
        assert previous_chunk.split()[-80:] == next_chunk.split()[:80]


@pytest.mark.parametrize("empty_value", ["", "   ", "\n\n\t  \r\n"])
def test_chunker_rejects_empty_input(empty_value: str) -> None:
    with pytest.raises(ValueError, match="empty"):
        chunk_text(empty_value)


def test_chunker_rejects_invalid_window_parameters() -> None:
    with pytest.raises(ValueError):
        DocumentChunker(chunk_size=0, chunk_overlap=0)
    with pytest.raises(ValueError):
        DocumentChunker(chunk_size=100, chunk_overlap=100)
    with pytest.raises(ValueError):
        DocumentChunker(chunk_size=100, chunk_overlap=-5)


# ---------------------------------------------------------------------------
# 3. MockEmbeddingProvider Unit Tests
# ---------------------------------------------------------------------------


def test_mock_embedding_provider_deterministic_and_normalized(
    mock_embeddings: MockEmbeddingProvider,
) -> None:
    vec1 = asyncio.run(mock_embeddings.embed_text("Reset Okta MFA factor for locked user"))
    vec2 = asyncio.run(mock_embeddings.embed_text("Reset Okta MFA factor for locked user"))
    vec_similar = asyncio.run(mock_embeddings.embed_text("Okta MFA reset guide for user"))
    vec_unrelated = asyncio.run(mock_embeddings.embed_text("Quarterly invoice tax exemption policy"))

    assert len(vec1) == 768
    assert vec1 == vec2
    assert math.isclose(math.sqrt(sum(v * v for v in vec1)), 1.0, rel_tol=1e-6)
    assert _cosine_similarity(vec1, vec_similar) > _cosine_similarity(vec1, vec_unrelated)


def test_gemini_embedding_provider_uses_768_dimensions_and_normalizes() -> None:
    fake_embedding = MagicMock()
    fake_embedding.values = [2.0] * 768
    fake_response = MagicMock()
    fake_response.embeddings = [fake_embedding]

    fake_client = MagicMock()
    fake_client.aio.models.embed_content = AsyncMock(return_value=fake_response)

    with patch("app.services.embeddings.genai.Client", return_value=fake_client):
        provider = GeminiEmbeddingProvider(api_key="test-key-placeholder")
        assert isinstance(provider, EmbeddingProvider)
        vector = asyncio.run(provider.embed_text("VPN authentication error"))

    assert len(vector) == 768
    assert math.isclose(math.sqrt(sum(v * v for v in vector)), 1.0, rel_tol=1e-6)
    call_kwargs = fake_client.aio.models.embed_content.call_args.kwargs
    assert call_kwargs["model"] == "gemini-embedding-001"
    assert call_kwargs["contents"] == ["VPN authentication error"]
    assert call_kwargs["config"].output_dimensionality == 768


# ---------------------------------------------------------------------------
# 4. Knowledge Base Ingestion, Listing, Deletion & Search API Tests
# ---------------------------------------------------------------------------


def test_kb_ingest_chunks_embeds_and_persists(
    client: TestClient,
    mock_repo: InMemoryKnowledgeRepository,
) -> None:
    paragraphs = [
        f"Paragraph {i}: " + " ".join(f"network_vpn_step_{i}_{w}" for w in range(140))
        for i in range(6)
    ]
    payload = {
        "doc_title": "Corporate VPN Troubleshooting Runbook",
        "content": "\n\n".join(paragraphs),
        "metadata": {"category": "network", "owner": "it-ops"},
    }

    response = client.post("/api/v1/kb/ingest", json=payload)

    assert response.status_code == 201
    body = response.json()
    doc_id = UUID(body["doc_id"])
    assert body["doc_title"] == "Corporate VPN Troubleshooting Runbook"
    assert body["chunk_count"] >= 2

    assert len(mock_repo.rows) == body["chunk_count"]
    for idx, stored in enumerate(mock_repo.rows):
        assert stored["doc_id"] == str(doc_id)
        assert stored["doc_title"] == "Corporate VPN Troubleshooting Runbook"
        assert stored["chunk_index"] == idx
        assert stored["metadata"] == {"category": "network", "owner": "it-ops"}
        assert len(stored["embedding"]) == 768
        norm = math.sqrt(sum(val * val for val in stored["embedding"]))
        assert math.isclose(norm, 1.0, rel_tol=1e-6)


def test_kb_ingest_rejects_empty_content(client: TestClient) -> None:
    response = client.post(
        "/api/v1/kb/ingest",
        json={"doc_title": "Blank Doc", "content": "   \n\t  "},
    )
    assert response.status_code == 422


def test_kb_list_and_delete_documents(client: TestClient) -> None:
    first = client.post(
        "/api/v1/kb/ingest",
        json={
            "doc_title": "Billing FAQ",
            "content": "Invoices are issued on the first business day of every month.",
        },
    )
    second = client.post(
        "/api/v1/kb/ingest",
        json={
            "doc_title": "SSO Access Policy",
            "content": "\n\n".join(
                " ".join(f"sso_access_rule_{i}_{w}" for w in range(160)) for i in range(5)
            ),
        },
    )
    assert first.status_code == 201
    assert second.status_code == 201
    first_doc_id = first.json()["doc_id"]
    second_chunk_count = second.json()["chunk_count"]

    list_res = client.get("/api/v1/kb/documents")
    assert list_res.status_code == 200
    list_body = list_res.json()
    assert list_body["total"] == 2
    by_id = {doc["doc_id"]: doc for doc in list_body["documents"]}
    assert by_id[first_doc_id]["doc_title"] == "Billing FAQ"
    assert by_id[first_doc_id]["chunk_count"] == 1
    assert by_id[second.json()["doc_id"]]["chunk_count"] == second_chunk_count

    delete_res = client.delete(f"/api/v1/kb/documents/{first_doc_id}")
    assert delete_res.status_code == 200
    assert delete_res.json() == {"doc_id": first_doc_id, "deleted_chunks": 1}

    # Deleting an already deleted document returns 404.
    delete_again = client.delete(f"/api/v1/kb/documents/{first_doc_id}")
    assert delete_again.status_code == 404

    list_after = client.get("/api/v1/kb/documents")
    assert list_after.json()["total"] == 1


def test_kb_search_returns_ranked_matches_with_similarity_scores(client: TestClient) -> None:
    docs = [
        (
            "VPN Password Reset Guide",
            "To reset your corporate VPN password, open the Okta portal, select VPN credentials, "
            "verify your MFA device, and generate a new VPN password token.",
        ),
        (
            "VPN Client Installation",
            "Install the WireGuard VPN client on macOS or Windows and import your company profile.",
        ),
        (
            "Enterprise Billing & Invoices",
            "Annual SaaS subscription invoices can be downloaded from the billing dashboard "
            "or emailed to your accounts payable finance contact.",
        ),
    ]
    for title, content in docs:
        res = client.post("/api/v1/kb/ingest", json={"doc_title": title, "content": content})
        assert res.status_code == 201

    search_res = client.post(
        "/api/v1/kb/search",
        json={
            "query": "How do I reset my corporate VPN password with Okta MFA?",
            "match_threshold": 0.10,
            "match_count": 3,
        },
    )

    assert search_res.status_code == 200
    body = search_res.json()
    assert body["query"] == "How do I reset my corporate VPN password with Okta MFA?"
    results = body["results"]
    assert len(results) >= 1
    assert len(results) <= 3

    # Top match must be the VPN Password Reset Guide.
    assert results[0]["doc_title"] == "VPN Password Reset Guide"
    assert results[0]["similarity"] >= 0.10

    # Verify strictly descending similarity ranking.
    similarities = [item["similarity"] for item in results]
    assert similarities == sorted(similarities, reverse=True)


def test_supabase_repository_invokes_match_knowledge_chunks_rpc() -> None:
    mock_client = MagicMock()
    expected_row = {
        "id": str(uuid4()),
        "doc_id": str(uuid4()),
        "doc_title": "VPN Runbook",
        "content": "Reset VPN credentials in Okta.",
        "similarity": 0.91,
    }
    mock_client.rpc.return_value.execute.return_value.data = [expected_row]

    repo = SupabaseKnowledgeRepository(mock_client)
    query_vec = [0.01] * 768
    rows = repo.search_chunks(query_vec, match_threshold=0.75, match_count=5)

    assert rows == [expected_row]
    mock_client.rpc.assert_called_once_with(
        "match_knowledge_chunks",
        {
            "query_embedding": query_vec,
            "match_threshold": 0.75,
            "match_count": 5,
        },
    )
