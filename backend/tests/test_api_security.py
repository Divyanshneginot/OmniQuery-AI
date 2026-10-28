import io
import pytest
from httpx import AsyncClient, ASGITransport
from app.main import app

transport = ASGITransport(app=app)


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
