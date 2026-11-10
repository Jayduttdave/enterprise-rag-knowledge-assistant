"""Integration tests for citation and evidence verification across retrieval and verification layers."""

import uuid
import pytest
from app.database.models.chunk import DocumentChunk
from app.database.models.document import Document, DocumentStatus
from app.schemas.verification import ClaimStatus, OverallVerificationStatus
from app.services.embeddings.factory import get_embedding_provider
from app.services.generation.mock import MockLLMProvider
from app.services.generation.rag import RAGGenerator
from app.services.reranking.cross_encoder import CrossEncoderReranker
from app.services.retrieval.reranked import RerankedRetriever
from app.services.verification.claim_extractor import ExtractedClaim, MockClaimExtractor
from app.services.verification.contradiction_detector import MockContradictionDetector
from app.services.verification.evidence_verifier import MockEvidenceVerifier
from app.services.verification.orchestrator import VerificationOrchestrator


@pytest.fixture
async def seeded_integration_docs(test_db):
    """Seed database with two documents containing detailed architectural and policy facts."""
    provider = get_embedding_provider()

    # Doc 1: Architecture doc
    doc1 = Document(
        id=uuid.uuid4(),
        filename="rag_architecture.pdf",
        original_filename="rag_architecture.pdf",
        file_type="pdf",
        file_size_bytes=1200,
        file_hash_sha256="hash_integ_verif_doc1",
        status=DocumentStatus.COMPLETED,
    )
    test_db.add(doc1)

    # Doc 2: Conflicting Policy doc
    doc2 = Document(
        id=uuid.uuid4(),
        filename="platform_requirements.pdf",
        original_filename="platform_requirements.pdf",
        file_type="pdf",
        file_size_bytes=900,
        file_hash_sha256="hash_integ_verif_doc2",
        status=DocumentStatus.COMPLETED,
    )
    test_db.add(doc2)
    await test_db.flush()

    doc1_texts = [
        "PostgreSQL 16 with pgvector supports HNSW vector indexing for nearest neighbor search.",
        "The system runtime supports Python 3.11 for microservice execution.",
    ]
    doc2_texts = [
        "The system runtime requires Python 3.12 only; Python 3.11 is strictly unsupported.",
        "All API endpoints enforce sub-50ms latency SLAs for cached responses.",
    ]

    all_texts = doc1_texts + doc2_texts
    embeddings = await provider.embed_texts(all_texts)

    for idx, t in enumerate(doc1_texts):
        chunk = DocumentChunk(
            id=uuid.uuid4(),
            document_id=doc1.id,
            chunk_index=idx,
            content=t,
            embedding=embeddings[idx],
            token_count=len(t.split()),
            page_number=1,
        )
        test_db.add(chunk)

    for idx, t in enumerate(doc2_texts):
        chunk = DocumentChunk(
            id=uuid.uuid4(),
            document_id=doc2.id,
            chunk_index=idx,
            content=t,
            embedding=embeddings[len(doc1_texts) + idx],
            token_count=len(t.split()),
            page_number=1,
        )
        test_db.add(chunk)

    await test_db.commit()
    return doc1, doc2


