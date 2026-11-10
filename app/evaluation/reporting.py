"""Report generator producing machine-readable JSON and human-readable Markdown summaries."""

import json
from pathlib import Path
from typing import Optional
from app.evaluation.schemas import EvaluationReport


class EvaluationReporter:
    """
    Serializes EvaluationReport instances to structured JSON and human-readable Markdown.
    """

    @classmethod
    def save_reports(
        cls,
        report: EvaluationReport,
        output_dir: Optional[Path] = None,
    ) -> tuple[Path, Path]:
        """
        Write both JSON and Markdown report files to the target output directory.
        """
        target_dir = output_dir or Path("evaluation/reports")
        target_dir.mkdir(parents=True, exist_ok=True)

        safe_ts = report.timestamp.replace(":", "-").replace("T", "_").replace("Z", "")
        base_name = f"rag_eval_{report.dataset_version}_{report.run_id}_{safe_ts}"

        json_path = target_dir / f"{base_name}.json"
        md_path = target_dir / f"{base_name}.md"

        # 1. Machine-readable JSON
        json_content = report.model_dump_json(indent=2)
        json_path.write_text(json_content, encoding="utf-8")

        # 2. Human-readable Markdown
        md_content = cls.render_markdown(report)
        md_path.write_text(md_content, encoding="utf-8")

        return json_path, md_path

    @classmethod
    def render_markdown(cls, report: EvaluationReport) -> str:
        """Render a publication-ready GitHub-flavored Markdown report."""
        lines = []

        lines.append(f"# RAG Evaluation Benchmark Report — Run `{report.run_id}`")
        lines.append("")
        lines.append(f"**Execution Timestamp:** `{report.timestamp}`  ")
        lines.append(f"**Dataset Version:** `{report.dataset_version}`  ")
        lines.append(f"**Total Cases Evaluated:** `{report.total_cases}` (Successful: {report.successful_cases}, Failed: {report.failed_cases}, Errored: {report.errored_cases})  ")
        lines.append(f"**Retrieval Strategy:** `{report.configuration.retrieval_strategy.value}` | **Mode:** `{report.configuration.mode.value}`  ")
        lines.append(f"**Embedding Model:** `{report.configuration.embedding_model}` | **LLM Provider:** `{report.configuration.llm_provider}` ({report.configuration.llm_model})")
        lines.append("")

        # Quality Gate status banner
        if report.regression_check:
            verdict = "PASSED" if report.regression_check.passed else "FAILED / REGRESSED"
            badge = "[PASS]" if report.regression_check.passed else "[FAIL]"
            lines.append(f"> **Quality Gate Verdict:** **{verdict}** {badge}")
            if report.regression_check.violations:
                lines.append("> **Violations Detected:**")
                for v in report.regression_check.violations:
                    lines.append(f"> - {v}")
            lines.append("")

        lines.append("---")
        lines.append("")

        # 1. Retrieval Metrics
        lines.append("## 1. Information Retrieval Metrics")
        lines.append("")
        lines.append("| Metric | Score | Target / Interpretation |")
        lines.append("| :--- | :---: | :--- |")
        ret = report.metrics.retrieval
        lines.append(f"| **Recall@1** | `{ret.recall_at_1:.4f}` | First result hit proportion |")
        lines.append(f"| **Recall@3** | `{ret.recall_at_3:.4f}` | Top-3 candidate recall |")
        lines.append(f"| **Recall@5** | `{ret.recall_at_5:.4f}` | Standard context window recall |")
        lines.append(f"| **Recall@10** | `{ret.recall_at_10:.4f}` | Candidate pool recall |")
        lines.append(f"| **Precision@5** | `{ret.precision_at_5:.4f}` | Top-5 density of relevant chunks |")
        lines.append(f"| **Hit Rate@5** | `{ret.hit_rate_at_5:.4f}` | Proportion of queries with >=1 hit in top-5 |")
        lines.append(f"| **MRR (Mean Reciprocal Rank)** | `{ret.mrr:.4f}` | Average reciprocal rank of first relevant item |")
        lines.append(f"| **NDCG@5** | `{ret.ndcg_at_5:.4f}` | Normalized discounted cumulative gain |")
        lines.append("")

        # 2. Grounding & Faithfulness
        lines.append("## 2. Evidence Grounding & Faithfulness Metrics")
        lines.append("")
        lines.append("*Evaluated strictly from Phase 9 claim-level evidence verification against retrieved corpus.*")
        lines.append("")
        if report.metrics.grounding:
            g = report.metrics.grounding
            lines.append("| Metric | Score | Definition |")
            lines.append("| :--- | :---: | :--- |")
            lines.append(f"| **Grounded Claim Ratio** | `{g.grounded_claim_ratio:.4f}` | supported_claims / total_evaluable_claims |")
            lines.append(f"| **Partial Claim Ratio** | `{g.partial_claim_ratio:.4f}` | partially_supported_claims / total_claims |")
            lines.append(f"| **Unsupported Claim Ratio** | `{g.unsupported_claim_ratio:.4f}` | unsupported_claims / total_claims |")
            lines.append(f"| **Contradicted Claim Ratio** | `{g.contradicted_claim_ratio:.4f}` | claims directly contradicted by retrieved sources |")
            lines.append(f"| **Refusal Accuracy** | `{g.refusal_accuracy if g.refusal_accuracy is not None else 'N/A'}` | Proportion of negative queries properly refused |")
            lines.append(f"| **Contradiction Detection Rate** | `{g.contradiction_detection_rate if g.contradiction_detection_rate is not None else 'N/A'}` | Proportion of conflicting cases flagged as CONTRADICTED |")
        else:
            lines.append("*Grounding evaluation skipped (RETRIEVAL_ONLY mode).*")
        lines.append("")

        # 3. Citation Metrics
        lines.append("## 3. Citation Validity & Evidence Coverage")
        lines.append("")
        if report.metrics.citation:
            c = report.metrics.citation
            lines.append("| Metric | Score | Definition |")
            lines.append("| :--- | :---: | :--- |")
            lines.append(f"| **Citation Coverage** | `{c.citation_coverage:.4f}` | Claims supported by verified evidence / total claims |")
            lines.append(f"| **Citation Validity** | `{c.citation_validity:.4f}` | Valid retrieved source references / total citations |")
            lines.append(f"| **Citation Support Rate** | `{c.citation_support_rate:.4f}` | Cited claims backed by authentic excerpts |")
            lines.append(f"| **Invalid Citation Rate** | `{c.invalid_citation_rate:.4f}` | Hallucinated citation references (e.g. S99) ratio |")
        else:
            lines.append("*Citation evaluation skipped.*")
        lines.append("")

        # 4. Answer Relevance
        lines.append("## 4. Answer Relevance & Semantic Quality")
        lines.append("")
        if report.metrics.answer:
            a = report.metrics.answer
            lines.append("| Metric | Score | Definition |")
            lines.append("| :--- | :---: | :--- |")
            lines.append(f"| **Exact Match** | `{a.exact_match if a.exact_match is not None else 'N/A'}` | Normalized token exact match on factual targets |")
            lines.append(f"| **Lexical Answer F1** | `{a.lexical_similarity if a.lexical_similarity is not None else 'N/A'}` | Token overlap with gold reference answer |")
            lines.append(f"| **Semantic Similarity** | `{a.semantic_similarity if a.semantic_similarity is not None else 'N/A'}` | Embedding cosine similarity to reference prose |")
            lines.append(f"| **Context Relevance (Lexical)** | `{a.context_relevance_lexical if a.context_relevance_lexical is not None else 'N/A'}` | Query substantive token overlap with chunks |")
            lines.append(f"| **Scope Compliance Rate** | `{a.scope_compliance_rate if a.scope_compliance_rate is not None else 'N/A'}` | Queries retaining 100% document scope isolation |")
        lines.append("")

        # 5. Latency Distribution
        lines.append("## 5. Latency Telemetry Distribution")
        lines.append("")
        lat = report.metrics.latency
        lines.append(f"- **Mean Latency:** `{lat.mean_ms:.2f} ms`")
        lines.append(f"- **Median (P50) Latency:** `{lat.median_ms:.2f} ms`")
        lines.append(f"- **P95 Latency:** `{lat.p95_ms:.2f} ms`")
        lines.append(f"- **P99 Latency:** `{lat.p99_ms:.2f} ms`")
        lines.append(f"- **Stage Breakdown:** Retrieval Mean: `{lat.retrieval_mean_ms:.2f} ms` | Generation Mean: `{lat.generation_mean_ms:.2f} ms` | Verification Mean: `{lat.verification_mean_ms:.2f} ms`")
        lines.append("")

        # 6. Breakdown by Category
        if report.metrics_by_category:
            lines.append("## 6. Performance Breakdown by Query Category")
            lines.append("")
            lines.append("| Category | Cases | Recall@5 | Hit Rate@5 | MRR | Grounded Claim Ratio | Citation Coverage | Mean Latency |")
            lines.append("| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |")
            for cat, data in sorted(report.metrics_by_category.items()):
                lines.append(
                    f"| **{cat}** | {int(data['cases_count'])} | `{data['recall@5']:.4f}` | "
                    f"`{data['hit_rate@5']:.4f}` | `{data['mrr']:.4f}` | "
                    f"`{data['grounded_claim_ratio']:.4f}` | `{data['citation_coverage']:.4f}` | "
                    f"`{data['latency_mean_ms']:.2f} ms` |"
                )
            lines.append("")

        # 7. Failed Cases Analysis
        failed_or_errored = [r for r in report.case_results if r.status in ("failure", "error")]
        if failed_or_errored:
            lines.append("## 7. Failed Case Diagnostic Log")
            lines.append("")
            for f_case in failed_or_errored:
                lines.append(f"### Case `{f_case.case_id}` [{f_case.case_type.value}]")
                lines.append(f"- **Question:** {f_case.question}")
                lines.append(f"- **Status:** `{f_case.status}` ({f_case.error_type or 'Low Metrics'})")
                if f_case.error_message:
                    lines.append(f"- **Error Details:** `{f_case.error_message}`")
                lines.append(f"- **Retrieved Chunks:** {f_case.retrieved_chunk_ids}")
                lines.append("")
        else:
            lines.append("## 7. Failed Case Diagnostic Log")
            lines.append("")
            lines.append("Zero execution errors or total retrieval dropouts recorded across all cases.")
            lines.append("")

        lines.append("---")
        lines.append("*Report generated automatically by Enterprise RAG Evaluation Framework.*")

        return "\n".join(lines)

