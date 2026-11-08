"""Integration tests for database session health check logic."""

import pytest
from unittest.mock import AsyncMock, patch
from app.database.session import check_db_health


@pytest.mark.asyncio
async def test_check_db_health_graceful_failure():
    """Verify check_db_health returns structured unhealthy payload on connection failure."""
    with patch("app.database.session.AsyncSessionLocal") as mock_session_factory:
        mock_session = AsyncMock()
        mock_session.__aenter__.side_effect = ConnectionRefusedError("Could not connect to database on port 5432")
        mock_session_factory.return_value = mock_session

        health = await check_db_health()
        assert health["status"] == "unhealthy"
        assert health["pgvector_installed"] is False
        assert "Could not connect to database" in health["error"]
        assert health["latency_ms"] >= 0.0