@pytest.mark.asyncio
async def test_end_to_end_grounded_answer_and_verification(test_db, seeded_integration_docs):
    """Verify integration flow: retrieval -> reranking -> grounded answer -> verification."""
    doc1, _ = seeded_integration_docs

    reranker = CrossEncoderReranker(model_name="cross-encoder/ms-marco-MiniLM-L-6-v2", batch_size=8, device="cpu")
    retriever = RerankedRetriever(db=test_db, reranker=reranker, default_candidate_k=10)

    mock_llm = MockLLMProvider(
        model_name="mock-llama3:8b",
        response_map={
            "hnsw": "PostgreSQL 16 with pgvector supports HNSW vector indexing [S1].",
        },
    )

    generator = RAGGenerator(db=test_db, reranked_retriever=retriever, llm_provider=mock_llm)
    ask_resp = await generator.answer(query="Does PostgreSQL support HNSW indexing?", top_k=2)

    assert ask_resp.evidence_sufficient is True
    assert len(ask_resp.sources) > 0

    orchestrator = VerificationOrchestrator()
    v_result = await orchestrator.verify(
        query=ask_resp.query,
        answer=ask_resp.answer,
        evidence_sufficient=ask_resp.evidence_sufficient,
        sources=ask_resp.sources,
    )

    assert v_result.status == OverallVerificationStatus.VERIFIED
    assert v_result.citation_coverage == 1.0
    assert len(v_result.claims) == 1
    assert v_result.claims[0].status == ClaimStatus.SUPPORTED
    assert len(v_result.claims[0].evidence) > 0
    assert v_result.claims[0].evidence[0].source_id == "S1"
    assert v_result.invalid_citations == []


@pytest.mark.asyncio
async def test_integration_contradiction_detection_across_documents(test_db, seeded_integration_docs):
    """Verify contradiction detection when retrieval returns contradictory passages from different documents."""
    doc1, doc2 = seeded_integration_docs

    reranker = CrossEncoderReranker(model_name="cross-encoder/ms-marco-MiniLM-L-6-v2", batch_size=8, device="cpu")
    retriever = RerankedRetriever(db=test_db, reranker=reranker, default_candidate_k=10)

    # Retrieval retrieves both Python 3.11 and Python 3.12 passages
    mock_llm = MockLLMProvider(
        model_name="mock-llama3:8b",
        response_map={
            "python": "The system runtime supports Python 3.11 [S1].",
        },
    )

    generator = RAGGenerator(db=test_db, reranked_retriever=retriever, llm_provider=mock_llm)
    ask_resp = await generator.answer(query="What Python runtime is supported?", top_k=4)

    assert len(ask_resp.sources) >= 2

    orchestrator = VerificationOrchestrator()
    v_result = await orchestrator.verify(
        query=ask_resp.query,
        answer=ask_resp.answer,
        evidence_sufficient=ask_resp.evidence_sufficient,
        sources=ask_resp.sources,
    )

    # Contradiction detector should flag the conflict between Python 3.11 and 3.12
    assert v_result.status == OverallVerificationStatus.CONTRADICTED
    assert v_result.summary.contradicted >= 1
    contradicted_claim = next(c for c in v_result.claims if c.status == ClaimStatus.CONTRADICTED)
    assert any(ev.evidence_type.value == "contradictory" for ev in contradicted_claim.evidence)


@pytest.mark.asyncio
async def test_integration_invalid_citation_and_unsupported_claim(test_db, seeded_integration_docs):
    """Verify that hallucinated citations and unsupported claims are properly marked."""
    doc1, _ = seeded_integration_docs

    reranker = CrossEncoderReranker(model_name="cross-encoder/ms-marco-MiniLM-L-6-v2", batch_size=8, device="cpu")
    retriever = RerankedRetriever(db=test_db, reranker=reranker, default_candidate_k=10)

    # LLM hallucinates S99 and makes an unsupported claim
    mock_llm = MockLLMProvider(
        model_name="mock-llama3:8b",
        response_map={
            "redis": "Redis is used for all persistent transactional storage [S99].",
        },
    )

    generator = RAGGenerator(db=test_db, reranked_retriever=retriever, llm_provider=mock_llm)
    ask_resp = await generator.answer(query="What is used for Redis storage?", top_k=2)

    orchestrator = VerificationOrchestrator()
    v_result = await orchestrator.verify(
        query=ask_resp.query,
        answer=ask_resp.answer,
        evidence_sufficient=ask_resp.evidence_sufficient,
        sources=ask_resp.sources,
    )

    assert "S99" in v_result.invalid_citations
    assert v_result.status == OverallVerificationStatus.UNVERIFIED
    assert v_result.summary.unsupported >= 1
    assert v_result.citation_coverage == 0.0
