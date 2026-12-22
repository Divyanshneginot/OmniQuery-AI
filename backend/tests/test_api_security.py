import io
import json
import pytest
from fastapi import HTTPException
from httpx import AsyncClient, ASGITransport
from app.main import app
from app.api.routes import _read_upload_capped, MAX_FILE_SIZE
from app.agent.orchestrator import agent_orchestrator

transport = ASGITransport(app=app)


class _SpoofedUploadFile:
    def __init__(self, payload: bytes, size):
        self._buf = io.BytesIO(payload)
        self.size = size
        self.filename = "spoof.csv"

    async def read(self, n: int = -1) -> bytes:
        return self._buf.read(n)


@pytest.mark.asyncio
async def test_read_upload_capped_ignores_missing_or_spoofed_size():
    oversized = b"z" * (MAX_FILE_SIZE + 10)
    for fake_size in (None, 12):
        with pytest.raises(HTTPException) as exc_info:
            await _read_upload_capped(_SpoofedUploadFile(oversized, fake_size), MAX_FILE_SIZE)
        assert exc_info.value.status_code == 413


@pytest.mark.asyncio
async def test_health_endpoint_fields():
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        r = await client.get("/api/health")
        assert r.status_code == 200
        data = r.json()
        assert data["version"] == "2.0.1"
        assert data["storage_mode"] in ("memory", "disk")
        assert "db_file" in data
        assert isinstance(data["llm_configured"], bool)
        assert isinstance(data["allowed_models"], list) and len(data["allowed_models"]) >= 3


@pytest.mark.asyncio
async def test_query_stream_rejects_invalid_model():
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        r = await client.post("/api/query/stream", json={"query": "show mrr", "model": "not-a-real-model"})
        assert r.status_code == 400
        assert "Invalid model" in r.json()["detail"]


@pytest.mark.asyncio
async def test_query_stream_sanitizes_internal_errors(monkeypatch):
    async def boom_pipeline(query, session_id=None, model=None):
        raise RuntimeError("SECRET_DB_TOKEN=super-secret-value")
        yield  # pragma: no cover

    monkeypatch.setattr(agent_orchestrator, "run_pipeline", boom_pipeline)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        r = await client.post("/api/query/stream", json={"query": "trigger error"})
        assert r.status_code == 200
        assert "super-secret-value" not in r.text
        data_lines = [line[6:] for line in r.text.splitlines() if line.startswith("data: ")]
        assert len(data_lines) == 1
        evt = json.loads(data_lines[0])
        assert evt["type"] == "error"
        assert "internal error" in evt["message"].lower()


@pytest.mark.asyncio
async def test_cors_blocks_unlisted_origin_with_no_credentials():
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        r = await client.options(
            "/api/health",
            headers={
                "Origin": "https://evil.example",
                "Access-Control-Request-Method": "GET",
            },
        )
        assert r.headers.get("access-control-allow-origin") != "https://evil.example"
        assert r.headers.get("access-control-allow-credentials") != "true"


@pytest.mark.asyncio
async def test_database_config_rejects_traversal_400():
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        r = await client.post("/api/database/config", json={
            "storage_mode": "disk",
            "file_path": "../escape.duckdb",
        })
        assert r.status_code == 400
        assert "Security Policy" in r.json()["detail"]


@pytest.mark.asyncio
async def test_upload_dataset_under_limit():
    """Verify normal file upload under 50MB succeeds."""
    csv_data = "col1,col2\nval1,val2\n"
    files = {"file": ("normal_data.csv", io.BytesIO(csv_data.encode("utf-8")), "text/csv")}
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        r = await client.post("/api/dataset/upload", files=files)
        assert r.status_code == 200
        assert r.json()["success"] is True


@pytest.mark.asyncio
async def test_upload_dataset_exceeding_50mb_rejected_413():
    """Verify single file upload exceeding 50MB returns HTTP 413 Payload Too Large."""
    oversized_size = 50 * 1024 * 1024 + 1024
    oversized_content = b"a" * oversized_size
    files = {"file": ("large_exploit.csv", io.BytesIO(oversized_content), "text/csv")}

    async with AsyncClient(transport=transport, base_url="http://test") as client:
        r = await client.post("/api/dataset/upload", files=files)
        assert r.status_code == 413
        assert "exceeds maximum allowed limit" in r.json()["detail"]


@pytest.mark.asyncio
async def test_batch_upload_single_file_exceeding_limit_rejected_413():
    """Verify batch upload rejects when an individual file exceeds 50MB."""
    oversized_size = 50 * 1024 * 1024 + 1024
    oversized_content = b"x" * oversized_size
    files = [
        ("files", ("normal.csv", io.BytesIO(b"id,name\n1,Alice\n"), "text/csv")),
        ("files", ("huge.csv", io.BytesIO(oversized_content), "text/csv")),
    ]

    async with AsyncClient(transport=transport, base_url="http://test") as client:
        r = await client.post("/api/dataset/upload-batch", files=files)
        assert r.status_code == 413
        assert "exceeds maximum allowed limit" in r.json()["detail"]


@pytest.mark.asyncio
async def test_batch_upload_total_size_exceeding_200mb_rejected_413():
    """Verify batch upload rejects when cumulative files exceed 200MB."""
    size_45mb = 45 * 1024 * 1024
    chunk_45mb = b"k" * size_45mb
    files = [
        ("files", (f"file_{i}.csv", io.BytesIO(chunk_45mb), "text/csv"))
        for i in range(5)
    ]

    async with AsyncClient(transport=transport, base_url="http://test") as client:
        r = await client.post("/api/dataset/upload-batch", files=files)
        assert r.status_code == 413
        assert "exceeds maximum limit" in r.json()["detail"]
