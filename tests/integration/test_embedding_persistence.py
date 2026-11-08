"""Integration tests for embedding generation, metadata persistence, and idempotency."""

from pathlib import Path
import uuid
import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.database.models.chunk import DocumentChunk
from app.database.models.document import Document
from app.services.document_service import DocumentService


@pytest.mark.asyncio
async def test_upload_persists_vector_embeddings_and_metadata(
    async_client: AsyncClient,
    test_db: AsyncSession,
    fixtures_dir: Path,
):
    """Verify that uploading a document generates and persists vector embeddings in chunks."""
    pdf_bytes = (fixtures_dir / "sample.pdf").read_bytes()
    files = {"file": ("policy_embedded.pdf", pdf_bytes, "application/pdf")}

    response = await async_client.post("/api/v1/documents/upload", files=files)
    assert response.status_code == 201
    upload_data = response.json()
    doc_id = uuid.UUID(upload_data["document_id"])

    # 1. Inspect chunks directly in the database
    query = (
        select(DocumentChunk)
        .where(DocumentChunk.document_id == doc_id)
        .order_by(DocumentChunk.chunk_index)
    )
    result = await test_db.execute(query)
    chunks = list(result.scalars().all())

    assert len(chunks) >= 3

    for chunk in chunks:
        # Verify embedding exists and has 384 dimensions
        assert chunk.embedding is not None
        assert len(chunk.embedding) == 384
        assert all(isinstance(v, float) for v in chunk.embedding)

        # Verify embedding metadata is present in chunk_metadata
        meta = chunk.chunk_metadata
        assert meta["embedding_provider"] == "sentence-transformers"
        assert meta["embedding_model"] == "all-MiniLM-L6-v2"
        assert meta["embedding_dimension"] == 384
        assert "embedded_at" in meta

    # 2. Inspect document-level metadata
    doc_query = select(Document).where(Document.id == doc_id)
    doc = (await test_db.execute(doc_query)).scalar_one()

    assert doc.doc_metadata["embedding_provider"] == "sentence-transformers"
    assert doc.doc_metadata["embedding_model"] == "all-MiniLM-L6-v2"
    assert doc.doc_metadata["embedding_dimension"] == 384
    assert doc.doc_metadata["embedded_chunks"] == len(chunks)


@pytest.mark.asyncio
async def test_embedding_generation_idempotency(
    test_db: AsyncSession,
    fixtures_dir: Path,
):
    """Verify that embed_document_chunks is idempotent and avoids redundant computations."""
    service = DocumentService(test_db)
    txt_bytes = (fixtures_dir / "sample.txt").read_bytes()

    upload_resp = await service.ingest_document(txt_bytes, "idempotent_test.txt")
    doc_id = upload_resp.document_id

    # Running embedding generation again without force should skip (0 newly embedded)
    newly_embedded = await service.embed_document_chunks(doc_id, force=False)
    assert newly_embedded == 0

    # Running with force=True should regenerate existing chunks without duplicating records
    forced_embedded = await service.embed_document_chunks(doc_id, force=True)
    assert forced_embedded == upload_resp.chunk_count

    # Verify no duplicate chunks were created
    count_query = select(DocumentChunk).where(DocumentChunk.document_id == doc_id)
    total_chunks = len(list((await test_db.execute(count_query)).scalars().all()))
    assert total_chunks == upload_resp.chunk_count


@pytest.mark.asyncio
async def test_api_does_not_leak_raw_embeddings(
    async_client: AsyncClient,
    fixtures_dir: Path,
):
    """Verify that API endpoints never expose raw embedding vector arrays to clients."""
    txt_bytes = (fixtures_dir / "sample.txt").read_bytes()
    files = {"file": ("safe_api.txt", txt_bytes, "text/plain")}

    # 1. Upload response
    upload_res = await async_client.post("/api/v1/documents/upload", files=files)
    assert upload_res.status_code == 201
    upload_body = upload_res.text
    assert "embedding" not in upload_body.lower() or "embedding_provider" in upload_body

    doc_id = upload_res.json()["document_id"]

    # 2. Document detail response
    detail_res = await async_client.get(f"/api/v1/documents/{doc_id}")
    assert detail_res.status_code == 200
    detail_body = detail_res.text
    # Should not contain raw float list
    detail_json = detail_res.json()
    assert "embedding" not in detail_json
    assert "chunks" not in detail_json or not any("embedding" in c for c in detail_json.get("chunks", []))

    # 3. Document list response
    list_res = await async_client.get("/api/v1/documents")
    assert list_res.status_code == 200
    list_json = list_res.json()
    for doc in list_json["documents"]:
        assert "embedding" not in doc

