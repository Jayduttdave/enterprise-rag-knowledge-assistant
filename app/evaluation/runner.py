"""Evaluation runner executing benchmark datasets across the enterprise RAG pipeline."""

import time
from typing import Any, Dict, List, Optional
import uuid
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.config import get_settings
from app.core.logging import get_logger
from app.evaluation.dataset import EvaluationDataset
from app.evaluation.evaluators.deterministic import DeterministicEvaluator
from app.evaluation.evaluators.llm_judge import BaseLLMJudge, LLMJudge, MockLLMJudge
from app.evaluation.metrics.aggregate import aggregate_run_metrics, compute_metrics_by_category
from app.evaluation.schemas import (
    CaseResult,
    EvaluationCase,
    EvaluationConfig,
    EvaluationMode,
    EvaluationReport,
    RetrievalStrategy,
)
from app.schemas.rag import SourceMetadata
from app.schemas.verification import VerificationResult
from app.services.embeddings.factory import get_embedding_provider
from app.services.generation.rag import RAGGenerator
from app.services.retrieval.hybrid import HybridRetriever
from app.services.retrieval.lexical import LexicalRetriever
from app.services.retrieval.reranked import RerankedRetriever
from app.services.retrieval.vector import VectorRetriever
from app.services.verification.orchestrator import VerificationOrchestrator

logger = get_logger(__name__)


