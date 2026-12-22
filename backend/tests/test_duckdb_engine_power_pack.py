import os
import sys
import pytest
import pandas as pd
from unittest.mock import MagicMock, patch

from app.db.duckdb_engine import DuckDBEngine, is_safe_remote_url


def test_is_safe_remote_url():
    # Loopback and Localhost
    assert not is_safe_remote_url("http://localhost:8000/data.csv")
    assert not is_safe_remote_url("http://127.0.0.1:8000/data.csv")
    assert not is_safe_remote_url("https://127.0.0.1/data.parquet")
    assert not is_safe_remote_url("http://0.0.0.0:8000/data.csv")

    # Private IPv4 ranges
    assert not is_safe_remote_url("http://10.0.0.1/data.csv")
    assert not is_safe_remote_url("http://10.255.255.255/data.csv")
    assert not is_safe_remote_url("http://192.168.1.1/data.csv")
    assert not is_safe_remote_url("http://172.16.0.1/data.csv")
    assert not is_safe_remote_url("http://172.31.255.255/data.csv")

    # Cloud metadata link-local
    assert not is_safe_remote_url("http://169.254.169.254/latest/meta-data")

    # Disallowed schemes
    assert not is_safe_remote_url("ftp://example.com/data.csv")
    assert not is_safe_remote_url("file:///etc/passwd")

    # Valid public URLs
    assert is_safe_remote_url("https://raw.githubusercontent.com/datasets/covid-19/master/data.csv")
    assert is_safe_remote_url("http://example.com/public_dataset.parquet")


def test_register_remote_url_ssrf_blocking():
    engine = DuckDBEngine(":memory:")
    try:
        with pytest.raises(ValueError, match="SSRF Protection"):
            engine.register_remote_url("bad_table", "http://localhost:8080/data.csv")

        with pytest.raises(ValueError, match="SSRF Protection"):
            engine.register_remote_url("bad_table", "http://192.168.0.1/internal.csv")

        with pytest.raises(ValueError, match="SSRF Protection"):
            engine.register_remote_url("bad_table", "http://169.254.169.254/metadata")
    finally:
        engine.close()


def test_register_remote_url_execution():
    engine = DuckDBEngine(":memory:")
    try:
        csv_bytes = b"id,val\n1,10\n2,20\n3,30\n"
        with patch("app.db.duckdb_engine._fetch_remote_bytes", return_value=csv_bytes) as mock_fetch:
            res = engine.register_remote_url("public_data", "https://example.com/sample.csv")
            mock_fetch.assert_called_once_with("https://example.com/sample.csv")
        assert res["success"] is True
        assert res["table_name"] == "public_data"
        assert res["row_count"] == 3
        assert res["columns"] == ["id", "val"]
        q = engine.execute_query("SELECT sum(val) as total FROM public_data;")
        assert q["rows"][0]["total"] == 60
    finally:
        engine.close()


def test_switch_storage_mode_to_disk_and_back(tmp_path, monkeypatch):
    import app.db.duckdb_engine as engine_mod
    monkeypatch.setattr(engine_mod, "DATA_DIR", tmp_path.resolve())
    engine = DuckDBEngine(":memory:")
    try:
        assert engine.mode == "Embedded DuckDB (Zero-Cost)"
        db_name = "test_power_pack.duckdb"
        expected_path = str((tmp_path / db_name).resolve())

        res = engine.switch_storage_mode(db_name)
        assert res["success"] is True
        assert res["storage_mode"] == "disk"
        assert res["db_path"] == expected_path
        assert db_name in engine.mode

        query_res = engine.execute_query("SELECT count(*) as cnt FROM saas_subscriptions;")
        assert query_res["success"] is True
        assert query_res["rows"][0]["cnt"] > 0

        res_mem = engine.switch_storage_mode(":memory:")
        assert res_mem["success"] is True
        assert res_mem["storage_mode"] == "memory"
        assert engine.mode == "Embedded DuckDB (Zero-Cost)"
    finally:
        engine.close()


def test_reset_database():
    engine = DuckDBEngine(":memory:")
    try:
        df = pd.DataFrame({"x": [1, 2, 3], "y": ["a", "b", "c"]})
        engine.register_uploaded_dataset("custom_table_to_drop", df)

        schema = engine.get_schema_summary()
        assert "custom_table_to_drop" in schema["tables"]

        # Reset database back to starter templates
        reset_res = engine.reset_database()
        assert reset_res["success"] is True

        schema_after = engine.get_schema_summary()
        assert "custom_table_to_drop" not in schema_after["tables"]
        assert "saas_subscriptions" in schema_after["tables"]
    finally:
        engine.close()


def test_register_batch_datasets():
    engine = DuckDBEngine(":memory:")
    try:
        df1 = pd.DataFrame({"id": [1, 2], "val": ["A", "B"]})
        df2 = pd.DataFrame({"code": [10, 20, 30], "metric": [1.1, 2.2, 3.3]})
        df3 = pd.DataFrame({"x": [100]})

        batch = [
            ("batch_t1", df1),
            ("batch_t2", df2),
            ("batch_t3", df3),
        ]

        results = engine.register_batch_datasets(batch)
        assert len(results) == 3
        assert results[0]["table_name"] == "batch_t1"
        assert results[0]["row_count"] == 2
        assert results[1]["table_name"] == "batch_t2"
        assert results[1]["row_count"] == 3
        assert results[2]["table_name"] == "batch_t3"
        assert results[2]["row_count"] == 1

        # Verify tables queryable
        q = engine.execute_query("SELECT sum(metric) as total FROM batch_t2;")
        assert q["rows"][0]["total"] == pytest.approx(6.6)
    finally:
        engine.close()
