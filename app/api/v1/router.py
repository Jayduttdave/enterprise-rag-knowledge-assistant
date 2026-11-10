"""API v1 master router assembly."""

from fastapi import APIRouter
from app.api.v1.endpoints import ask, documents, health, search

api_router = APIRouter()

# Mount health & observability endpoints
api_router.include_router(health.router)

# Mount document ingestion & management endpoints
api_router.include_router(documents.router)

# Mount search & retrieval endpoints
api_router.include_router(search.router)

# Mount grounded Q&A / RAG generation endpoints
api_router.include_router(ask.router)