class EvaluationRunner:
    """
    Orchestrates execution of an EvaluationDataset over the production RAG pipeline.
    """

    def __init__(
        self,
        db: AsyncSession,
        config: Optional[EvaluationConfig] = None,
        deterministic_evaluator: Optional[DeterministicEvaluator] = None,
        llm_judge: Optional[BaseLLMJudge] = None,
    ):
        self._db = db
        self._config = config or EvaluationConfig()
        self._deterministic_evaluator = deterministic_evaluator or DeterministicEvaluator()
        self._judge = llm_judge or (MockLLMJudge() if get_settings().is_testing else LLMJudge())
        self._embedding_provider = get_embedding_provider()

    async def _execute_retrieval(
        self,
        query: str,
        case: EvaluationCase,
        top_k: int,
        candidate_k: int,
    ) -> List[SourceMetadata]:
        """Execute retrieval query using the configured strategy."""
        strategy = self._config.retrieval_strategy
        doc_id = case.document_id_scope

        if strategy == RetrievalStrategy.VECTOR:
            retriever = VectorRetriever(db=self._db)
            res = await retriever.search(query=query, top_k=top_k, document_id=doc_id)
            return [
                SourceMetadata(
                    source_id=f"S{idx}",
                    chunk_id=item.chunk_id,
                    document_id=item.document_id,
                    document_filename=item.document_filename,
                    content=item.content,
                    page_number=item.page_number,
                    chunk_index=item.chunk_index,
                    token_count=item.token_count,
                    rerank_score=None,
                    rrf_score=None,
                    vector_rank=idx,
                )
                for idx, item in enumerate(res.results, start=1)
            ]

        elif strategy == RetrievalStrategy.LEXICAL:
            retriever = LexicalRetriever(db=self._db)
            res = await retriever.search(query=query, top_k=top_k, document_id=doc_id)
            return [
                SourceMetadata(
                    source_id=f"S{idx}",
                    chunk_id=item.chunk_id,
                    document_id=item.document_id,
                    document_filename=item.document_filename,
                    content=item.content,
                    page_number=item.page_number,
                    chunk_index=item.chunk_index,
                    token_count=item.token_count,
                    rerank_score=None,
                    rrf_score=None,
                    lexical_rank=idx,
                )
                for idx, item in enumerate(res.results, start=1)
            ]

        elif strategy == RetrievalStrategy.HYBRID:
            retriever = HybridRetriever(db=self._db)
            res = await retriever.search(query=query, top_k=top_k, document_id=doc_id)
            return [
                SourceMetadata(
                    source_id=f"S{idx}",
                    chunk_id=item.chunk_id,
                    document_id=item.document_id,
                    document_filename=item.document_filename,
                    content=item.content,
                    page_number=item.page_number,
                    chunk_index=item.chunk_index,
                    token_count=item.token_count,
                    rerank_score=None,
                    rrf_score=item.rrf_score,
                    vector_rank=item.vector_rank,
                    lexical_rank=item.lexical_rank,
                )
                for idx, item in enumerate(res.results, start=1)
            ]

        else:
            # Default: RERANKED
            retriever = RerankedRetriever(db=self._db)
            res = await retriever.search(
                query=query,
                top_k=top_k,
                candidate_k=candidate_k,
                document_id=doc_id,
            )
            return [
                SourceMetadata(
                    source_id=f"S{idx}",
                    chunk_id=item.chunk_id,
                    document_id=item.document_id,
                    document_filename=item.document_filename,
                    content=item.content,
                    page_number=item.page_number,
                    chunk_index=item.chunk_index,
                    token_count=item.token_count,
                    rerank_score=item.rerank_score,
                    rrf_score=item.rrf_score,
                    vector_rank=item.vector_rank,
                    lexical_rank=item.lexical_rank,
                )
                for idx, item in enumerate(res.results, start=1)
            ]

    @staticmethod
    def _is_case_failed(case: Optional[EvaluationCase], result: CaseResult) -> bool:
        """
        Determine whether an evaluation case experienced a functional/quality failure.
        
        A case is marked as failed (per Section 25) if:
        1. Retrieval missed relevant evidence (when relevant targets were expected and hit_rate@5 == 0.0).
        2. Model failed to refuse an unsupported query (when refusal was expected and refusal_accuracy == 0.0).
        3. Model made unsupported assertions (unsupported_claim_ratio > 0.0).
        4. Model contradicted verified evidence (contradicted_claim_ratio > 0.0).
        5. Citations were invalid or hallucinated (invalid_citation_rate > 0.0).
        6. Expected contradiction was missed (is_contradiction_expected and contradiction_detection_rate == 0.0).
        7. Scope restriction was violated (scope_compliance == 0.0).
        """
        if result.status == "error":
            return False

        m = result.individual_metrics
        if not m:
            return False

        if case:
            # 1. Retrieval missed target evidence (only if relevant targets were specified)
            has_targets = bool(case.relevant_document_ids or case.relevant_chunk_ids or case.relevant_keywords)
            if has_targets and m.get("hit_rate@5") == 0.0:
                return True

            # 2. Refusal failure
            if case.is_refusal_expected and m.get("refusal_accuracy") == 0.0:
                return True

            # 5. Missed expected contradiction
            if case.is_contradiction_expected and m.get("contradiction_detection_rate") == 0.0:
                return True

        # 3. Unsupported or contradicted claims
        if (m.get("unsupported_claim_ratio") or 0.0) > 0.0:
            return True
        if (m.get("contradicted_claim_ratio") or 0.0) > 0.0:
            return True

        # 4. Invalid citations
        if (m.get("invalid_citation_rate") or 0.0) > 0.0:
            return True

        # 6. Scope violation
        if m.get("scope_compliance") is not None and m.get("scope_compliance") == 0.0:
            return True

        return False

    async def run(
        self,
        dataset: EvaluationDataset,
    ) -> EvaluationReport:
        """
        Execute full evaluation workflow across all cases in the dataset.
        """
        run_id = f"eval-{uuid.uuid4().hex[:8]}"
        timestamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        logger.info(f"Starting evaluation run '{run_id}' (Dataset: {dataset.version}, Cases: {len(dataset)})")

        case_results: List[CaseResult] = []
        generator = RAGGenerator(db=self._db) if self._config.generation_enabled else None
        orchestrator = VerificationOrchestrator() if self._config.verification_enabled else None

        for case in dataset.cases:
            case_start = time.perf_counter()
            ret_ms = 0.0
            gen_ms = 0.0
            ver_ms = 0.0

            try:
                # 1. Retrieval
                t0 = time.perf_counter()
                retrieved_sources = await self._execute_retrieval(
                    query=case.question,
                    case=case,
                    top_k=self._config.top_k,
                    candidate_k=self._config.candidate_k,
                )
                ret_ms = round((time.perf_counter() - t0) * 1000, 2)

                generated_answer: Optional[str] = None
                verification_res: Optional[VerificationResult] = None
                is_refusal = False

                # 2. Generation & Verification (if FULL mode)
                if self._config.mode == EvaluationMode.FULL and generator is not None:
                    t1 = time.perf_counter()
                    ask_resp = await generator.answer(
                        query=case.question,
                        top_k=self._config.top_k,
                        candidate_k=self._config.candidate_k,
                        document_id=case.document_id_scope,
                    )
                    gen_ms = round((time.perf_counter() - t1) * 1000, 2)
                    generated_answer = ask_resp.answer
                    is_refusal = not ask_resp.evidence_sufficient
                    retrieved_sources = ask_resp.sources or retrieved_sources

                    if orchestrator is not None and self._config.verification_enabled:
                        t2 = time.perf_counter()
                        verification_res = await orchestrator.verify(
                            query=case.question,
                            answer=generated_answer,
                            evidence_sufficient=ask_resp.evidence_sufficient,
                            sources=retrieved_sources,
                        )
                        ver_ms = round((time.perf_counter() - t2) * 1000, 2)

                # 3. Optional Semantic Embedding Similarity
                pred_vec: Optional[List[float]] = None
                ref_vec: Optional[List[float]] = None
                if generated_answer and case.reference_answer:
                    try:
                        vecs = await self._embedding_provider.embed_texts([generated_answer, case.reference_answer])
                        pred_vec, ref_vec = vecs[0], vecs[1]
                    except Exception:
                        pass

                # 4. Deterministic Evaluation
                metrics = self._deterministic_evaluator.evaluate_case(
                    case=case,
                    retrieved_sources=retrieved_sources,
                    generated_answer=generated_answer,
                    verification=verification_res,
                    is_refusal=is_refusal,
                    prediction_vector=pred_vec,
                    reference_vector=ref_vec,
                )

                # 5. Optional LLM-as-a-Judge
                if self._config.judge_enabled and generated_answer:
                    judge_res = await self._judge.evaluate_answer(
                        question=case.question,
                        generated_answer=generated_answer,
                        retrieved_sources=retrieved_sources,
                        reference_answer=case.reference_answer,
                    )
                    metrics["llm_judge_score"] = judge_res.score

                total_case_ms = round((time.perf_counter() - case_start) * 1000, 2)

                case_results.append(
                    CaseResult(
                        case_id=case.case_id,
                        case_type=case.case_type,
                        question=case.question,
                        status="success",
                        retrieved_chunk_ids=[str(s.chunk_id) for s in retrieved_sources],
                        retrieved_document_ids=[str(s.document_id) for s in retrieved_sources],
                        generated_answer=generated_answer,
                        reference_answer=case.reference_answer,
                        is_refusal=is_refusal,
                        verification_summary=(
                            verification_res.summary.model_dump() if verification_res else None
                        ),
                        individual_metrics=metrics,
                        latency_ms=total_case_ms,
                        retrieval_latency_ms=ret_ms,
                        generation_latency_ms=gen_ms,
                        verification_latency_ms=ver_ms,
                    )
                )

            except Exception as exc:
                total_case_ms = round((time.perf_counter() - case_start) * 1000, 2)
                logger.error(
                    f"Error evaluating case '{case.case_id}': {type(exc).__name__}: {str(exc)}",
                    exc_info=True,
                )
                case_results.append(
                    CaseResult(
                        case_id=case.case_id,
                        case_type=case.case_type,
                        question=case.question,
                        status="error",
                        error_type=type(exc).__name__,
                        error_message=str(exc),
                        latency_ms=total_case_ms,
                    )
                )

        # 6. Aggregate Run Metrics and Identify Functional Failures
        cases_by_id = {c.case_id: c for c in dataset.cases}
        successful = [r for r in case_results if r.status == "success"]
        errored = [r for r in case_results if r.status == "error"]
        failed = [
            r for r in successful
            if self._is_case_failed(cases_by_id.get(r.case_id), r)
        ]

        aggregate_metrics = aggregate_run_metrics(successful)
        metrics_by_cat = compute_metrics_by_category(successful)

        return EvaluationReport(
            run_id=run_id,
            timestamp=timestamp,
            dataset_version=dataset.version,
            configuration=self._config,
            total_cases=len(dataset.cases),
            successful_cases=len(successful),
            failed_cases=len(failed),
            errored_cases=len(errored),
            metrics=aggregate_metrics,
            metrics_by_category=metrics_by_cat,
            case_results=case_results,
        )


