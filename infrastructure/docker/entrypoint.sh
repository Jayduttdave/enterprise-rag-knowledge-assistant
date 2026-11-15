#!/bin/sh
set -e

echo "=== Enterprise RAG Knowledge Assistant Container Startup ==="
echo "Environment: ${ENVIRONMENT:-production}"
echo "Port: ${PORT:-8000}"

# Run database migrations if enabled (default: true)
if [ "${RUN_MIGRATIONS:-true}" = "true" ]; then
    echo "Running database schema migrations with Alembic..."
    alembic upgrade head
    echo "Migrations applied successfully."
else
    echo "Skipping migrations (RUN_MIGRATIONS=false)."
fi

# Seed demo corpus if explicitly requested
if [ "${SEED_DEMO_CORPUS:-false}" = "true" ]; then
    echo "Seeding production demo corpus..."
    python scripts/seed_production_corpus.py || echo "Warning: Corpus seeding encountered an issue, proceeding with startup."
fi

echo "Starting FastAPI ASGI production server..."
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}" --workers "${WORKERS:-2}"

