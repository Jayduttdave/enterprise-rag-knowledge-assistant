"""Document Chunk model with vector embeddings and full-text search tokens."""

import uuid
from typing import Any, Dict, List, Optional
from pgvector.sqlalchemy import Vector
from sqlalchemy import FetchedValue, ForeignKey, Index, Integer, JSON, Text, Uuid
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class DocumentChunk(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Stores intelligent text chunks with dense vector embeddings and lexical search tokens."""

    __tablename__ = "document_chunks"

    document_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    page_number: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    token_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    # Dense Vector Embedding (384 dimensions for all-MiniLM-L6-v2)
    embedding = mapped_column(
        Vector(384).with_variant(JSON(), "sqlite"),
        nullable=True,
    )

    # Generated tsvector for PostgreSQL full-text / sparse lexical search
    tsv_content = mapped_column(
        TSVECTOR().with_variant(Text(), "sqlite"),
        server_default=FetchedValue(),
        nullable=True,
    )

    chunk_metadata: Mapped[Dict[str, Any]] = mapped_column(
        JSONB().with_variant(JSON(), "sqlite"),
        default=dict,
        nullable=False,
    )

    # Relationships
    document = relationship("Document", back_populates="chunks")

    __table_args__ = (
        Index("ix_chunks_document_index", "document_id", "chunk_index"),
        # GIN index for rapid full-text search (PostgreSQL)
        Index("ix_chunks_tsv_content", "tsv_content", postgresql_using="gin"),
        # HNSW index for approximate nearest neighbor vector search (PostgreSQL + pgvector)
        Index(
            "ix_chunks_embedding_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
            postgresql_with={"m": 16, "ef_construction": 64},
        ),
    )

