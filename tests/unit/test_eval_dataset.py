"""Unit tests for EvaluationDataset loader, schema validation, and versioning."""

import json
from pathlib import Path
import pytest
from app.evaluation.dataset import DatasetValidationError, EvaluationDataset
from app.evaluation.schemas import CaseType, EvaluationCase


def test_load_valid_dataset(tmp_path: Path):
    """Verify loading a well-formed JSONL dataset file."""
    lines = [
        json.dumps({
            "case_id": "rag-001",
            "case_type": "factual",
            "question": "What embedding model is used?",
            "expected_answer": "all-MiniLM-L6-v2",
            "relevant_keywords": ["all-MiniLM-L6-v2"],
        }),
        json.dumps({
            "case_id": "rag-002",
            "case_type": "technical",
            "question": "How does RRF work?",
            "expected_answer": "k=60",
            "relevant_keywords": ["RRF"],
        }),
    ]
    file_path = tmp_path / "rag_eval_v1.jsonl"
    file_path.write_text("\n".join(lines), encoding="utf-8")

    dataset = EvaluationDataset.load_from_file(file_path)
    assert dataset.version == "v1"
    assert len(dataset) == 2

    c1 = dataset.get_case("rag-001")
    assert c1 is not None
    assert c1.case_type == CaseType.FACTUAL
    assert c1.question == "What embedding model is used?"


def test_dataset_filter_by_type(tmp_path: Path):
    """Verify filtering cases by CaseType."""
    lines = [
        json.dumps({"case_id": "1", "case_type": "factual", "question": "Q1"}),
        json.dumps({"case_id": "2", "case_type": "unsupported", "question": "Q2", "is_refusal_expected": True}),
        json.dumps({"case_id": "3", "case_type": "factual", "question": "Q3"}),
    ]
    file_path = tmp_path / "rag_eval_v2.jsonl"
    file_path.write_text("\n".join(lines), encoding="utf-8")

    dataset = EvaluationDataset.load_from_file(file_path)
    factuals = dataset.filter_by_type(CaseType.FACTUAL)
    unsupported = dataset.filter_by_type(CaseType.UNSUPPORTED)

    assert len(factuals) == 2
    assert len(unsupported) == 1
    assert unsupported[0].is_refusal_expected is True


def test_dataset_malformed_json_raises_error(tmp_path: Path):
    """Verify malformed JSON line raises DatasetValidationError with line number."""
    bad_content = '{"case_id": "1", "case_type": "factual", "question": "Q1"}\nINVALID_JSON_LINE\n'
    file_path = tmp_path / "rag_eval_v1.jsonl"
    file_path.write_text(bad_content, encoding="utf-8")

    with pytest.raises(DatasetValidationError) as exc_info:
        EvaluationDataset.load_from_file(file_path)

    assert exc_info.value.line_number == 2
    assert "Malformed JSON" in exc_info.value.message


def test_dataset_missing_required_fields_raises_error(tmp_path: Path):
    """Verify missing required field (case_type) raises DatasetValidationError."""
    missing_type = json.dumps({"case_id": "1", "question": "Q1"})
    file_path = tmp_path / "rag_eval_v1.jsonl"
    file_path.write_text(missing_type, encoding="utf-8")

    with pytest.raises(DatasetValidationError) as exc_info:
        EvaluationDataset.load_from_file(file_path)

    assert exc_info.value.line_number == 1
    assert "Schema validation error" in exc_info.value.message


def test_production_eval_v1_dataset_is_valid():
    """Verify that the repository's evaluation/datasets/rag_eval_v1.jsonl is valid and covers all categories."""
    dataset_path = Path("evaluation/datasets/rag_eval_v1.jsonl")
    assert dataset_path.exists(), "rag_eval_v1.jsonl dataset must exist in evaluation/datasets"

    dataset = EvaluationDataset.load_from_file(dataset_path)
    assert len(dataset) >= 20
    assert dataset.version == "v1"

    # Verify coverage across required case types
    case_types = {c.case_type for c in dataset.cases}
    expected_types = {
        CaseType.FACTUAL,
        CaseType.TECHNICAL,
        CaseType.MULTI_HOP,
        CaseType.EXACT_MATCH,
        CaseType.COMPARISON,
        CaseType.UNSUPPORTED,
        CaseType.CONTRADICTORY,
        CaseType.SCOPED,
    }
    assert expected_types.issubset(case_types)

