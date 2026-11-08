"""Intelligent, token-aware document chunking service."""

import re
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field
import tiktoken
from app.core.logging import get_logger
from app.ingestion.cleaner import TextCleaner
from app.ingestion.parsers.base import ExtractedPage, ParsedDocument

logger = get_logger(__name__)


class RawChunk(BaseModel):
    """Intermediate chunk representation produced by the chunker."""

    chunk_index: int
    content: str
    page_number: Optional[int] = None
    token_count: int
    metadata: Dict[str, Any] = Field(default_factory=dict)


class DocumentChunker:
    """
    Intelligent token-aware recursive chunker.
    
    Splits text along semantic natural boundaries (paragraphs, lines, sentences, words)
    while enforcing strict token budget and overlap targets.
    """

    # Primary hierarchy of semantic splitting separators
    SEPARATORS = ["\n\n", "\n", ". ", "? ", "! ", "; ", ", ", " "]

    def __init__(
        self,
        chunk_size: int = 500,
        chunk_overlap: int = 100,
        min_chunk_size: int = 30,
        tokenizer_model: str = "cl100k_base",
    ):
        if chunk_overlap >= chunk_size:
            raise ValueError(f"chunk_overlap ({chunk_overlap}) must be less than chunk_size ({chunk_size})")

        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self.min_chunk_size = min_chunk_size

        try:
            self._tokenizer = tiktoken.get_encoding(tokenizer_model)
        except Exception as exc:
            logger.warning(
                f"Could not load tiktoken encoding '{tokenizer_model}' ({exc}), using heuristic token estimator."
            )
            self._tokenizer = None

    def count_tokens(self, text: str) -> int:
        """Count tokens in text string using tokenizer or fast heuristic fallback."""
        if not text:
            return 0
        if self._tokenizer is not None:
            try:
                return len(self._tokenizer.encode(text, disallowed_special=()))
            except Exception:
                pass
        # Robust heuristic fallback: 1 token ≈ 4 characters or ~0.75 words
        return max(1, len(text) // 4)

    def _get_trailing_overlap(self, text: str, overlap_tokens: int) -> str:
        """Extract trailing text corresponding to requested overlap token count."""
        if not text:
            return ""
        if self._tokenizer is not None:
            try:
                encoded = self._tokenizer.encode(text, disallowed_special=())
                if len(encoded) <= overlap_tokens:
                    return text
                return self._tokenizer.decode(encoded[-overlap_tokens:])
            except Exception:
                pass
        # Heuristic fallback: approx 4 characters per token
        char_overlap = overlap_tokens * 4
        return text[-char_overlap:] if len(text) > char_overlap else text

    def _split_text_recursive(self, text: str, separators: List[str]) -> List[str]:
        """Recursively split text using the separator hierarchy until units fit chunk size."""
        if not text:
            return []

        tokens = self.count_tokens(text)
        if tokens <= self.chunk_size:
            return [text]

        if not separators:
            # Base case: split text by token window if no separators remain
            encoded = self._tokenizer.encode(text, disallowed_special=())
            slices = []
            for i in range(0, len(encoded), self.chunk_size - self.chunk_overlap):
                token_slice = encoded[i : i + self.chunk_size]
                slices.append(self._tokenizer.decode(token_slice))
            return slices

        sep = separators[0]
        remaining_seps = separators[1:]

        if sep in text:
            splits = text.split(sep)
            splits = [s for s in splits if s.strip()]
        else:
            return self._split_text_recursive(text, remaining_seps)

        # Merge segments into candidate chunks respecting token limits
        results = []
        current_segment = []
        current_tokens = 0

        for split in splits:
            split_tokens = self.count_tokens(split)

            if split_tokens > self.chunk_size:
                # Flush existing buffer
                if current_segment:
                    merged = sep.join(current_segment)
                    results.append(merged)
                    current_segment = []
                    current_tokens = 0
                # Recurse on the oversized sub-segment with next separator
                sub_results = self._split_text_recursive(split, remaining_seps)
                results.extend(sub_results)
            elif current_tokens + split_tokens <= self.chunk_size:
                current_segment.append(split)
                current_tokens += split_tokens
            else:
                merged = sep.join(current_segment)
                results.append(merged)
                current_segment = [split]
                current_tokens = split_tokens

        if current_segment:
            results.append(sep.join(current_segment))

        return results

    def _build_overlapping_chunks(
        self, segments: List[str], page_number: Optional[int]
    ) -> List[Dict[str, Any]]:
        """Combine raw segments with rolling token overlap."""
        if not segments:
            return []

        chunks: List[Dict[str, Any]] = []
        buffer_text = ""

        for seg in segments:
            seg_cleaned = seg.strip()
            if not seg_cleaned:
                continue

            test_text = f"{buffer_text}\n\n{seg_cleaned}" if buffer_text else seg_cleaned
            tokens = self.count_tokens(test_text)

            if tokens <= self.chunk_size:
                buffer_text = test_text
            else:
                if buffer_text:
                    buf_tokens = self.count_tokens(buffer_text)
                    if buf_tokens >= self.min_chunk_size:
                        chunks.append(
                            {
                                "content": buffer_text,
                                "token_count": buf_tokens,
                                "page_number": page_number,
                            }
                        )

                    # Compute overlap from trailing tokens of buffer_text
                    overlap_text = self._get_trailing_overlap(buffer_text, self.chunk_overlap)
                    buffer_text = f"{overlap_text}\n\n{seg_cleaned}"
                else:
                    buffer_text = seg_cleaned

        if buffer_text:
            buf_tokens = self.count_tokens(buffer_text)
            if buf_tokens >= self.min_chunk_size:
                chunks.append(
                    {
                        "content": buffer_text,
                        "token_count": buf_tokens,
                        "page_number": page_number,
                    }
                )
            elif chunks:
                # Merge small trailing fragment into previous chunk if within budget
                prev = chunks[-1]
                combined = f"{prev['content']}\n\n{buffer_text}"
                combined_tokens = self.count_tokens(combined)
                if combined_tokens <= int(self.chunk_size * 1.25):
                    prev["content"] = combined
                    prev["token_count"] = combined_tokens
            else:
                # Only chunk in the document, keep it even if slightly below min size
                chunks.append(
                    {
                        "content": buffer_text,
                        "token_count": buf_tokens,
                        "page_number": page_number,
                    }
                )

        return chunks

    def chunk_document(self, parsed_doc: ParsedDocument) -> List[RawChunk]:
        """
        Process a ParsedDocument page-by-page, cleaning content and generating
        validated, page-attributed chunks with sequential indices.
        """
        logger.info(
            f"Chunking document '{parsed_doc.filename}' ({len(parsed_doc.pages)} pages, "
            f"target_size={self.chunk_size}, overlap={self.chunk_overlap})"
        )

        all_raw_chunks: List[RawChunk] = []
        chunk_index = 0

        for page in parsed_doc.pages:
            cleaned_text = TextCleaner.clean(page.text)
            if not cleaned_text:
                continue

            # First split text recursively by natural boundary
            segments = self._split_text_recursive(cleaned_text, self.SEPARATORS)

            # Assemble into overlapping chunks
            page_chunks = self._build_overlapping_chunks(segments, page_number=page.page_number)

            for item in page_chunks:
                content = item["content"].strip()
                if not content:
                    continue

                raw_chunk = RawChunk(
                    chunk_index=chunk_index,
                    content=content,
                    page_number=item["page_number"],
                    token_count=item["token_count"],
                    metadata={
                        "filename": parsed_doc.filename,
                        "file_type": parsed_doc.file_type,
                        "char_length": len(content),
                    },
                )
                all_raw_chunks.append(raw_chunk)
                chunk_index += 1

        logger.info(
            f"Generated {len(all_raw_chunks)} chunks for document '{parsed_doc.filename}'",
            extra={"doc_filename": parsed_doc.filename, "total_chunks": len(all_raw_chunks)},
        )
        return all_raw_chunks
