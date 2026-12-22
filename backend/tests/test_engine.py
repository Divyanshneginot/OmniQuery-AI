import sys
import os
import asyncio
import pytest
import pandas as pd

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
sys.stdout.reconfigure(encoding='utf-8')

from app.db.duckdb_engine import db_engine
from app.agent.orchestrator import agent_orchestrator

def test_database_initialization():
    print("\n--- TEST 1: Database Initialization & Schema Introspection ---")
    summary = db_engine.get_schema_summary()
    print(f"Engine Mode: {summary['mode']}")
    assert len(summary['tables']) >= 2, "Expected at least 2 tables in active template"
    for table_name, info in summary['tables'].items():
        print(f"Table '{table_name}': {info['row_count']:,} rows, {len(info['columns'])} columns")
        assert info['row_count'] > 0, f"Table {table_name} is empty!"
    print("✓ Schema introspection test passed!")

def test_query_execution_and_latency():
    print("\n--- TEST 2: High-Speed OLAP Execution ---")
    db_engine.load_template("saas")
    test_queries = [
        ("SaaS MRR Aggregation", "SELECT plan_tier, sum(mrr) as total_mrr, count(*) as customers FROM saas_subscriptions GROUP BY plan_tier ORDER BY total_mrr DESC"),
        ("Customer Activity Stats", "SELECT event_name, count(*) as count, round(avg(session_duration_sec), 1) as avg_duration FROM customer_activity GROUP BY event_name ORDER BY count DESC"),
    ]

    for label, sql in test_queries:
        res = db_engine.execute_query(sql)
        print(f"[{label}] Execution Time: {res['execution_time_ms']} ms | Rows Returned: {res['total_rows_returned']}")
        assert res['success'] is True
        assert res['execution_time_ms'] < 200, f"Query took too long: {res['execution_time_ms']}ms"
        assert len(res['rows']) > 0
    print("✓ High-speed query execution test passed!")

@pytest.mark.asyncio
async def test_agent_pipeline_streaming(monkeypatch):
    print("\n--- TEST 3: Multi-Step Agent Pipeline & Streaming ---")
    db_engine.load_template("saas")

    async def fake_call_gemini(prompt: str, model_name=None) -> str:
        if "chart_type" in prompt or "executive_summary" in prompt:
            return (
                '{"title":"MRR by Plan Tier","chart_type":"bar","x_axis_key":"plan_tier",'
                '"y_axis_keys":["total_mrr"],"series_names":["Total MRR"],'
                '"executive_summary":"Enterprise drives highest MRR."}'
            )
        return (
            "```sql\n"
            "SELECT plan_tier, sum(mrr) as total_mrr, count(*) as customers "
            "FROM saas_subscriptions GROUP BY plan_tier ORDER BY total_mrr DESC;\n"
            "```"
        )

    monkeypatch.setattr(agent_orchestrator, "client_initialized", True)
    monkeypatch.setattr(agent_orchestrator, "_call_gemini_async", fake_call_gemini)

    user_query = "What is our total MRR by plan tier?"
    events = []
    async for event in agent_orchestrator.run_pipeline(user_query):
        events.append(event)
        event_type = event.get('type')
        if event_type == 'step':
            print(f"  [Step] {event.get('step')}: {event.get('message')}")
        elif event_type == 'complete':
            payload = event['payload']
            print(f"  [Complete] Query: {payload['sql_query'][:60]}... | Latency: {payload['execution_time_ms']}ms")
            print(f"  [Chart Spec] Title: {payload['chart_spec']['title']} | Type: {payload['chart_spec']['chart_type']}")
            print(f"  [Executive Summary] {payload['chart_spec']['executive_summary']}")

    assert len(events) >= 4, "Expected at least 4 steps in the agent pipeline"
    complete_event = next((e for e in events if e.get('type') == 'complete'), None)
    assert complete_event is not None
    assert complete_event['payload']['total_rows'] > 0
    print("✓ Agent pipeline streaming test passed!")

