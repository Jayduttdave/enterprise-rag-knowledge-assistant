"""API integration tests for document upload, listing, details, and deletion."""

from pathlib import Path
import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_upload_pdf_document(async_client: AsyncClient, fixtures_dir: Path):
    """Test successful upload and end-to-end processing of a PDF file."""
    pdf_bytes = (fixtures_dir / "sample.pdf").read_bytes()
    files = {"file": ("sample.pdf", pdf_bytes, "application/pdf")}

    response = await async_client.post("/api/v1/documents/upload", files=files)
    assert response.status_code == 201
    data = response.json()

    assert data["filename"] == "sample.pdf"
    assert data["file_type"] == "pdf"
    assert data["status"] == "COMPLETED"
    assert data["page_count"] == 3
    assert data["chunk_count"] >= 3
    assert data["ingestion_duration_ms"] > 0
    assert "document_id" in data


@pytest.mark.asyncio
async def test_upload_duplicate_rejection(async_client: AsyncClient, fixtures_dir: Path):
    """Test duplicate detection rejects an identical file with 409 Conflict."""
    pdf_bytes = (fixtures_dir / "sample.pdf").read_bytes()
    files = {"file": ("sample.pdf", pdf_bytes, "application/pdf")}

    # First upload succeeds
    res1 = await async_client.post("/api/v1/documents/upload", files=files)
    assert res1.status_code == 201

    # Second upload of the identical file should fail with 409
    files_dup = {"file": ("sample_renamed.pdf", pdf_bytes, "application/pdf")}
    res2 = await async_client.post("/api/v1/documents/upload", files=files_dup)
    assert res2.status_code == 409
    data = res2.json()
    assert "already exists" in data["error"]["message"].lower()


@pytest.mark.asyncio
async def test_upload_docx_document(async_client: AsyncClient, fixtures_dir: Path):
    """Test successful upload and processing of a DOCX file."""
    docx_bytes = (fixtures_dir / "sample.docx").read_bytes()
    files = {
        "file": (
            "sample.docx",
            docx_bytes,
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        )
    }

    response = await async_client.post("/api/v1/documents/upload", files=files)
    assert response.status_code == 201
    data = response.json()
    assert data["filename"] == "sample.docx"
    assert data["file_type"] == "docx"
    assert data["status"] == "COMPLETED"
    assert data["chunk_count"] >= 1


@pytest.mark.asyncio
async def test_upload_txt_document(async_client: AsyncClient, fixtures_dir: Path):
    """Test successful upload and processing of a TXT file."""
    txt_bytes = (fixtures_dir / "sample.txt").read_bytes()
    files = {"file": ("runbook.txt", txt_bytes, "text/plain")}

    response = await async_client.post("/api/v1/documents/upload", files=files)
    assert response.status_code == 201
    data = response.json()
    assert data["filename"] == "runbook.txt"
    assert data["file_type"] == "txt"
    assert data["status"] == "COMPLETED"


@pytest.mark.asyncio
async def test_upload_unsupported_file_type(async_client: AsyncClient):
    """Test upload rejection for unsupported file extensions."""
    fake_zip = b"PK\x03\x04\x14\x00\x00\x00" + b"dummy data"
    files = {"file": ("archive.zip", fake_zip, "application/zip")}

    response = await async_client.post("/api/v1/documents/upload", files=files)
    assert response.status_code == 415
    data = response.json()
    assert "Unsupported file format '.zip'" in data["error"]["message"]


@pytest.mark.asyncio
async def test_document_lifecycle_list_get_delete(async_client: AsyncClient, fixtures_dir: Path):
    """Test document listing, detail lookup, and cascade deletion lifecycle."""
    # 1. Upload a document
    txt_bytes = (fixtures_dir / "sample.txt").read_bytes()
    files = {"file": ("lifecycle.txt", txt_bytes, "text/plain")}
    upload_res = await async_client.post("/api/v1/documents/upload", files=files)
    doc_id = upload_res.json()["document_id"]

    # 2. List documents
    list_res = await async_client.get("/api/v1/documents")
    assert list_res.status_code == 200
    list_data = list_res.json()
    assert list_data["total_count"] >= 1
    matched = [d for d in list_data["documents"] if str(d["id"]) == doc_id]
    assert len(matched) == 1
    assert matched[0]["total_chunks"] >= 1

    # 3. Get document details
    detail_res = await async_client.get(f"/api/v1/documents/{doc_id}")
    assert detail_res.status_code == 200
    detail_data = detail_res.json()
    assert detail_data["id"] == doc_id
    assert detail_data["filename"] == "lifecycle.txt"
    assert detail_data["status"] == "COMPLETED"
    assert detail_data["latest_job"] is not None
    assert detail_data["latest_job"]["status"] == "COMPLETED"

    # 4. Delete document
    del_res = await async_client.delete(f"/api/v1/documents/{doc_id}")
    assert del_res.status_code == 200
    assert del_res.json()["success"] is True

    # 5. Verify 404 after deletion
    get_after_del = await async_client.get(f"/api/v1/documents/{doc_id}")
    assert get_after_del.status_code == 404

