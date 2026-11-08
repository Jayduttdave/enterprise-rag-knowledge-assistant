"""Evaluation run and evaluation result database models."""

import uuid
from typing import Any, Dict, List, Optional
from sqlalchemy import Boolean, Float, ForeignKey, Integer, JSON, String, Text, Uuid
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class EvaluationRun(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Tracks a complete test/evaluation run against the RAG pipeline."""

    __tablename__ = "evaluation_runs"

    run_name: Mapped[str] = mapped_column(String(255), nullable=False)
    pipeline_configuration: Mapped[Dict[str, Any]] = mapped_column(
        JSONB().with_variant(JSON(), "sqlite"),
        default=dict,
        nullable=False,
    )
    total_queries: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    avg_recall_at_k: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    avg_mrr: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    avg_faithfulness: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    avg_latency_ms: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    results: Mapped[List["EvaluationResult"]] = relationship(
        "EvaluationResult",
        back_populates="run",
        cascade="all, delete-orphan",
    )


class EvaluationResult(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Stores query-level evaluation metrics."""

    __tablename__ = "evaluation_results"

    run_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("evaluation_runs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    query: Mapped[str] = mapped_column(Text, nullable=False)
    expected_chunk_ids: Mapped[List[str]] = mapped_column(
        JSONB().with_variant(JSON(), "sqlite"),
        default=list,
        nullable=False,
    )
    retrieved_chunk_ids: Mapped[List[str]] = mapped_column(
        JSONB().with_variant(JSON(), "sqlite"),
        default=list,
        nullable=False,
    )
    generated_answer: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    recall_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    mrr_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    faithfulness_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    latency_ms: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    passed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    run: Mapped["EvaluationRun"] = relationship("EvaluationRun", back_populates="results")