def test_dataset_upload_and_query():
    print("\n--- TEST 4: Custom Dataset Ingest & Query ---")
    test_df = pd.DataFrame([
        {"user_id": 101, "churn_probability": 0.85, "tier": "Enterprise", "mrr": 4500.0},
        {"user_id": 102, "churn_probability": 0.12, "tier": "Pro", "mrr": 1200.0},
        {"user_id": 103, "churn_probability": 0.94, "tier": "Enterprise", "mrr": 9200.0}
    ])
    reg_res = db_engine.register_uploaded_dataset("user_churn_risk", test_df)
    print(f"[Dynamic Ingest] Table '{reg_res['table_name']}' created with {reg_res['row_count']} rows")
    
    query_uploaded = db_engine.execute_query("SELECT tier, avg(churn_probability) as avg_churn, sum(mrr) as total_mrr FROM user_churn_risk GROUP BY tier ORDER BY total_mrr DESC;")
    print(f"[Query Custom Table] Returned {len(query_uploaded['rows'])} rows in {query_uploaded['execution_time_ms']} ms")
    assert query_uploaded['success'] is True
    assert len(query_uploaded['rows']) == 2
    print("✓ Custom Dataset Ingestion tests passed!")


@pytest.mark.asyncio
async def test_orchestrator_malformed_chart_json_falls_back(monkeypatch):
    db_engine.load_template("saas")

    async def bad_chart_llm(prompt: str, model_name=None) -> str:
        if "chart_type" in prompt or "executive_summary" in prompt:
            return '{"chart_type": 12345, "y_axis_keys": "not-a-list"}'
        return "```sql\nSELECT plan_tier, sum(mrr) as total_mrr FROM saas_subscriptions GROUP BY plan_tier;\n```"

    monkeypatch.setattr(agent_orchestrator, "client_initialized", True)
    monkeypatch.setattr(agent_orchestrator, "_call_gemini_async", bad_chart_llm)

    events = [e async for e in agent_orchestrator.run_pipeline("total mrr by tier")]
    complete = next(e for e in events if e.get("type") == "complete")
    spec = complete["payload"]["chart_spec"]
    assert isinstance(spec["chart_type"], str)
    assert isinstance(spec["y_axis_keys"], list)


@pytest.mark.asyncio
async def test_orchestrator_retries_transient_503(monkeypatch):
    from unittest.mock import MagicMock

    calls = {"n": 0}

    def flaky_generate(*args, **kwargs):
        calls["n"] += 1
        if calls["n"] < 3:
            raise RuntimeError("503 UNAVAILABLE: temporary overload")
        resp = MagicMock()
        resp.text = "SELECT 1"
        return resp

    async def fast_sleep(_delay):
        return None

    fake_client = MagicMock()
    fake_client.models.generate_content.side_effect = flaky_generate
    monkeypatch.setattr(agent_orchestrator, "client_initialized", True)
    monkeypatch.setattr(agent_orchestrator, "client", fake_client, raising=False)
    monkeypatch.setattr(asyncio, "sleep", fast_sleep)

    text = await agent_orchestrator._call_gemini_async("ping")
    assert text == "SELECT 1"
    assert calls["n"] == 3


@pytest.mark.asyncio
async def test_orchestrator_runs_rule_fallback_only_once(monkeypatch):
    db_engine.load_template("saas")
    fallback_calls = {"n": 0}

    def spy_rule_sql(user_query, schema_summary):
        fallback_calls["n"] += 1
        return "SELECT nonexistent_col FROM saas_subscriptions;"

    async def failing_llm(prompt: str, model_name=None) -> str:
        raise RuntimeError("503 UNAVAILABLE")

    monkeypatch.setattr(agent_orchestrator, "client_initialized", True)
    monkeypatch.setattr(agent_orchestrator, "_call_gemini_async", failing_llm)
    monkeypatch.setattr(agent_orchestrator, "_generate_rule_based_sql", spy_rule_sql)

    events = [e async for e in agent_orchestrator.run_pipeline("broken query")]
    assert any(e.get("type") == "error" for e in events)
    assert fallback_calls["n"] == 1


def test_orchestrator_session_lru_eviction(monkeypatch):
    monkeypatch.setattr(agent_orchestrator, "sessions", type(agent_orchestrator.sessions)())
    for i in range(105):
        agent_orchestrator._record_session(f"sid_{i}", {"query": f"q{i}", "sql": "SELECT 1", "summary": ""})
    assert len(agent_orchestrator.sessions) == 100
    for i in range(5):
        assert f"sid_{i}" not in agent_orchestrator.sessions
    assert "sid_104" in agent_orchestrator.sessions
