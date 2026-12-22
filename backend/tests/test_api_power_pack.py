import os
import sys
import pytest
import io
import pandas as pd
from unittest.mock import patch, MagicMock
from httpx import AsyncClient, ASGITransport

from app.main import app
from app.db.duckdb_engine import db_engine
from app.agent.orchestrator import agent_orchestrator

transport = ASGITransport(app=app)


@pytest.mark.asyncio
async def test_remote_dataset_endpoint_ssrf_blocked():
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        r = await client.post("/api/dataset/remote", json={
            "table_name": "internal_exploit",
            "url": "http://127.0.0.1:8000/secret.csv"
        })
        assert r.status_code == 400
        assert "SSRF Protection" in r.json()["detail"]


@pytest.mark.asyncio
async def test_remote_dataset_endpoint_success():
    with patch.object(db_engine, "register_remote_url") as mock_reg:
        mock_reg.return_value = {
            "success": True,
            "table_name": "public_covid",
            "row_count": 1250,
            "columns": ["date", "country", "confirmed"]
        }
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            r = await client.post("/api/dataset/remote", json={
                "table_name": "public_covid",
                "url": "https://raw.githubusercontent.com/datasets/covid-19/master/data.csv"
            })
            assert r.status_code == 200
            data = r.json()
            assert data["success"] is True
            assert data["table_name"] == "public_covid"
            assert data["row_count"] == 1250


@pytest.mark.asyncio
async def test_batch_upload_endpoint():
    csv1 = "id,name\n1,Alice\n2,Bob\n"
    csv2 = "code,score\n101,95.5\n102,88.0\n103,72.4\n"

    files = [
        ("files", ("users.csv", io.BytesIO(csv1.encode("utf-8")), "text/csv")),
        ("files", ("scores.csv", io.BytesIO(csv2.encode("utf-8")), "text/csv")),
    ]

    async with AsyncClient(transport=transport, base_url="http://test") as client:
        r = await client.post("/api/dataset/upload-batch", files=files)
        assert r.status_code == 200
        data = r.json()
        assert data["success"] is True
        assert data["total_tables"] == 2
        assert data["total_rows"] == 5
        table_names = [t["table_name"] for t in data["ingested_tables"]]
        assert "users" in table_names
        assert "scores" in table_names


@pytest.mark.asyncio
async def test_database_config_and_reset_endpoints(tmp_path, monkeypatch):
    import app.db.duckdb_engine as engine_mod
    monkeypatch.setattr(engine_mod, "DATA_DIR", tmp_path.resolve())
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Switch to disk mode
        r = await client.post("/api/database/config", json={
            "storage_mode": "disk",
            "file_path": "test_api_persist.duckdb"
        })
        assert r.status_code == 200
        assert r.json()["storage_mode"] == "disk"
        assert r.json()["db_path"] == str((tmp_path / "test_api_persist.duckdb").resolve())

        # Switch back to memory mode
        r = await client.post("/api/database/config", json={
            "storage_mode": "memory"
        })
        assert r.status_code == 200
        assert r.json()["storage_mode"] == "memory"

        # Reset database
        r = await client.post("/api/database/reset")
        assert r.status_code == 200
        assert r.json()["success"] is True


@pytest.mark.asyncio
async def test_agent_chart_morphing():
    session_id = "test-morph-session"
    agent_orchestrator.sessions[session_id] = [{
        "query": "Show MRR by plan tier",
        "sql": "SELECT plan_tier, sum(mrr) as total_mrr FROM saas_subscriptions GROUP BY plan_tier",
        "summary": "MRR distribution across tiers",
        "payload": {
            "user_query": "Show MRR by plan tier",
            "sql_query": "SELECT plan_tier, sum(mrr) as total_mrr FROM saas_subscriptions GROUP BY plan_tier",
            "execution_time_ms": 15.2,
            "total_pipeline_latency_ms": 45.0,
            "rows_scanned": 100,
            "total_rows": 3,
            "columns": ["plan_tier", "total_mrr"],
            "rows": [
                {"plan_tier": "Enterprise", "total_mrr": 50000},
                {"plan_tier": "Pro", "total_mrr": 30000},
                {"plan_tier": "Starter", "total_mrr": 10000}
            ],
            "chart_spec": {
                "title": "MRR by Plan Tier",
                "chart_type": "bar",
                "x_axis_key": "plan_tier",
                "y_axis_keys": ["total_mrr"],
                "executive_summary": "Enterprise tier dominates MRR."
            },
            "database_mode": "Embedded DuckDB (Zero-Cost)",
            "session_id": session_id
        }
    }]

    # Test 1: "switch to pie chart"
    events = []
    async for event in agent_orchestrator.run_pipeline("switch to pie chart", session_id=session_id):
        events.append(event)

    assert len(events) == 2, f"Expected 2 events for zero-latency morph, got {len(events)}"
    assert events[0]["type"] == "step"
    assert events[0]["step"] == "visualization_synthesis"
    assert "PIE" in events[0]["message"]
    assert events[1]["type"] == "complete"
    assert events[1]["payload"]["chart_spec"]["chart_type"] == "pie"

    # Test 2: "make it an area chart"
    events_area = []
    async for event in agent_orchestrator.run_pipeline("make it an area chart", session_id=session_id):
        events_area.append(event)

    assert len(events_area) == 2
    assert events_area[1]["payload"]["chart_spec"]["chart_type"] == "area"

    # Test 3: "display as line"
    events_line = []
    async for event in agent_orchestrator.run_pipeline("display as line", session_id=session_id):
        events_line.append(event)

    assert len(events_line) == 2
    assert events_line[1]["payload"]["chart_spec"]["chart_type"] == "line"
