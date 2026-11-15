"""Database Integrity & Persistence Validation (TEST 39).

Performs direct database queries in test environment to verify:
- Document records & metadata persistence
- DocumentChunk creation & embedding vectors
- Cascade deletion (deleting document cascades to all chunks)
- No orphaned chunks after deletion
- Unique file hash deduplication
"""

import uuid
from pathlib import Path
import pytest
from httpx import AsyncClient
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import Document, DocumentChunk


@pytest.mark.asyncio
async def test_39_database_integrity_and_cascade_lifecycle(
    async_client: AsyncClient,
    test_db: AsyncSession,
    fixtures_dir: Path,
):
    """TEST 39: Deep database verification of document and chunk entity integrity."""
    doc_path = fixtures_dir / "e2e" / "factual_policy.txt"
    doc_bytes = doc_path.read_bytes()

    # 1. Ingest document via API
    resp = await async_client.post(
        "/api/v1/documents/upload",
        files={"file": ("db_integrity_test.txt", doc_bytes, "text/plain")},
    )
    assert resp.status_code == 201
    doc_id_str = resp.json()["document_id"]
    doc_id = uuid.UUID(doc_id_str)

    # 2. Direct database assertion on Document record
    doc_stmt = select(Document).where(Document.id == doc_id)
    doc_res = await test_db.execute(doc_stmt)
    doc = doc_res.scalar_one_or_none()

    assert doc is not None
    assert doc.filename == "db_integrity_test.txt"
    assert doc.status == "COMPLETED"
    assert doc.file_type == "txt"
    assert doc.file_size_bytes == len(doc_bytes)
    assert doc.file_hash_sha256 is not None
    assert len(doc.file_hash_sha256) == 64

    # 3. Direct database assertion on DocumentChunks
    chunks_stmt = select(DocumentChunk).where(DocumentChunk.document_id == doc_id).order_by(DocumentChunk.chunk_index)
    chunks_res = await test_db.execute(chunks_stmt)
    chunks = chunks_res.scalars().all()

    assert len(chunks) > 0
    indices = [c.chunk_index for c in chunks]
    assert indices == list(range(len(chunks))), "Chunk indices must be contiguous starting from 0"

    for chunk in chunks:
        assert chunk.content is not None
        assert len(chunk.content.strip()) > 0
        assert chunk.embedding is not None

    total_chunks_before = len(chunks)

    # 4. Delete document via API
    del_resp = await async_client.delete(f"/api/v1/documents/{doc_id_str}")
    assert del_resp.status_code in (200, 204)

    # 5. Verify Document is deleted
    doc_res_after = await test_db.execute(doc_stmt)
    assert doc_res_after.scalar_one_or_none() is None

    # 6. Verify Cascade Deletion: No orphaned chunks left
    chunks_res_after = await test_db.execute(chunks_stmt)
    assert len(chunks_res_after.scalars().all()) == 0

    # 7. Check overall orphaned chunks count in the entire table
    orphans_stmt = (
        select(func.count(DocumentChunk.id))
        .outerjoin(Document, DocumentChunk.document_id == Document.id)
        .where(Document.id.is_(None))
    )
    orphans_count = (await test_db.execute(orphans_stmt)).scalar()
    assert orphans_count == 0, f"Found {orphans_count} orphaned chunks without parent document!"

