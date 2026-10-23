import pytest
import pandas as pd
from app.db.duckdb_engine import DuckDBEngine, db_engine


def test_default_template_loading_and_schema():
    """Verify default engine boots into SaaS template with zero cloud dependencies."""
    assert db_engine.active_template == "saas"
    assert db_engine.mode == "Embedded DuckDB (Zero-Cost)"
    assert set(db_engine.available_templates) == {"saas", "ecommerce", "telemetry"}

    schema = db_engine.get_schema_summary()
    assert schema["mode"] == "Embedded DuckDB (Zero-Cost)"
    assert schema["active_template"] == "saas"

    tables = schema["tables"]
    assert "saas_subscriptions" in tables
    assert "customer_activity" in tables

    assert tables["saas_subscriptions"]["row_count"] == 2500
    assert tables["customer_activity"]["row_count"] == 2500

    sub_cols = [c["name"] for c in tables["saas_subscriptions"]["columns"]]
    for expected_col in ["customer_id", "plan_tier", "mrr", "signup_date", "status", "country", "churn_date"]:
        assert expected_col in sub_cols

    act_cols = [c["name"] for c in tables["customer_activity"]["columns"]]
    for expected_col in ["event_id", "customer_id", "event_name", "session_duration_sec", "timestamp"]:
        assert expected_col in act_cols


def test_template_switching():
    """Verify engine dynamically unregisters previous datasets and switches templates."""
    res_ecom = db_engine.load_template("ecommerce")
    assert res_ecom["success"] is True
    assert res_ecom["active_template"] == "ecommerce"

    schema_ecom = db_engine.get_schema_summary()
    assert schema_ecom["active_template"] == "ecommerce"
    assert "ecommerce_orders" in schema_ecom["tables"]
    assert "product_inventory" in schema_ecom["tables"]
    assert "saas_subscriptions" not in schema_ecom["tables"]
    assert schema_ecom["tables"]["ecommerce_orders"]["row_count"] == 2500
    assert schema_ecom["tables"]["product_inventory"]["row_count"] == 500

    res_tel = db_engine.load_template("telemetry")
    assert res_tel["success"] is True
    assert res_tel["active_template"] == "telemetry"

    schema_tel = db_engine.get_schema_summary()
    assert schema_tel["active_template"] == "telemetry"
    assert "api_telemetry" in schema_tel["tables"]
    assert "ecommerce_orders" not in schema_tel["tables"]
    assert schema_tel["tables"]["api_telemetry"]["row_count"] == 3000

    with pytest.raises(ValueError, match="Unknown template"):
        db_engine.load_template("non_existent_template")

    db_engine.load_template("saas")
    assert db_engine.active_template == "saas"


def test_query_execution_and_latency():
    """Verify analytical queries run in <50ms with correct structure and aggregation."""
    db_engine.load_template("saas")

    query = """
    SELECT plan_tier, count(*) as count, round(avg(mrr), 2) as avg_mrr
    FROM saas_subscriptions
    GROUP BY plan_tier
    ORDER BY avg_mrr DESC;
    """
    result = db_engine.execute_query(query)

    assert result["success"] is True
    assert result["total_rows_returned"] == 3
    assert len(result["rows"]) == 3
    assert set(result["columns"]) == {"plan_tier", "count", "avg_mrr"}
    assert result["execution_time_ms"] < 50.0

    tiers = [r["plan_tier"] for r in result["rows"]]
    assert "Enterprise" in tiers
    assert "Pro" in tiers
    assert "Starter" in tiers


def test_dangerous_query_blocking():
    """Verify security guardrails block any mutating or dangerous SQL keywords."""
    dangerous_queries = [
        "DROP TABLE saas_subscriptions;",
        "DELETE FROM saas_subscriptions WHERE mrr < 50;",
        "UPDATE saas_subscriptions SET mrr = 999;",
        "TRUNCATE TABLE saas_subscriptions;",
        "ALTER TABLE saas_subscriptions DROP COLUMN mrr;",
        "ATTACH 'production.db';",
        "DETACH production;",
        "INSTALL httpfs;",
        "LOAD httpfs;",
        "PRAGMA version;",
        "COPY saas_subscriptions TO 'leak.csv';",
        "INSERT INTO saas_subscriptions VALUES ('c999', 'Pro', 100, '2026-01-01', 'Active', 'US', NULL);",
    ]

    for sql in dangerous_queries:
        with pytest.raises(ValueError, match="Security Policy"):
            db_engine.execute_query(sql)


def test_dynamic_dataframe_upload_registration():
    """Verify Bring-Your-Own-Data (BYOD) registration sanitizes names and allows immediate querying."""
    df_custom = pd.DataFrame({
        "employee_id": [f"EMP_{i}" for i in range(1, 151)],
        "department": ["Engineering", "Product", "Sales", "Design"] * 37 + ["Engineering", "Sales"],
        "performance_score": [round(float(x), 2) for x in range(150)],
    })

    raw_table_name = "Q3 Employee Performance Score (2026)!"
    upload_meta = db_engine.register_uploaded_dataset(raw_table_name, df_custom)

    expected_table = "q3_employee_performance_score_2026"
    assert upload_meta["table_name"] == expected_table
    assert upload_meta["row_count"] == 150
    assert upload_meta["columns"] == ["employee_id", "department", "performance_score"]

    query_res = db_engine.execute_query(
        f'SELECT count(*) as total, avg(performance_score) as avg_score FROM "{expected_table}";'
    )
    assert query_res["success"] is True
    assert query_res["rows"][0]["total"] == 150

    schema = db_engine.get_schema_summary()
    assert expected_table in schema["tables"]
    assert schema["tables"][expected_table]["row_count"] == 150
