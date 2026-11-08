"""API v1 master router assembly."""

from fastapi import APIRouter
from app.api.v1.endpoints import health

api_router = APIRouter()

# Mount health & observability endpoints
api_router.include_router(health.router)

