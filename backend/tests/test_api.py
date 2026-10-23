import pytest
from httpx import AsyncClient, ASGITransport
from app.main import app

transport = ASGITransport(app=app)

@pytest.mark.asyncio
async def test_health_endpoint():
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        r = await client.get("/api/health")
        assert r.status_code == 200
        data = r.json()
        assert data["status"] == "healthy"
        assert "database_mode" in data
        assert data["is_cloud_clickhouse"] is False

@pytest.mark.asyncio
async def test_schema_endpoint():
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        r = await client.get("/api/schema")
        assert r.status_code == 200
        data = r.json()
        assert "tables" in data
        assert len(data["tables"]) >= 2

@pytest.mark.asyncio
async def test_raw_sql_valid_query():
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        r = await client.post("/api/sql/raw", json={"sql": "SELECT count(*) as cnt FROM saas_subscriptions"})
        assert r.status_code == 200
        assert r.json()["success"] is True

@pytest.mark.asyncio
async def test_raw_sql_rejects_drop():
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        r = await client.post("/api/sql/raw", json={"sql": "DROP TABLE saas_subscriptions"})
        assert r.status_code == 400
        assert "Security Policy" in r.json()["detail"]

@pytest.mark.asyncio
async def test_raw_sql_rejects_delete():
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        r = await client.post("/api/sql/raw", json={"sql": "DELETE FROM saas_subscriptions WHERE 1=1"})
        assert r.status_code == 400
        assert "Security Policy" in r.json()["detail"]

@pytest.mark.asyncio
async def test_session_memory_lifecycle():
    from app.agent.orchestrator import agent_orchestrator
    session_id = "test-session-123"
    agent_orchestrator.sessions[session_id] = [{"query": "What is our total MRR by tier?", "sql": "SELECT ...", "summary": "MRR summary"}]
    assert session_id in agent_orchestrator.sessions

    async with AsyncClient(transport=transport, base_url="http://test") as client:
        r = await client.delete(f"/api/session/{session_id}")
        assert r.status_code == 200
        assert r.json()["status"] == "cleared"
        assert session_id not in agent_orchestrator.sessions
