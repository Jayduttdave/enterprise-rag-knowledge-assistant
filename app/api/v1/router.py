"""API v1 master router assembly."""

from fastapi import APIRouter
from app.api.v1.endpoints import documents, health

api_router = APIRouter()

# Mount health & observability endpoints
api_router.include_router(health.router)

# Mount document ingestion & management endpoints
api_router.include_router(documents.router)

