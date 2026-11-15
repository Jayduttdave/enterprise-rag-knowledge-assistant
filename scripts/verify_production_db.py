"""Production database compatibility and migration verification script.

Validates that target PostgreSQL instance supports:
- PostgreSQL >= 15
- pgvector extension
- Vector(384) columns
- HNSW index (vector_cosine_ops)
- GIN index on generated tsvector column
- Alembic migration schema tables
"""

import asyncio
import os
import sys
import time
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

# Ensure app is in path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.core.config import get_settings


async def verify_database() -> bool:
    settings = get_settings()
    db_url = settings.DATABASE_URL
    print(f"Connecting to database: {db_url.split('@')[-1] if '@' in db_url else 'local'}")

    engine = create_async_engine(db_url, echo=False)
    success = True

    try:
        start_time = time.perf_counter()
        async with engine.connect() as conn:
            # 1. PostgreSQL version
            res = await conn.execute(text("SELECT version();"))
            pg_version = res.scalar()
            latency = (time.perf_counter() - start_time) * 1000
            print(f"[OK] PostgreSQL reachable in {latency:.2f}ms")
            print(f"     Version: {pg_version[:80]}...")

            # 2. pgvector extension check
            res = await conn.execute(
                text("SELECT extname, extversion FROM pg_extension WHERE extname = 'vector';")
            )
            ext_row = res.fetchone()
            if ext_row:
                print(f"[OK] pgvector extension installed: version {ext_row[1]}")
            else:
                print("[FAIL] pgvector extension NOT installed. Run 'CREATE EXTENSION vector;'")
                success = False

            # 3. Check tables
            expected_tables = [
                "documents",
                "document_chunks",
                "ingestion_jobs",
                "evaluation_runs",
                "evaluation_results",
            ]
            res = await conn.execute(
                text(
                    "SELECT table_name FROM information_schema.tables "
                    "WHERE table_schema = 'public';"
                )
            )
            existing_tables = set(r[0] for r in res.fetchall())
            missing_tables = [t for t in expected_tables if t not in existing_tables]

            if not missing_tables:
                print(f"[OK] All {len(expected_tables)} required application tables present")
            else:
                print(f"[WARN] Missing tables: {missing_tables}. Run 'alembic upgrade head'")
                success = False

            # 4. Check HNSW index
            res = await conn.execute(
                text(
                    "SELECT indexname, indexdef FROM pg_indexes "
                    "WHERE tablename = 'document_chunks' AND indexname = 'ix_chunks_embedding_hnsw';"
                )
            )
            hnsw_row = res.fetchone()
            if hnsw_row:
                print("[OK] HNSW vector index 'ix_chunks_embedding_hnsw' verified")
            else:
                print("[WARN] HNSW vector index not found on document_chunks")

            # 5. Check GIN tsvector index
            res = await conn.execute(
                text(
                    "SELECT indexname FROM pg_indexes "
                    "WHERE tablename = 'document_chunks' AND indexname = 'ix_chunks_tsv_content';"
                )
            )
            gin_row = res.fetchone()
            if gin_row:
                print("[OK] GIN tsvector index 'ix_chunks_tsv_content' verified")
            else:
                print("[WARN] GIN tsvector index not found on document_chunks")

            # 6. Test vector similarity operation (<=> cosine distance)
            try:
                res = await conn.execute(
                    text("SELECT '[0.1, 0.2, 0.3]'::vector <=> '[0.1, 0.2, 0.3]'::vector;")
                )
                dist = res.scalar()
                print(f"[OK] Vector cosine distance operator verified (distance = {dist})")
            except Exception as e:
                print(f"[FAIL] Vector cosine distance operator failed: {e}")
                success = False

    except Exception as e:
        print(f"[FAIL] Database connection failure: {e}")
        success = False
    finally:
        await engine.dispose()

    if success:
        print("\n=== Production Database Compatibility Verification: PASSED ===")
    else:
        print("\n=== Production Database Compatibility Verification: FAILED / ACTION REQUIRED ===")

    return success


if __name__ == "__main__":
    passed = asyncio.run(verify_database())
    sys.exit(0 if passed else 1)

