"""Empirical latency benchmark across critical production REST API endpoints."""

import asyncio
import os
from pathlib import Path
import statistics
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from typing import Dict, List
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

# Configure test environment for benchmarking
os.environ["ENVIRONMENT"] = "test"
os.environ["LOG_LEVEL"] = "WARNING"
os.environ["LOG_FORMAT"] = "console"
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"
os.environ["LLM_PROVIDER"] = "mock"
os.environ["RATE_LIMIT_ENABLED"] = "false"
os.environ["AUTH_ENABLED"] = "false"

from app.database.models import Base, Document, DocumentChunk, DocumentStatus
from app.database.session import get_db
from app.main import app

TEST_DB_URL = "sqlite+aiosqlite:///:memory:"
engine = create_async_engine(TEST_DB_URL, echo=False)
SessionLocal = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)


async def seed_benchmark_data(session: AsyncSession) -> None:
    """Seed test document and chunks for realistic retrieval benchmarking."""
    doc = Document(
        filename="rag_benchmark_doc.txt",
        original_filename="rag_benchmark_doc.txt",
        file_type="txt",
        file_size_bytes=1024,
        file_hash_sha256="hash_bench_001_abc123456789",
        status=DocumentStatus.COMPLETED,
    )
    session.add(doc)
    await session.flush()

    chunks = [
        DocumentChunk(
            document_id=doc.id,
            chunk_index=0,
            content="Enterprise RAG knowledge assistant utilizes hybrid search combining dense semantic vectors and sparse lexical search.",
            page_number=1,
            token_count=18,
            embedding=[0.05] * 384,
            chunk_metadata={"source": "benchmark"},
        ),
        DocumentChunk(
            document_id=doc.id,
            chunk_index=1,
            content="Reciprocal Rank Fusion fuses vector and lexical candidates into an ordered candidate pool for cross-encoder reranking.",
            page_number=1,
            token_count=19,
            embedding=[0.06] * 384,
            chunk_metadata={"source": "benchmark"},
        ),
        DocumentChunk(
            document_id=doc.id,
            chunk_index=2,
            content="Evidence verification validates citations claim by claim, checking entailment and detecting contradictions.",
            page_number=2,
            token_count=17,
            embedding=[0.07] * 384,
            chunk_metadata={"source": "benchmark"},
        ),
    ]
    session.add_all(chunks)
    await session.commit()


async def run_benchmark():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with SessionLocal() as session:
        await seed_benchmark_data(session)

    async def override_get_db():
        async with SessionLocal() as s:
            yield s

    app.dependency_overrides[get_db] = override_get_db

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        # Mock database health for health probe
        from unittest.mock import patch
        mock_db_health = {
            "status": "healthy",
            "latency_ms": 1.2,
            "database": "PostgreSQL",
            "pgvector_installed": True,
            "error": None,
        }

        with patch("app.api.v1.endpoints.health.check_db_health", return_value=mock_db_health):
            endpoints = [
                ("Health Check (GET /health)", "GET", "/health", None),
                ("Document List (GET /api/v1/documents)", "GET", "/api/v1/documents", None),
                ("Vector Search (POST /api/v1/search/vector)", "POST", "/api/v1/search/vector", {"query": "hybrid search", "top_k": 3}),
                ("Hybrid Search (POST /api/v1/search/hybrid)", "POST", "/api/v1/search/hybrid", {"query": "reciprocal rank fusion", "top_k": 3}),
                ("Reranked Search (POST /api/v1/search/reranked)", "POST", "/api/v1/search/reranked", {"query": "evidence verification", "top_k": 3}),
                ("Grounded Ask (POST /api/v1/ask)", "POST", "/api/v1/ask", {"query": "What is hybrid search?", "top_k": 3}),
                ("Verified Ask (POST /api/v1/ask/verified)", "POST", "/api/v1/ask/verified", {"query": "What is evidence verification?", "top_k": 3, "verify": True}),
            ]

            results = {}
            N = 20  # Warmup + 20 benchmark iterations

            # Warmup
            print("Warming up API endpoints...")
            for name, method, path, payload in endpoints:
                if method == "GET":
                    await client.get(path)
                else:
                    await client.post(path, json=payload)

            print(f"Executing {N} benchmark iterations per endpoint...\n")
            for name, method, path, payload in endpoints:
                latencies = []
                for _ in range(N):
                    t0 = time.perf_counter()
                    if method == "GET":
                        resp = await client.get(path)
                    else:
                        resp = await client.post(path, json=payload)
                    t1 = time.perf_counter()
                    assert resp.status_code == 200, f"Benchmark request failed: {resp.status_code} - {resp.text}"
                    latencies.append((t1 - t0) * 1000.0)

                latencies.sort()
                mean_lat = statistics.mean(latencies)
                p50_lat = statistics.median(latencies)
                p95_lat = latencies[int(0.95 * len(latencies))]
                min_lat = min(latencies)
                max_lat = max(latencies)

                results[name] = {
                    "mean_ms": round(mean_lat, 2),
                    "p50_ms": round(p50_lat, 2),
                    "p95_ms": round(p95_lat, 2),
                    "min_ms": round(min_lat, 2),
                    "max_ms": round(max_lat, 2),
                }

            print("=" * 80)
            print("PHASE 11 REST API LATENCY BENCHMARK RESULTS (20 iterations)")
            print("=" * 80)
            header = f"{'Endpoint':<48} | {'Mean (ms)':<10} | {'P50 (ms)':<10} | {'P95 (ms)':<10}"
            print(header)
            print("-" * len(header))
            for name, r in results.items():
                print(f"{name:<48} | {r['mean_ms']:<10.2f} | {r['p50_ms']:<10.2f} | {r['p95_ms']:<10.2f}")
            print("=" * 80)


if __name__ == "__main__":
    asyncio.run(run_benchmark())
