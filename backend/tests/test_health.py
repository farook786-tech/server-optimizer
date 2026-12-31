import pytest
from httpx import ASGITransport, AsyncClient
from backend.app.main import app


@pytest.mark.asyncio
async def test_health_endpoint():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/api/health")
        assert response.status_code == 200
        data = response.json()

        # Validate response structure
        assert data["status"] in ["healthy", "degraded", "unhealthy"]
        assert data["app_name"] == "InfraMind"
        assert "components" in data

        # API must be healthy
        api_comp = data["components"]["api"]
        assert api_comp["status"] == "healthy"
        assert "latency_ms" in api_comp

        # Downstream dependencies are checked dynamically
        assert "postgresql" in data["components"]
        assert "redis" in data["components"]
        assert "prometheus" in data["components"]

        # Request ID header must be present
        assert "x-request-id" in response.headers


@pytest.mark.asyncio
async def test_not_found_error_handling():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/api/non_existent_route")
        assert response.status_code == 404
        data = response.json()
        assert "error" in data
        assert data["error"]["code"] == "HTTP_404"
        assert "request_id" in data
