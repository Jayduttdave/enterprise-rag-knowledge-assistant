"""Document ingestion orchestration and management service."""

import time
import uuid
from datetime import datetime, timezone
from typing import List, Optional, Tuple
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from app.core.config import get_settings
from app.core.errors import (
    DocumentExtractionError,
    DocumentNotFoundError,
    DocumentProcessingError,
    DuplicateDocumentError,
    EmbeddingError,
)
from app.core.logging import get_logger
from app.database.models.chunk import DocumentChunk
from app.database.models.document import Document, DocumentStatus, IngestionJob
from app.ingestion.chunker import DocumentChunker
from app.ingestion.parsers.factory import get_parser
from app.ingestion.validator import validate_file
from app.schemas.document import (
    DocumentDetailResponse,
    DocumentListResponse,
    DocumentResponse,
    DocumentUploadResponse,
    IngestionJobResponse,
)
from app.services.embeddings import get_embedding_provider

logger = get_logger(__name__)
settings = get_settings()


class DocumentService:
    """Service orchestrating document validation, parsing, chunking, and database persistence."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def ingest_document(
        self,
        file_bytes: bytes,
        original_filename: str,
    ) -> DocumentUploadResponse:
        """
        Execute end-to-end ingestion pipeline:
        Validate -> Duplicate Check -> Parse -> Clean -> Chunk -> Batch Persist.
        """
        start_time = time.perf_counter()
        logger.info(f"Initiating document ingestion for '{original_filename}'")

        # 1. Validation and security inspection
        safe_filename, file_type, sha256_hash, file_size_bytes = validate_file(
            file_bytes=file_bytes,
            original_filename=original_filename,
            max_size_mb=settings.MAX_UPLOAD_SIZE_MB,
            allowed_extensions=settings.ALLOWED_EXTENSIONS,
        )

        # 2. Duplicate detection check (allow re-attempt if prior attempt was FAILED)
        existing_doc = await self.db.execute(
            select(Document).where(Document.file_hash_sha256 == sha256_hash)
        )
        existing = existing_doc.scalar_one_or_none()
        if existing is not None:
            if existing.status == DocumentStatus.FAILED:
                logger.info(f"Removing previously failed ingestion attempt for '{safe_filename}'")
                await self.db.delete(existing)
                await self.db.commit()
            else:
                logger.warning(
                    f"Duplicate upload detected: '{safe_filename}' matches hash {sha256_hash[:8]}...",
                    extra={"sha256": sha256_hash, "doc_filename": safe_filename},
                )
                raise DuplicateDocumentError(file_hash=sha256_hash, filename=original_filename)

        # 3. Create initial Document and IngestionJob records (status = PROCESSING)
        document = Document(
            filename=safe_filename,
            original_filename=original_filename,
            file_type=file_type,
            file_size_bytes=file_size_bytes,
            file_hash_sha256=sha256_hash,
            status=DocumentStatus.PROCESSING,
            doc_metadata={"source": "api_upload"},
        )
        self.db.add(document)
        await self.db.flush()  # Populates document.id UUID

        job = IngestionJob(
            document_id=document.id,
            status=DocumentStatus.PROCESSING,
            total_chunks=0,
        )
        self.db.add(job)
        await self.db.commit()

        # 4. Parse, Chunk, and Persist with fault tolerance
        try:
            # Parse document using format parser
            parser = get_parser(file_type)
            parsed_doc = parser.parse(file_bytes, safe_filename)

            # Chunk document using token-aware chunker
            chunker = DocumentChunker(
                chunk_size=settings.DEFAULT_CHUNK_SIZE,
                chunk_overlap=settings.DEFAULT_CHUNK_OVERLAP,
            )
            raw_chunks = chunker.chunk_document(parsed_doc)

            if not raw_chunks:
                raise DocumentExtractionError("No valid text chunks could be produced from document.")

            # 5. Generate vector embeddings in batches using active embedding provider
            embedding_provider = get_embedding_provider()
            chunk_texts = [rc.content for rc in raw_chunks]
            embeddings = await embedding_provider.embed_texts(chunk_texts)

            # Map raw chunks and their vectors to database chunk models
            now_iso = datetime.now(timezone.utc).isoformat()
            chunk_models = []
            for i, rc in enumerate(raw_chunks):
                meta = dict(rc.metadata)
                meta.update(
                    {
                        "embedding_provider": embedding_provider.provider_name,
                        "embedding_model": embedding_provider.model_name,
                        "embedding_dimension": embedding_provider.dimension,
                        "embedded_at": now_iso,
                    }
                )
                chunk_model = DocumentChunk(
                    document_id=document.id,
                    chunk_index=rc.chunk_index,
                    content=rc.content,
                    page_number=rc.page_number,
                    token_count=rc.token_count,
                    embedding=embeddings[i],
                    chunk_metadata=meta,
                )
                chunk_models.append(chunk_model)

            # Batch insert chunks with embeddings
            self.db.add_all(chunk_models)

            # Update document and job records to COMPLETED
            document.status = DocumentStatus.COMPLETED
            doc_meta = dict(document.doc_metadata or {})
            doc_meta.update(parsed_doc.metadata)
            doc_meta["page_count"] = parsed_doc.total_pages
            doc_meta["chunk_count"] = len(chunk_models)
            doc_meta["embedding_provider"] = embedding_provider.provider_name
            doc_meta["embedding_model"] = embedding_provider.model_name
            doc_meta["embedding_dimension"] = embedding_provider.dimension
            doc_meta["embedded_chunks"] = len(chunk_models)
            document.doc_metadata = doc_meta

            job.status = DocumentStatus.COMPLETED
            job.total_chunks = len(chunk_models)

            await self.db.commit()

            duration_ms = round((time.perf_counter() - start_time) * 1000, 2)
            logger.info(
                f"Successfully ingested '{safe_filename}' ({len(chunk_models)} chunks, {duration_ms}ms)",
                extra={
                    "document_id": str(document.id),
                    "chunk_count": len(chunk_models),
                    "duration_ms": duration_ms,
                },
            )

            return DocumentUploadResponse(
                document_id=document.id,
                filename=safe_filename,
                file_type=file_type,
                status=DocumentStatus.COMPLETED.value,
                page_count=parsed_doc.total_pages,
                chunk_count=len(chunk_models),
                ingestion_duration_ms=duration_ms,
                message=f"Document '{safe_filename}' successfully processed and indexed into {len(chunk_models)} chunks.",
            )

        except Exception as exc:
            # Mark document and job as FAILED
            await self.db.rollback()
            logger.exception(f"Ingestion failed for '{safe_filename}': {str(exc)}")

            # Update status in a fresh transaction
            document.status = DocumentStatus.FAILED
            job.status = DocumentStatus.FAILED
            job.error_message = str(exc)
            self.db.add(document)
            self.db.add(job)
            await self.db.commit()

            if isinstance(exc, (DocumentExtractionError, DocumentProcessingError)):
                raise exc
            raise DocumentProcessingError(f"Internal ingestion pipeline error: {str(exc)}") from exc

    async def list_documents(self, skip: int = 0, limit: int = 50) -> DocumentListResponse:
        """Retrieve list of documents with total chunk counts."""
        # Query total count
        count_query = select(func.count(Document.id))
        total_count = (await self.db.execute(count_query)).scalar_one()

        # Query documents with chunk count aggregation
        query = (
            select(
                Document,
                func.count(DocumentChunk.id).label("total_chunks"),
            )
            .outerjoin(DocumentChunk, Document.id == DocumentChunk.document_id)
            .group_by(Document.id)
            .order_by(Document.created_at.desc())
            .offset(skip)
            .limit(limit)
        )
        result = await self.db.execute(query)
        rows = result.all()

        document_responses = []
        for doc, chunk_count in rows:
            resp = DocumentResponse(
                id=doc.id,
                filename=doc.filename,
                original_filename=doc.original_filename,
                file_type=doc.file_type,
                file_size_bytes=doc.file_size_bytes,
                status=doc.status.value if hasattr(doc.status, "value") else str(doc.status),
                total_chunks=chunk_count or 0,
                created_at=doc.created_at,
                updated_at=doc.updated_at,
            )
            document_responses.append(resp)

        page = (skip // limit) + 1 if limit > 0 else 1
        has_more = (skip + len(document_responses)) < total_count

        return DocumentListResponse(
            documents=document_responses,
            total_count=total_count,
            skip=skip,
            limit=limit,
            page=page,
            page_size=len(document_responses),
            has_more=has_more,
        )

    async def get_document(self, document_id: uuid.UUID) -> DocumentDetailResponse:
        """Retrieve detailed document metadata, ingestion job history, and chunk count."""
        # Query document
        query = select(Document).where(Document.id == document_id)
        result = await self.db.execute(query)
        doc = result.scalar_one_or_none()

        if doc is None:
            raise DocumentNotFoundError(document_id=str(document_id))

        # Query chunk count
        chunk_count_query = select(func.count(DocumentChunk.id)).where(DocumentChunk.document_id == document_id)
        chunk_count = (await self.db.execute(chunk_count_query)).scalar_one()

        # Query latest ingestion job
        job_query = (
            select(IngestionJob)
            .where(IngestionJob.document_id == document_id)
            .order_by(IngestionJob.created_at.desc())
            .limit(1)
        )
        latest_job = (await self.db.execute(job_query)).scalar_one_or_none()

        job_resp = None
        if latest_job:
            job_resp = IngestionJobResponse(
                id=latest_job.id,
                status=latest_job.status.value if hasattr(latest_job.status, "value") else str(latest_job.status),
                total_chunks=latest_job.total_chunks,
                error_message=latest_job.error_message,
                created_at=latest_job.created_at,
            )

        page_count = doc.doc_metadata.get("page_count")

        return DocumentDetailResponse(
            id=doc.id,
            filename=doc.filename,
            original_filename=doc.original_filename,
            file_type=doc.file_type,
            file_size_bytes=doc.file_size_bytes,
            file_hash_sha256=doc.file_hash_sha256,
            status=doc.status.value if hasattr(doc.status, "value") else str(doc.status),
            total_chunks=chunk_count,
            page_count=page_count,
            doc_metadata=doc.doc_metadata,
            created_at=doc.created_at,
            updated_at=doc.updated_at,
            latest_job=job_resp,
        )

    async def delete_document(self, document_id: uuid.UUID) -> bool:
        """Delete document by ID (cascade deletes related chunks and ingestion jobs)."""
        query = select(Document).where(Document.id == document_id)
        result = await self.db.execute(query)
        doc = result.scalar_one_or_none()

        if doc is None:
            raise DocumentNotFoundError(document_id=str(document_id))

        await self.db.delete(doc)
        await self.db.commit()
        logger.info(f"Deleted document {document_id} and associated chunks.")
        return True

    async def embed_document_chunks(
        self,
        document_id: uuid.UUID,
        force: bool = False,
    ) -> int:
        """
        Generate or update embeddings for chunks belonging to a document (Idempotent).
        
        Only computes embeddings for chunks that lack vectors, or when force=True,
        or when the existing vector was produced by a different model/dimension.
        Returns the count of chunks newly embedded.
        """
        # 1. Verify document exists
        doc_query = select(Document).where(Document.id == document_id)
        doc = (await self.db.execute(doc_query)).scalar_one_or_none()
        if doc is None:
            raise DocumentNotFoundError(document_id=str(document_id))

        # 2. Retrieve all chunks
        chunks_query = (
            select(DocumentChunk)
            .where(DocumentChunk.document_id == document_id)
            .order_by(DocumentChunk.chunk_index)
        )
        chunks = list((await self.db.execute(chunks_query)).scalars().all())

        if not chunks:
            logger.info(f"Document {document_id} has no chunks to embed.")
            return 0

        # 3. Determine which chunks require embedding
        provider = get_embedding_provider()
        chunks_to_embed: List[DocumentChunk] = []

        for chunk in chunks:
            needs_embedding = False
            if force or chunk.embedding is None:
                needs_embedding = True
            else:
                curr_model = chunk.chunk_metadata.get("embedding_model")
                curr_dim = chunk.chunk_metadata.get("embedding_dimension")
                if curr_model != provider.model_name or curr_dim != provider.dimension:
                    needs_embedding = True

            if needs_embedding:
                chunks_to_embed.append(chunk)

        if not chunks_to_embed:
            logger.info(
                f"All {len(chunks)} chunks for document '{doc.filename}' already have valid embeddings "
                f"matching model '{provider.model_name}' (dim={provider.dimension}). Skipping recalculation."
            )
            return 0

        # 4. Batch compute embeddings
        logger.info(
            f"Computing embeddings for {len(chunks_to_embed)}/{len(chunks)} chunks "
            f"of document '{doc.filename}' via {provider.provider_name}:{provider.model_name}"
        )
        texts = [c.content for c in chunks_to_embed]
        embeddings = await provider.embed_texts(texts)

        # 5. Update chunk vectors and metadata
        now_iso = datetime.now(timezone.utc).isoformat()
        for idx, chunk in enumerate(chunks_to_embed):
            chunk.embedding = embeddings[idx]
            meta = dict(chunk.chunk_metadata or {})
            meta.update(
                {
                    "embedding_provider": provider.provider_name,
                    "embedding_model": provider.model_name,
                    "embedding_dimension": provider.dimension,
                    "embedded_at": now_iso,
                }
            )
            chunk.chunk_metadata = meta

        # 6. Update document level metadata
        doc_meta = dict(doc.doc_metadata or {})
        doc_meta.update(
            {
                "embedding_provider": provider.provider_name,
                "embedding_model": provider.model_name,
                "embedding_dimension": provider.dimension,
                "embedded_chunks": len(chunks),
            }
        )
        doc.doc_metadata = doc_meta

        await self.db.commit()
        logger.info(f"Successfully embedded {len(chunks_to_embed)} chunks for document {document_id}")
        return len(chunks_to_embed)
