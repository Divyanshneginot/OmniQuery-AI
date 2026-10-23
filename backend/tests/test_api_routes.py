import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.db.duckdb_engine import db_engine

client = TestClient(app)

def test_health_check_endpoint():
    response = client.get("/api/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert "DuckDB" in data["database_mode"]
    assert data["is_cloud_clickhouse"] is False
    assert "saas" in data["available_templates"]


def test_schema_endpoint():
    response = client.get("/api/schema")
    assert response.status_code == 200
    data = response.json()
    assert "tables" in data
    assert len(data["tables"]) > 0


def test_template_switching_api():
    # Switch to ecommerce
    res_ecom = client.post("/api/template/switch", json={"template": "ecommerce"})
    assert res_ecom.status_code == 200
    data_ecom = res_ecom.json()
    assert data_ecom["success"] is True
    assert data_ecom["active_template"] == "ecommerce"
    assert "ecommerce_orders" in data_ecom["schema"]["tables"]

    # Switch to telemetry
    res_tel = client.post("/api/template/switch", json={"template": "telemetry"})
    assert res_tel.status_code == 200
    data_tel = res_tel.json()
    assert data_tel["active_template"] == "telemetry"
    assert "api_telemetry" in data_tel["schema"]["tables"]

    # Switch back to saas
    res_saas = client.post("/api/template/switch", json={"template": "saas"})
    assert res_saas.status_code == 200
    assert res_saas.json()["active_template"] == "saas"

    # Invalid template
    res_bad = client.post("/api/template/switch", json={"template": "invalid_template"})
    assert res_bad.status_code == 400


def test_raw_sql_execution_api():
    client.post("/api/template/switch", json={"template": "saas"})
    query = "SELECT plan_tier, count(*) as count FROM saas_subscriptions GROUP BY plan_tier;"
    response = client.post("/api/sql/raw", json={"sql": query})
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert len(data["rows"]) == 3


def test_raw_sql_security_blocking_api():
    dangerous_query = "DROP TABLE saas_subscriptions;"
    response = client.post("/api/sql/raw", json={"sql": dangerous_query})
    assert response.status_code == 400
    assert "Security Policy" in response.json()["detail"]


def test_dataset_upload_csv_api():
    csv_content = b"customer,revenue,region\nAcme Corp,12000,Americas\nGlobex,8500,EMEA\nInitech,4500,APAC\n"
    response = client.post(
        "/api/dataset/upload",
        files={"file": ("partner_revenue.csv", csv_content, "text/csv")}
    )
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert data["dataset"]["table_name"] == "partner_revenue"
    assert data["dataset"]["row_count"] == 3

    # Query uploaded dataset
    check = client.post("/api/sql/raw", json={"sql": "SELECT sum(revenue) as total FROM partner_revenue;"})
    assert check.status_code == 200
    assert check.json()["rows"][0]["total"] == 25000
