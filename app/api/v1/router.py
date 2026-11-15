"""API v1 master router assembly."""

from fastapi import APIRouter
from app.api.v1.endpoints import ask, documents, evaluation, health, observability, search

api_router = APIRouter()

# Mount health & system probes
api_router.include_router(health.router)

# Mount observability & telemetry
api_router.include_router(observability.router)

# Mount document ingestion & lifecycle management
api_router.include_router(documents.router)

# Mount search & multi-strategy retrieval
api_router.include_router(search.router)

# Mount grounded Q&A and verification
api_router.include_router(ask.router)

# Mount evaluation and benchmark reporting
api_router.include_router(evaluation.router)
