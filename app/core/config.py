

"""Application configuration management using Pydantic Settings."""

from functools import lru_cache
from typing import List, Literal, Optional, Union
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Production application settings with environment variable overrides."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    # Environment
    ENVIRONMENT: Literal["development", "staging", "production", "test"] = "development"
    DEBUG: bool = False

    # App Metadata
    APP_NAME: str = "Enterprise RAG Knowledge Assistant"
    APP_VERSION: str = "0.1.0"
    API_V1_PREFIX: str = "/api/v1"

    # Server Network Binding
    HOST: str = "0.0.0.0"
    PORT: int = 8000

    # CORS
    CORS_ORIGINS: List[str] = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ]

    # Database Configuration
    DATABASE_URL: str = Field(
        default="postgresql+asyncpg://postgres:postgres@localhost:5432/rag_knowledge_db",
        description="Async database connection string for SQLAlchemy",
    )
    DATABASE_SYNC_URL: str = Field(
        default="postgresql+psycopg://postgres:postgres@localhost:5432/rag_knowledge_db",
        description="Sync database connection string for Alembic migrations",
    )
    DATABASE_POOL_SIZE: int = 10
    DATABASE_MAX_OVERFLOW: int = 20
    DATABASE_POOL_TIMEOUT: int = 30
    DATABASE_POOL_RECYCLE: int = 1800

    # API & Security Hardening Configuration (Phase 11)
    API_REQUEST_TIMEOUT_SECONDS: float = 60.0
    MAX_JSON_PAYLOAD_BYTES: int = 2 * 1024 * 1024  # 2 MB
    AUTH_ENABLED: bool = False
    API_KEYS: List[str] = []
    API_KEY_HEADER: str = "X-API-Key"
    RATE_LIMIT_ENABLED: bool = True
    RATE_LIMIT_DEFAULT_REQUESTS: int = 100
    RATE_LIMIT_DEFAULT_WINDOW_SECONDS: int = 60
    RATE_LIMIT_EXPENSIVE_REQUESTS: int = 20
    RATE_LIMIT_EXPENSIVE_WINDOW_SECONDS: int = 60
    SECURITY_HEADERS_ENABLED: bool = True

    # Observability & Telemetry Configuration (Phase 14)
    METRICS_ENABLED: bool = True
    TELEMETRY_BUFFER_SIZE: int = 100
    TRACING_ENABLED: bool = True
    OTEL_ENABLED: bool = False

    # Logging
    LOG_LEVEL: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    LOG_FORMAT: Literal["json", "console"] = "json"

    # Ingestion Controls
    MAX_UPLOAD_SIZE_MB: int = 25
    ALLOWED_EXTENSIONS: List[str] = ["pdf", "docx", "txt"]
    DEFAULT_CHUNK_SIZE: int = 500
    DEFAULT_CHUNK_OVERLAP: int = 100

    # Embedding Service
    EMBEDDING_PROVIDER: str = "sentence-transformers"
    EMBEDDING_MODEL: str = "all-MiniLM-L6-v2"
    EMBEDDING_DIMENSION: int = 384
    EMBEDDING_BATCH_SIZE: int = 32

    # Vector Retrieval Configuration (Phase 4)
    RETRIEVAL_TOP_K: int = 5
    RETRIEVAL_MIN_SIMILARITY: Optional[float] = None

    # Hybrid Retrieval & RRF Configuration (Phase 6)
    HYBRID_CANDIDATE_K: int = 20
    RRF_K: int = 60

    # Cross-Encoder Reranking Configuration (Phase 7)
    RERANKER_ENABLED: bool = True
    RERANKER_PROVIDER: str = "cross-encoder"
    RERANKER_MODEL: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"
    RERANKER_MODEL_NAME: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"
    RERANKER_TOP_K: int = 5
    RERANKER_TOP_N: int = 5
    RERANKER_CANDIDATE_K: int = 20
    RERANKER_BATCH_SIZE: int = 16
    RERANKER_MAX_LENGTH: int = 512
    RERANKER_DEVICE: str = "cpu"

    # Grounded LLM Generation Configuration (Phase 8)
    LLM_ENABLED: bool = True
    LLM_PROVIDER: str = "ollama"
    LLM_MODEL: str = "llama3:8b"
    LLM_TEMPERATURE: float = 0.0
    LLM_MAX_TOKENS: int = 1024
    LLM_TIMEOUT_SECONDS: float = 60.0
    LLM_MAX_CONTEXT_CHUNKS: int = 5
    LLM_MAX_CONTEXT_TOKENS: int = 4000

    # Citation & Evidence Verification Configuration (Phase 9)
    VERIFICATION_ENABLED: bool = True
    VERIFICATION_MAX_CLAIMS: int = 10
    VERIFICATION_MAX_EVIDENCE_PER_CLAIM: int = 5
    VERIFICATION_MAX_EXCERPT_LENGTH: int = 500
    VERIFICATION_TIMEOUT_SECONDS: float = 30.0

    # RAG Evaluation Framework Configuration (Phase 10)
    EVAL_MAX_CASES: int = 100
    EVAL_DEFAULT_DATASET: str = "v1"
    EVAL_MIN_RECALL_AT_5: float = 0.70
    EVAL_MIN_HIT_RATE_AT_5: float = 0.80
    EVAL_MIN_GROUNDED_CLAIM_RATIO: float = 0.80
    EVAL_MAX_UNSUPPORTED_CLAIM_RATIO: float = 0.15
    EVAL_MAX_INVALID_CITATION_RATE: float = 0.05
    EVAL_MAX_P95_LATENCY_MS: float = 5000.0
    EVAL_TOLERANCE: float = 0.05

    # Optional Credentials
    OPENAI_API_KEY: str = ""
    OPENAI_API_BASE: str = "https://api.openai.com/v1"

    AZURE_OPENAI_API_KEY: str = ""
    AZURE_OPENAI_ENDPOINT: str = ""
    AZURE_OPENAI_DEPLOYMENT_NAME: str = ""
    AZURE_OPENAI_API_VERSION: str = "2024-02-15-preview"

    OLLAMA_BASE_URL: str = "http://localhost:11434"

    @property
    def is_testing(self) -> bool:
        return self.ENVIRONMENT == "test"

    @property
    def is_production(self) -> bool:
        return self.ENVIRONMENT == "production"

    @field_validator("EMBEDDING_PROVIDER", mode="before")
    @classmethod
    def normalize_embedding_provider(cls, v: str) -> str:
        if isinstance(v, str):
            return v.lower().replace("_", "-").strip()
        return v

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def assemble_cors_origins(cls, v: Union[str, List[str]]) -> List[str]:
        if isinstance(v, str):
            if v.startswith("[") and v.endswith("]"):
                import json
                try:
                    return json.loads(v)
                except Exception:
                    pass
            return [i.strip() for i in v.split(",") if i.strip()]
        return v


@lru_cache()
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()

