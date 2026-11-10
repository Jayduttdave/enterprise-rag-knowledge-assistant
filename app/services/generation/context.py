"""Context assembly service for formatting evidence, enforcing token budgets, and preserving ranking."""

from dataclasses import dataclass
from typing import List, Optional
from app.core.config import get_settings
from app.core.logging import get_logger
from app.schemas.rag import SourceMetadata
from app.schemas.retrieval import RerankedSearchResult

logger = get_logger(__name__)


def estimate_tokens(text: str) -> int:
    """
    Estimate token count for a text string.
    
    Uses tiktoken cl100k_base tokenizer if available, falling back
    to whitespace-based heuristic estimation (~1.3 tokens per word).
    """
    try:
        import tiktoken
        encoding = tiktoken.get_encoding("cl100k_base")
        return len(encoding.encode(text))
    except Exception:
        words = len(text.split())
        return max(1, int(words * 1.33))


@dataclass
class AssembledContext:
    """Packaged evidence context ready for prompt inclusion."""

    formatted_text: str
    sources: List[SourceMetadata]
    total_tokens: int
    chunk_count: int


class ContextAssembler:
    """
    Service responsible for transforming reranked chunk candidates into bounded evidence context.
    
    1. Preserves cross-encoder rank ordering (highest reranked score first).
    2. Assigns deterministic source identifiers ([S1], [S2], ...).
    3. Enforces strict maximum chunk count and maximum token budgets.
    4. Truncates lower-ranked candidates when token budgets are reached.
    """

    def __init__(
        self,
        max_chunks: Optional[int] = None,
        max_tokens: Optional[int] = None,
    ):
        settings = get_settings()
        self._max_chunks = max_chunks or settings.LLM_MAX_CONTEXT_CHUNKS
        self._max_tokens = max_tokens or settings.LLM_MAX_CONTEXT_TOKENS

    def assemble(
        self,
        candidates: List[RerankedSearchResult],
        *,
        max_chunks: Optional[int] = None,
        max_tokens: Optional[int] = None,
    ) -> AssembledContext:
        """
        Assemble reranked candidates into formatted evidence string with budget enforcement.
        
        Candidates are assumed to already be sorted by cross-encoder relevance descending.
        """
        effective_max_chunks = max_chunks or self._max_chunks
        effective_max_tokens = max_tokens or self._max_tokens

        if not candidates:
            return AssembledContext(
                formatted_text="",
                sources=[],
                total_tokens=0,
                chunk_count=0,
            )

        sources: List[SourceMetadata] = []
        blocks: List[str] = []
        accumulated_tokens = 0

        # Preserve reranker ordering: index 0 is S1 (highest rerank_score)
        for idx, cand in enumerate(candidates, start=1):
            if len(sources) >= effective_max_chunks:
                logger.debug(f"Context chunk budget reached ({effective_max_chunks}). Skipping remaining candidates.")
                break

            source_id = f"S{idx}"
            page_str = str(cand.page_number) if cand.page_number is not None else "N/A"

            block_text = (
                f"[{source_id}]\n"
                f"Document: {cand.document_filename}\n"
                f"Page: {page_str}\n"
                f"Chunk Index: {cand.chunk_index}\n"
                f"Content:\n"
                f"{cand.content.strip()}"
            )

            block_tokens = estimate_tokens(block_text)

            # Check token budget before adding
            if accumulated_tokens + block_tokens > effective_max_tokens and sources:
                logger.info(
                    f"Context token budget reached ({accumulated_tokens} + {block_tokens} > {effective_max_tokens}). "
                    f"Stopping context assembly at {len(sources)} chunks."
                )
                break

            blocks.append(block_text)
            accumulated_tokens += block_tokens

            sources.append(
                SourceMetadata(
                    source_id=source_id,
                    chunk_id=cand.chunk_id,
                    document_id=cand.document_id,
                    document_filename=cand.document_filename,
                    content=cand.content,
                    page_number=cand.page_number,
                    chunk_index=cand.chunk_index,
                    token_count=cand.token_count,
                    rerank_score=cand.rerank_score,
                    rrf_score=cand.rrf_score,
                    vector_rank=cand.vector_rank,
                    lexical_rank=cand.lexical_rank,
                    sources=cand.sources,
                    metadata=dict(cand.metadata or {}),
                )
            )

        formatted_text = "\n\n".join(blocks)
        total_tokens = estimate_tokens(formatted_text)

        return AssembledContext(
            formatted_text=formatted_text,
            sources=sources,
            total_tokens=total_tokens,
            chunk_count=len(sources),
        )