async def main():
    """Command-line interface for executing the RAG evaluation runner."""
    import argparse
    import asyncio
    from pathlib import Path
    import sys
    from app.database.session import AsyncSessionLocal
    from app.evaluation.regression import RegressionChecker
    from app.evaluation.reporting import EvaluationReporter
    from app.evaluation.schemas import RegressionThresholds

    parser = argparse.ArgumentParser(description="Enterprise RAG Evaluation Runner")
    parser.add_argument("--dataset", type=str, default="v1", help="Dataset version or file path")
    parser.add_argument("--mode", type=str, choices=["full", "retrieval_only"], default="full")
    parser.add_argument(
        "--strategy",
        type=str,
        choices=["vector", "lexical", "hybrid", "reranked"],
        default="reranked",
    )
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--candidate-k", type=int, default=20)
    parser.add_argument("--regression", action="store_true", help="Assert metrics against regression thresholds")
    parser.add_argument("--output-dir", type=str, default="evaluation/reports")
    parser.add_argument("--db-url", type=str, default=None, help="Optional database connection URL override")
    args = parser.parse_args()

    dataset_path = Path(args.dataset)
    if not dataset_path.exists():
        dataset_path = Path("evaluation/datasets") / f"rag_eval_{args.dataset}.jsonl"

    dataset = EvaluationDataset.load_from_file(dataset_path)

    config = EvaluationConfig(
        dataset_version=dataset.version,
        mode=EvaluationMode(args.mode),
        retrieval_strategy=RetrievalStrategy(args.strategy),
        top_k=args.top_k,
        candidate_k=args.candidate_k,
    )

    if args.db_url:
        from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
        engine = create_async_engine(args.db_url)
        session_factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
        async with session_factory() as session:
            runner = EvaluationRunner(db=session, config=config)
            report = await runner.run(dataset)
        await engine.dispose()
    else:
        async with AsyncSessionLocal() as session:
            runner = EvaluationRunner(db=session, config=config)
            report = await runner.run(dataset)

    thresholds = RegressionThresholds()
    reg_result = RegressionChecker.check_thresholds(report, thresholds)
    report.regression_check = reg_result

    json_path, md_path = EvaluationReporter.save_reports(report, Path(args.output_dir))
    print(f"Evaluation run completed: {report.run_id}")
    print(f"JSON Report: {json_path}")
    print(f"Markdown Report: {md_path}")
    print(f"Regression Check: {'PASSED' if reg_result.passed else 'FAILED'}")

    if args.regression and not reg_result.passed:
        for v in reg_result.violations:
            print(f"  [VIOLATION] {v}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
