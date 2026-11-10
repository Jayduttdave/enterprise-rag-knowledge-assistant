"""Deterministic multi-metric evaluator combining retrieval, grounding, citation, and answer metrics."""

from typing import Any, Dict, List, Optional
import uuid
from app.evaluation.metrics.answer import (
    exact_match,
    lexical_answer_similarity,
    scope_compliance,
    semantic_answer_similarity,
)
from app.evaluation.metrics.citation import calculate_citation_metrics
from app.evaluation.metrics.context import context_relevance_lexical
from app.evaluation.metrics.grounding import calculate_grounding_metrics
from app.evaluation.metrics.retrieval import (
    hit_rate_at_k,
    ndcg_at_k,
    precision_at_k,
    recall_at_k,
    reciprocal_rank,
)
from app.evaluation.schemas import EvaluationCase
from app.schemas.rag import SourceMetadata
from app.schemas.verification import VerificationResult


class DeterministicEvaluator:
    """
    Computes transparent, reproducible, first-party mathematical evaluation metrics
    for a single evaluation case without requiring external LLM judge dependencies.
    """

    def evaluate_case(
        self,
        case: EvaluationCase,
        retrieved_sources: List[SourceMetadata],
        generated_answer: Optional[str] = None,
        verification: Optional[VerificationResult] = None,
        is_refusal: bool = False,
        prediction_vector: Optional[List[float]] = None,
        reference_vector: Optional[List[float]] = None,
    ) -> Dict[str, Optional[float]]:
        """
        Evaluate an individual case across all applicable deterministic metric suites.
        """
        metrics: Dict[str, Optional[float]] = {}

        # 1. Retrieval Metrics
        gold_targets = set(t.lower() for t in (case.relevant_chunk_ids + case.relevant_document_ids))
        if not gold_targets and case.relevant_keywords:
            gold_targets = set(kw.lower() for kw in case.relevant_keywords)

        retrieved_hits_per_rank: List[set] = []
        for src in retrieved_sources:
            identifiers = {
                str(src.chunk_id).lower(),
                str(src.document_id).lower(),
                src.document_filename.lower(),
            }
            stem = src.document_filename.lower()
            for ext in (".pdf", ".docx", ".txt", ".md"):
                if stem.endswith(ext):
                    stem = stem[:-len(ext)]
            identifiers.add(stem)

            content_lower = src.content.lower()
            for kw in case.relevant_keywords:
                if kw.lower() in content_lower:
                    identifiers.add(kw.lower())

            hits = {t for t in gold_targets if any(t == ident or t in ident for ident in identifiers)}
            retrieved_hits_per_rank.append(hits)

        def _calc_recall_at_k(k_val: int) -> float:
            if not gold_targets or k_val <= 0:
                return 0.0
            accum_hits = set()
            for h in retrieved_hits_per_rank[:k_val]:
                accum_hits.update(h)
            return round(len(accum_hits) / len(gold_targets), 4)

        def _calc_precision_at_k(k_val: int) -> float:
            if k_val <= 0 or not retrieved_hits_per_rank:
                return 0.0
            credited = set()
            hits_count = 0
            for h in retrieved_hits_per_rank[:k_val]:
                new_hits = h - credited
                if new_hits:
                    hits_count += 1
                    credited.update(new_hits)
            return round(min(1.0, hits_count / k_val), 4)

        def _calc_hit_rate_at_k(k_val: int) -> float:
            if not gold_targets or k_val <= 0:
                return 0.0
            return 1.0 if any(len(h) > 0 for h in retrieved_hits_per_rank[:k_val]) else 0.0

        def _calc_mrr() -> float:
            for rank_idx, h in enumerate(retrieved_hits_per_rank, start=1):
                if len(h) > 0:
                    return round(1.0 / rank_idx, 4)
            return 0.0

        def _calc_ndcg_at_k(k_val: int) -> float:
            import math
            if not gold_targets or k_val <= 0 or not retrieved_hits_per_rank:
                return 0.0
            dcg = 0.0
            credited = set()
            for idx, h in enumerate(retrieved_hits_per_rank[:k_val], start=1):
                new_hits = h - credited
                if new_hits:
                    dcg += 1.0 / math.log2(idx + 1.0)
                    credited.update(new_hits)
            ideal_count = min(len(gold_targets), k_val)
            idcg = sum(1.0 / math.log2(idx + 1.0) for idx in range(1, ideal_count + 1))
            if idcg == 0.0:
                return 0.0
            return round(min(1.0, max(0.0, dcg / idcg)), 4)

        metrics["recall@1"] = _calc_recall_at_k(1)
        metrics["recall@3"] = _calc_recall_at_k(3)
        metrics["recall@5"] = _calc_recall_at_k(5)
        metrics["recall@10"] = _calc_recall_at_k(10)

        metrics["precision@1"] = _calc_precision_at_k(1)
        metrics["precision@3"] = _calc_precision_at_k(3)
        metrics["precision@5"] = _calc_precision_at_k(5)

        metrics["hit_rate@1"] = _calc_hit_rate_at_k(1)
        metrics["hit_rate@3"] = _calc_hit_rate_at_k(3)
        metrics["hit_rate@5"] = _calc_hit_rate_at_k(5)

        metrics["mrr"] = _calc_mrr()
        metrics["ndcg@5"] = _calc_ndcg_at_k(5)

        # 2. Context Relevance (Lexical)
        contents = [src.content for src in retrieved_sources]
        metrics["context_relevance_lexical"] = context_relevance_lexical(
            question=case.question,
            retrieved_chunk_contents=contents,
        )

        # 3. Grounding Metrics (Derived from Phase 9 Verification)
        grounding_data = calculate_grounding_metrics(
            verification=verification,
            is_refusal_expected=case.is_refusal_expected,
            is_contradiction_expected=case.is_contradiction_expected,
            is_actual_refusal=is_refusal,
        )
        metrics.update(grounding_data)

        # 4. Citation Metrics
        cited_ids = []
        if verification is not None:
            for c in verification.claims:
                cited_ids.extend(c.source_ids)
        citation_data = calculate_citation_metrics(
            verification=verification,
            all_cited_source_ids=cited_ids,
        )
        metrics.update(citation_data)

        # 5. Answer Relevance Metrics
        if generated_answer is not None:
            if case.expected_answer is not None:
                metrics["exact_match"] = exact_match(generated_answer, case.expected_answer)
            else:
                metrics["exact_match"] = None

            if case.reference_answer is not None:
                metrics["lexical_similarity"] = lexical_answer_similarity(
                    generated_answer, case.reference_answer
                )
            else:
                metrics["lexical_similarity"] = None

            if prediction_vector is not None and reference_vector is not None:
                metrics["semantic_similarity"] = semantic_answer_similarity(
                    prediction_vector, reference_vector
                )
            else:
                metrics["semantic_similarity"] = None

        # 6. Scope Compliance
        retrieved_doc_ids = [str(src.document_id) for src in retrieved_sources]
        metrics["scope_compliance"] = scope_compliance(
            retrieved_document_ids=retrieved_doc_ids,
            scope_document_id=case.document_id_scope,
        )

        return metrics

