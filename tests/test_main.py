import pytest
from httpx import AsyncClient

from app.main import app


@pytest.mark.asyncio
async def test_root(async_client: AsyncClient):
    response = await async_client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "connected"}
