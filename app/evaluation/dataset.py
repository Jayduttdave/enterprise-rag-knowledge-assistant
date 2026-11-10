"""Evaluation dataset loading, parsing, validation, and version management."""

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Union
from pydantic import ValidationError
from app.core.config import get_settings
from app.core.logging import get_logger
from app.evaluation.schemas import CaseType, EvaluationCase

logger = get_logger(__name__)


class DatasetValidationError(Exception):
    """Raised when an evaluation dataset file contains invalid or unparseable cases."""

    def __init__(self, message: str, line_number: Optional[int] = None, details: Optional[Dict[str, Any]] = None):
        super().__init__(message)
        self.message = message
        self.line_number = line_number
        self.details = details or {}


class EvaluationDataset:
    """
    Container and loader for versioned RAG evaluation benchmark datasets.
    """

    def __init__(self, version: str, cases: List[EvaluationCase], file_path: Optional[Path] = None):
        self.version = version
        self.cases = cases
        self.file_path = file_path

    def __len__(self) -> int:
        return len(self.cases)

    def filter_by_type(self, case_type: CaseType) -> List[EvaluationCase]:
        """Filter dataset cases by specific evaluation query category."""
        return [c for c in self.cases if c.case_type == case_type]

    def get_case(self, case_id: str) -> Optional[EvaluationCase]:
        """Look up a specific evaluation case by unique case identifier."""
        for c in self.cases:
            if c.case_id == case_id:
                return c
        return None

    @classmethod
    def load_from_file(cls, path: Union[str, Path], version: Optional[str] = None) -> "EvaluationDataset":
        """
        Load and validate an evaluation dataset from a JSONL file.
        
        Args:
            path: Filepath to the .jsonl dataset file.
            version: Optional explicit version override. Defaults to file stem or 'v1'.
        """
        file_path = Path(path)
        if not file_path.exists():
            raise FileNotFoundError(f"Evaluation dataset file not found at '{file_path}'.")

        settings = get_settings()
        max_cases = settings.EVAL_MAX_CASES

        # Extract version from filename (e.g. 'rag_eval_v1.jsonl' -> 'v1')
        detected_version = version or "v1"
        if "_" in file_path.stem:
            candidate_ver = file_path.stem.split("_")[-1]
            if candidate_ver.startswith("v"):
                detected_version = candidate_ver

        loaded_cases: List[EvaluationCase] = []
        with open(file_path, "r", encoding="utf-8") as f:
            for line_idx, line in enumerate(f, start=1):
                clean_line = line.strip()
                if not clean_line or clean_line.startswith("#"):
                    continue

                if len(loaded_cases) >= max_cases:
                    logger.warning(
                        f"Dataset reached maximum configured capacity of {max_cases} cases; truncating remainder."
                    )
                    break

                try:
                    raw_data = json.loads(clean_line)
                    case = EvaluationCase.model_validate(raw_data)
                    loaded_cases.append(case)
                except json.JSONDecodeError as exc:
                    raise DatasetValidationError(
                        message=f"Malformed JSON on line {line_idx}: {str(exc)}",
                        line_number=line_idx,
                    ) from exc
                except ValidationError as exc:
                    raise DatasetValidationError(
                        message=f"Schema validation error on line {line_idx}: {str(exc)}",
                        line_number=line_idx,
                        details={"errors": exc.errors()},
                    ) from exc

        if not loaded_cases:
            raise DatasetValidationError(message=f"Evaluation dataset at '{file_path}' contains zero valid cases.")

        return cls(version=detected_version, cases=loaded_cases, file_path=file_path)

