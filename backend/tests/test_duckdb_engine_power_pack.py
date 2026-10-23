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
    mock_conn = MagicMock()
    mock_desc_df = pd.DataFrame({"column_name": ["id", "val"]})

    def side_effect(sql, *args, **kwargs):
        mock_res = MagicMock()
        if "DESCRIBE" in sql:
            mock_res.df.return_value = mock_desc_df
        elif "count(*)" in sql:
            mock_res.fetchone.return_value = [100]
        return mock_res

    mock_conn.execute.side_effect = side_effect
    engine.conn = mock_conn

    res = engine.register_remote_url("public_data", "https://example.com/sample.csv")
    assert res["success"] is True
    assert res["table_name"] == "public_data"
    assert res["row_count"] == 100
    assert res["columns"] == ["id", "val"]


def test_switch_storage_mode_to_disk_and_back(tmp_path):
    engine = DuckDBEngine(":memory:")
    try:
        assert engine.mode == "Embedded DuckDB (Zero-Cost)"
        db_file = str(tmp_path / "test_power_pack.duckdb")

        # Switch to persistent disk
        res = engine.switch_storage_mode(db_file)
        assert res["success"] is True
        assert res["storage_mode"] == "disk"
        assert res["db_path"] == db_file
        assert "test_power_pack.duckdb" in engine.mode

        # Verify active template tables are loaded and queryable
        query_res = engine.execute_query("SELECT count(*) as cnt FROM saas_subscriptions;")
        assert query_res["success"] is True
        assert query_res["rows"][0]["cnt"] > 0

        # Switch back to memory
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
