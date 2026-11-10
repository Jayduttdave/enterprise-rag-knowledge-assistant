"""Integration tests for EvaluationRunner: executing datasets, modes, reporting, and error resilience."""

from pathlib import Path
import uuid
import pytest
from app.database.models.chunk import DocumentChunk
from app.database.models.document import Document, DocumentStatus
from app.evaluation.dataset import EvaluationDataset
from app.evaluation.reporting import EvaluationReporter
from app.evaluation.runner import EvaluationRunner
from app.evaluation.schemas import (
    CaseType,
    EvaluationCase,
    EvaluationConfig,
    EvaluationMode,
    RetrievalStrategy,
)
from app.services.embeddings.factory import get_embedding_provider


@pytest.fixture
async def seeded_eval_database(test_db):
    """Seed in-memory database with representative document chunks for evaluation tests."""
    provider = get_embedding_provider()
    doc_id = uuid.uuid4()
    doc = Document(
        id=doc_id,
        filename="rag_specs.txt",
        original_filename="rag_specs.txt",
        file_type="txt",
        file_size_bytes=1000,
        file_hash_sha256="hash_eval_spec_001",
        status=DocumentStatus.COMPLETED,
    )
    test_db.add(doc)
    await test_db.flush()

    texts = [
        "PostgreSQL 16 with pgvector extension enables efficient vector similarity indexing using HNSW graphs.",
        "Lexical full-text search utilizes PostgreSQL tsvector and inverted GIN indices with cover density ranking.",
        "Reciprocal Rank Fusion merges dense semantic and sparse lexical rankings with smoothing constant k=60.",
        "Cross-Encoder reranking evaluates candidate query-chunk pairs jointly with full bidirectional self-attention.",
        "Incident escalation protocols dictate automated PagerDuty alerting within 5 minutes for SEV-1 outages.",
    ]
    embeddings = await provider.embed_texts(texts)

    for idx, (t, emb) in enumerate(zip(texts, embeddings)):
        chunk = DocumentChunk(
            id=uuid.uuid4(),
            document_id=doc_id,
            chunk_index=idx,
            content=t,
            embedding=emb,
            token_count=len(t.split()),
            page_number=1,
        )
        test_db.add(chunk)

    await test_db.commit()
    return doc


@pytest.mark.asyncio
async def test_evaluation_runner_full_mode(test_db, seeded_eval_database):
    """Verify EvaluationRunner executes full RAG pipeline across test dataset."""
    doc = seeded_eval_database

    cases = [
        EvaluationCase(
            case_id="eval-001",
            case_type=CaseType.FACTUAL,
            question="What vector index does PostgreSQL pgvector use?",
            expected_answer="HNSW",
            reference_answer="PostgreSQL uses HNSW graphs.",
            relevant_keywords=["HNSW", "pgvector"],
            relevant_document_ids=[str(doc.id)],
        ),
        EvaluationCase(
            case_id="eval-002",
            case_type=CaseType.UNSUPPORTED,
            question="What is the Redis persistence configuration?",
            expected_answer=None,
            reference_answer="I don't have enough information in the provided documents to answer that reliably.",
            is_refusal_expected=True,
        ),
    ]

    dataset = EvaluationDataset(version="test_v1", cases=cases)
    config = EvaluationConfig(
        dataset_version="test_v1",
        mode=EvaluationMode.FULL,
        retrieval_strategy=RetrievalStrategy.RERANKED,
        top_k=3,
        candidate_k=10,
    )

    runner = EvaluationRunner(db=test_db, config=config)
    report = await runner.run(dataset)

    assert report.total_cases == 2
    assert report.successful_cases == 2
    assert report.failed_cases == 0
    assert report.errored_cases == 0
    assert report.metrics.retrieval.recall_at_5 > 0.0
    assert report.metrics.grounding is not None
    assert report.metrics.grounding.refusal_accuracy == 1.0
    assert report.metrics.latency.mean_ms > 0.0


@pytest.mark.asyncio
async def test_evaluation_runner_retrieval_only_mode(test_db, seeded_eval_database):
    """Verify RETRIEVAL_ONLY mode skips generation while computing retrieval metrics."""
    doc = seeded_eval_database

    cases = [
        EvaluationCase(
            case_id="eval-ret-1",
            case_type=CaseType.TECHNICAL,
            question="What index type accelerates tsvector queries?",
            expected_answer="GIN",
            relevant_keywords=["GIN", "tsvector"],
            relevant_document_ids=[str(doc.id)],
        ),
    ]

    dataset = EvaluationDataset(version="test_v1", cases=cases)
    config = EvaluationConfig(
        dataset_version="test_v1",
        mode=EvaluationMode.RETRIEVAL_ONLY,
        retrieval_strategy=RetrievalStrategy.RERANKED,
        top_k=3,
    )

    runner = EvaluationRunner(db=test_db, config=config)
    report = await runner.run(dataset)

    assert report.total_cases == 1
    assert report.successful_cases == 1
    assert report.metrics.retrieval.recall_at_3 > 0.0
    # Generation latency should be 0.0
    assert report.metrics.latency.generation_mean_ms == 0.0


@pytest.mark.asyncio
async def test_evaluation_reporter_saves_json_and_markdown(test_db, seeded_eval_database, tmp_path):
    """Verify EvaluationReporter generates valid JSON and Markdown files on disk."""
    doc = seeded_eval_database
    case = EvaluationCase(
        case_id="eval-rep-1",
        case_type=CaseType.FACTUAL,
        question="How does hybrid retrieval combine search results?",
        expected_answer="RRF k=60",
        relevant_keywords=["RRF", "k=60"],
        relevant_document_ids=[str(doc.id)],
    )

    dataset = EvaluationDataset(version="test_v1", cases=[case])
    runner = EvaluationRunner(db=test_db)
    report = await runner.run(dataset)

    json_file, md_file = EvaluationReporter.save_reports(report, output_dir=tmp_path)

    assert json_file.exists()
    assert md_file.exists()
    assert json_file.stat().st_size > 0
    assert md_file.stat().st_size > 0

    md_text = md_file.read_text(encoding="utf-8")
    assert f"# RAG Evaluation Benchmark Report — Run `{report.run_id}`" in md_text
    assert "## 1. Information Retrieval Metrics" in md_text

