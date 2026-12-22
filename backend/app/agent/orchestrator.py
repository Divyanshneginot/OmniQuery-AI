import copy
import warnings
warnings.filterwarnings("ignore", category=DeprecationWarning)

import asyncio
import json
import logging
import os
import re
import time
from collections import OrderedDict
from typing import AsyncGenerator, Dict, Any, Optional, List
from google import genai
from google.genai import types
from dotenv import load_dotenv
from pydantic import BaseModel, Field, ValidationError

from app.db.duckdb_engine import db_engine, sanitize_db_error
from app.agent.prompts import (
    get_sql_generation_prompt,
    get_self_healing_prompt,
    get_chart_and_insight_prompt
)

load_dotenv()
logger = logging.getLogger(__name__)

DEFAULT_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip() or "gemini-3.5-flash-lite"
BASE_ALLOWED_MODELS = ["gemini-3.5-flash-lite", "gemini-3.8-flash", "gemini-4-helium"]
MAX_SESSIONS = 100

TRANSIENT_ERROR_TOKENS = (
    "429",
    "503",
    "504",
    "UNAVAILABLE",
    "RESOURCE_EXHAUSTED",
    "DEADLINE_EXCEEDED",
)

CHART_MORPH_PATTERN = re.compile(
    r'^(?:switch\s+to|change\s+to|make\s+(?:this|it)\s+(?:a|an)?|show\s+as|display\s+as)\s+(bar|line|area|pie|metric_cards?|table)',
    re.IGNORECASE
)


class KeyMetricModel(BaseModel):
    label: str = "Metric"
    value: str = ""
    trend: Optional[str] = "neutral"


class ChartSpecModel(BaseModel):
    title: str = "Query Results Visualization"
    chart_type: str = "bar"
    x_axis_key: str = "name"
    y_axis_keys: List[str] = Field(default_factory=lambda: ["total_metric"])
    series_names: List[str] = Field(default_factory=lambda: ["Total Metric"])
    color_palette: List[str] = Field(default_factory=lambda: ["#38bdf8", "#818cf8", "#f43f5e"])
    executive_summary: str = "Query executed successfully and analyzed by OmniQuery AI."
    key_metrics: List[KeyMetricModel] = Field(default_factory=list)
    suggested_followups: List[str] = Field(default_factory=list)


class AgentOrchestrator:
    def __init__(self):
        self.api_key = os.getenv("GEMINI_API_KEY", "").strip()
        self.model_name = DEFAULT_MODEL
        self.allowed_models: List[str] = list(BASE_ALLOWED_MODELS)
        if self.model_name not in self.allowed_models:
            self.allowed_models.append(self.model_name)
        self.client_initialized = False
        self.sessions: OrderedDict[str, List[Dict[str, Any]]] = OrderedDict()

        use_vertex = os.getenv("GOOGLE_GENAI_USE_VERTEXAI", "false").lower() == "true"

        try:
            if use_vertex:
                project = os.getenv("GOOGLE_CLOUD_PROJECT")
                location = os.getenv("GOOGLE_CLOUD_LOCATION")
                self.client = genai.Client(vertexai=True, project=project, location=location)
                self.client_initialized = True
                logger.info(f"Gemini agent initialized via Vertex AI ({self.model_name})")
            elif self.api_key:
                self.client = genai.Client(api_key=self.api_key)
                self.client_initialized = True
                logger.info(f"Gemini agent initialized with API Key ({self.model_name})")
            else:
                logger.warning("No Gemini API key provided. Running in deterministic heuristic mode.")
        except Exception as e:
            logger.error(f"Failed to initialize Gemini API: {e}")

    def _record_session(self, session_id: str, entry: Dict[str, Any]) -> None:
        if session_id in self.sessions:
            self.sessions.move_to_end(session_id)
        else:
            self.sessions[session_id] = []
        self.sessions[session_id].append(entry)
        self.sessions[session_id] = self.sessions[session_id][-10:]
        while len(self.sessions) > MAX_SESSIONS:
            self.sessions.popitem(last=False)

    def _extract_sql_from_response(self, text: str) -> str:
        """Extracts SQL from markdown code block or plain text."""
        if not text:
            return ""
        match = re.search(r"```(?:sql)?\s*(.*?)\s*```", text, re.DOTALL | re.IGNORECASE)
        if match:
            return match.group(1).strip()
        select_match = re.search(r"(SELECT\s+.*|WITH\s+.*)", text, re.DOTALL | re.IGNORECASE)
        if select_match:
            return select_match.group(1).strip()
        return text.strip()

    def _extract_json_from_response(self, text: str) -> Dict[str, Any]:
        """Extracts JSON object from markdown block or raw text."""
        if not text:
            return {}
        cleaned = text.strip()
        json_match = re.search(r"```(?:json)?\s*({.*?})\s*```", cleaned, re.DOTALL)
        if json_match:
            cleaned = json_match.group(1).strip()
        elif "{" in cleaned and "}" in cleaned:
            start = cleaned.find("{")
            end = cleaned.rfind("}") + 1
            cleaned = cleaned[start:end]

        try:
            return json.loads(cleaned)
        except Exception as e:
            logger.warning(f"Failed to parse JSON response: {e}")
            return {}

    async def _call_gemini_async(self, prompt: str, model_name: Optional[str] = None) -> str:
        """Calls Gemini API asynchronously in threadpool with timeout and bounded retries."""
        if not self.client_initialized:
            return ""

        target_model = model_name or self.model_name
        config = types.GenerateContentConfig(
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True)
        )
        backoffs = (0.5, 1.5)
        max_attempts = len(backoffs) + 1

        for attempt in range(1, max_attempts + 1):
            try:
                response = await asyncio.wait_for(
                    asyncio.to_thread(
                        self.client.models.generate_content,
                        model=target_model,
                        contents=prompt,
                        config=config,
                    ),
                    timeout=25.0,
                )
                return response.text or ""
            except asyncio.TimeoutError:
                if attempt < max_attempts:
                    delay = backoffs[attempt - 1]
                    logger.warning(f"Gemini call timed out (attempt {attempt}). Retrying in {delay}s...")
                    await asyncio.sleep(delay)
                else:
                    raise
            except Exception as e:
                err_str = str(e)
                is_transient = (
                    any(tok in err_str for tok in TRANSIENT_ERROR_TOKENS)
                    or "quota" in err_str.lower()
                )
                if is_transient and attempt < max_attempts:
                    delay = backoffs[attempt - 1]
                    logger.warning(f"Gemini transient error (attempt {attempt}). Retrying in {delay}s...")
                    await asyncio.sleep(delay)
                else:
                    raise
        return ""

    async def run_pipeline(
        self,
        user_query: str,
        session_id: Optional[str] = None,
        model: Optional[str] = None,
    ) -> AsyncGenerator[Dict[str, Any], None]:
        """Multi-step agent loop yielding streaming SSE thought trace."""
        start_pipeline_time = time.perf_counter()
        target_model = model or self.model_name

        # Zero-Latency Conversational Chart Morphing Check
        morph_match = CHART_MORPH_PATTERN.search(user_query.strip())
        if morph_match and session_id and session_id in self.sessions and self.sessions[session_id]:
            self.sessions.move_to_end(session_id)
            last_entry = self.sessions[session_id][-1]
            last_payload = last_entry.get("payload") if isinstance(last_entry, dict) and "payload" in last_entry else (last_entry if isinstance(last_entry, dict) and "chart_spec" in last_entry else None)

            if last_payload and "chart_spec" in last_payload:
                target_chart = morph_match.group(1).lower()
                if target_chart.startswith("metric_card"):
                    target_chart = "metric_cards"

                updated_payload = copy.deepcopy(last_payload)
                updated_payload["user_query"] = user_query

                rows = updated_payload.get("rows", [])
                cols = updated_payload.get("columns", [])
                numeric_cols = [c for c in cols if any(isinstance(r.get(c), (int, float)) for r in rows)] if rows else []

                is_valid = True
                reject_reason = ""
                if target_chart in ("line", "area"):
                    if len(rows) < 2:
                        is_valid = False
                        reject_reason = f"Cannot switch to {target_chart.title()} chart: requires at least 2 data points (current: {len(rows)})."
                    elif not numeric_cols:
                        is_valid = False
                        reject_reason = f"Cannot switch to {target_chart.title()} chart: no numeric value columns found in dataset."
                elif target_chart == "pie":
                    if len(rows) < 2 or len(rows) > 15:
                        is_valid = False
                        reject_reason = f"Pie charts require between 2 and 15 proportional slices (current: {len(rows)} rows)."
                    elif not numeric_cols:
                        is_valid = False
                        reject_reason = "Cannot switch to Pie chart: no numeric metrics available for slice proportions."
                elif target_chart == "bar":
                    if not rows:
                        is_valid = False
                        reject_reason = "Cannot switch to Bar chart: dataset is empty."
                    elif not numeric_cols:
                        is_valid = False
                        reject_reason = "Cannot switch to Bar chart: no numeric value columns found."

                if not is_valid:
                    yield {
                        "type": "step",
                        "step": "visualization_synthesis",
                        "status": "completed",
                        "message": f"Chart morph note: {reject_reason}"
                    }
                    updated_payload["chart_spec"]["executive_summary"] = (
                        f"Requested {target_chart.title()} chart format. {reject_reason} Retaining active layout."
                    )
                    yield {
                        "type": "complete",
                        "payload": updated_payload
                    }
                    return

                updated_payload["chart_spec"]["chart_type"] = target_chart
                if numeric_cols and not updated_payload["chart_spec"].get("y_axis_keys"):
                    updated_payload["chart_spec"]["y_axis_keys"] = numeric_cols[:3]
                    updated_payload["chart_spec"]["series_names"] = [c.replace('_', ' ').title() for c in numeric_cols[:3]]

                if isinstance(last_entry, dict) and "payload" in last_entry:
                    last_entry["payload"] = updated_payload

                yield {
                    "type": "step",
                    "step": "visualization_synthesis",
                    "status": "completed",
                    "message": f"Morphed visualization to {target_chart.upper()}."
                }
                yield {
                    "type": "complete",
                    "payload": updated_payload
                }
                return

        # Step 1: Schema Introspection
        yield {
            "type": "step",
            "step": "schema_introspection",
            "status": "in_progress",
            "message": "Introspecting database schema and active tables in DuckDB..."
        }

        schema_summary = await asyncio.to_thread(db_engine.get_schema_summary)
        table_names = list(schema_summary["tables"].keys())

        yield {
            "type": "step",
            "step": "schema_introspection",
            "status": "completed",
            "message": f"Active template '{schema_summary['active_template']}' ({len(table_names)} tables: {', '.join(table_names)}) in {schema_summary['mode']}",
            "data": {"tables": table_names, "active_template": schema_summary["active_template"]}
        }

        # Step 2: Planning & SQL Generation
        yield {
            "type": "step",
            "step": "sql_planning",
            "status": "in_progress",
            "message": "Generating DuckDB-optimized analytical SQL query..."
        }

        generated_sql = ""
        ran_heuristic = False
        history: List[Dict[str, Any]] = []
        if session_id and session_id in self.sessions:
            self.sessions.move_to_end(session_id)
            history = self.sessions[session_id]

        if self.client_initialized:
            prompt = get_sql_generation_prompt(schema_summary["tables"], user_query, history=history)
            try:
                raw_response = await self._call_gemini_async(prompt, model_name=target_model)
                generated_sql = self._extract_sql_from_response(raw_response)
                if not generated_sql:
                    generated_sql = self._generate_rule_based_sql(user_query, schema_summary)
                    ran_heuristic = True
            except Exception as e:
                logger.error(f"Gemini SQL generation error: {e}")
                generated_sql = self._generate_rule_based_sql(user_query, schema_summary)
                ran_heuristic = True
        else:
            generated_sql = self._generate_rule_based_sql(user_query, schema_summary)
            ran_heuristic = True

        yield {
            "type": "step",
            "step": "sql_planning",
            "status": "completed",
            "message": "Analytical SQL plan constructed.",
            "data": {"sql": generated_sql}
        }

        # Step 3: Execution & Self-Healing Loop
        yield {
            "type": "step",
            "step": "execution",
            "status": "in_progress",
            "message": "Executing query against DuckDB analytical engine..."
        }

        max_retries = 3
        attempt = 0
        current_sql = generated_sql
        query_result = None
        execution_error = None

        while attempt < max_retries:
            try:
                attempt += 1
                query_result = await asyncio.to_thread(db_engine.execute_query, current_sql)
                execution_error = None
                break
            except Exception as e:
                execution_error = str(e)
                logger.warning(f"DuckDB execution attempt {attempt} failed: {execution_error}")
                clean_err = sanitize_db_error(execution_error)

                yield {
                    "type": "step",
                    "step": "self_healing",
                    "status": "retry",
                    "attempt": attempt,
                    "message": f"Syntax or schema issue detected ({clean_err[:60]}...). Invoking Self-Healing Agent...",
                    "data": {"failed_sql": current_sql}
                }

                if self.client_initialized and attempt < max_retries:
                    healing_prompt = get_self_healing_prompt(
                        schema_summary["tables"],
                        current_sql,
                        clean_err,
                        user_query
                    )
                    try:
                        failed_sql_for_diff = current_sql
                        repaired_resp = await self._call_gemini_async(healing_prompt, model_name=target_model)
                        repaired_sql = self._extract_sql_from_response(repaired_resp)
                        if repaired_sql:
                            current_sql = repaired_sql
                        elif not ran_heuristic:
                            current_sql = self._generate_rule_based_sql(user_query, schema_summary)
                            ran_heuristic = True
                        else:
                            break
                        yield {
                            "type": "step",
                            "step": "self_healing",
                            "status": "repaired",
                            "message": f"Self-healing SQL repair applied (Attempt {attempt}). Re-executing...",
                            "data": {
                                "failed_sql": failed_sql_for_diff,
                                "repaired_sql": current_sql
                            }
                        }
                    except Exception as he:
                        logger.error(f"Self-healing failure: {he}")
                        if not ran_heuristic:
                            current_sql = self._generate_rule_based_sql(user_query, schema_summary)
                            ran_heuristic = True
                        else:
                            break
                else:
                    break

        if execution_error and not query_result and not ran_heuristic:
            ran_heuristic = True
            try:
                fallback_sql = self._generate_rule_based_sql(user_query, schema_summary)
                query_result = await asyncio.to_thread(db_engine.execute_query, fallback_sql)
                current_sql = fallback_sql
                execution_error = None
                yield {
                    "type": "step",
                    "step": "self_healing",
                    "status": "repaired",
                    "message": "Self-healing resolved query using standard analytical pattern.",
                    "data": {"repaired_sql": current_sql}
                }
            except Exception as final_e:
                logger.error(f"Deterministic fallback execution failed: {final_e}")
                execution_error = str(final_e)

        if execution_error and not query_result:
            clean_err = sanitize_db_error(execution_error)
            yield {
                "type": "error",
                "message": "Could not complete this analytical query. Try refining your question or selecting an industry starter prompt.",
                "details": clean_err[:150] if clean_err else "Query execution limit reached.",
                "sql": current_sql
            }
            return

        yield {
            "type": "step",
            "step": "execution",
            "status": "completed",
            "message": f"Executed in {query_result['execution_time_ms']}ms ({query_result['total_rows_returned']} rows returned)",
            "data": {
                "execution_time_ms": query_result["execution_time_ms"],
                "rows_scanned": query_result["rows_scanned"],
                "total_rows": query_result["total_rows_returned"]
            }
        }

        # Step 4: Chart Synthesis & Executive Summary
        yield {
            "type": "step",
            "step": "visualization_synthesis",
            "status": "in_progress",
            "message": "Synthesizing chart specifications and executive brief..."
        }

        chart_spec = None
        if self.client_initialized:
            vis_prompt = get_chart_and_insight_prompt(
                user_query=user_query,
                sql_query=current_sql,
                data_sample=query_result["rows"],
                total_rows=query_result["total_rows_returned"],
                execution_time_ms=query_result["execution_time_ms"]
            )
            try:
                vis_resp = await self._call_gemini_async(vis_prompt, model_name=target_model)
                raw_spec = self._extract_json_from_response(vis_resp) if vis_resp and vis_resp.strip() else {}
                if raw_spec:
                    chart_spec = ChartSpecModel.model_validate(raw_spec).model_dump()
                else:
                    logger.warning("Empty or unparseable chart spec from LLM; using heuristic fallback.")
                    chart_spec = self._generate_heuristic_chart_spec(user_query, current_sql, query_result)
            except ValidationError as ve:
                logger.warning(f"Chart spec validation failed; using heuristic fallback: {ve}")
                chart_spec = self._generate_heuristic_chart_spec(user_query, current_sql, query_result)
            except Exception as ve:
                logger.error(f"Visualization synthesis error: {ve}")
                chart_spec = self._generate_heuristic_chart_spec(user_query, current_sql, query_result)
        else:
            chart_spec = self._generate_heuristic_chart_spec(user_query, current_sql, query_result)

        yield {
            "type": "step",
            "step": "visualization_synthesis",
            "status": "completed",
            "message": f"Generated {chart_spec.get('chart_type', 'bar').upper()} visualization & executive brief."
        }

        total_pipeline_ms = round((time.perf_counter() - start_pipeline_time) * 1000, 2)

        payload = {
            "user_query": user_query,
            "sql_query": current_sql,
            "execution_time_ms": query_result["execution_time_ms"],
            "total_pipeline_latency_ms": total_pipeline_ms,
            "rows_scanned": query_result["rows_scanned"],
            "total_rows": query_result["total_rows_returned"],
            "columns": query_result["columns"],
            "rows": query_result["rows"],
            "chart_spec": chart_spec,
            "database_mode": query_result["database_mode"],
            "session_id": session_id
        }

        if session_id:
            self._record_session(session_id, {
                "query": user_query,
                "sql": current_sql,
                "summary": chart_spec.get("executive_summary", "") if isinstance(chart_spec, dict) else "",
                "payload": payload
            })

        yield {
            "type": "complete",
            "payload": payload
        }

    def _generate_rule_based_sql(self, user_query: str, schema_summary: Dict[str, Any]) -> str:
        """Adaptive fallback query generator tailored to the active template."""
        q = user_query.lower()
        tables = schema_summary.get("tables", {})

        # SaaS Template
        if "saas_subscriptions" in tables:
            if any(w in q for w in ["churn", "cancel", "drop"]):
                return "SELECT country, count(*) as churned_users FROM saas_subscriptions WHERE status = 'Churned' GROUP BY country ORDER BY churned_users DESC LIMIT 10;"
            if any(w in q for w in ["activity", "event", "session", "login"]):
                return "SELECT event_name, count(*) as total_events, round(avg(session_duration_sec), 1) as avg_duration_sec FROM customer_activity GROUP BY event_name ORDER BY total_events DESC;"
            return "SELECT plan_tier, count(*) as customer_count, round(sum(mrr), 2) as total_mrr, round(avg(mrr), 2) as avg_mrr FROM saas_subscriptions GROUP BY plan_tier ORDER BY total_mrr DESC;"

        # E-Commerce Template
        if "ecommerce_orders" in tables:
            if any(w in q for w in ["delivery", "ship", "return", "status"]):
                return "SELECT delivery_status, count(*) as order_count, round(sum(net_revenue), 2) as total_revenue FROM ecommerce_orders GROUP BY delivery_status ORDER BY order_count DESC;"
            if any(w in q for w in ["product", "stock", "inventory"]):
                return "SELECT category, count(*) as products, round(avg(retail_price), 2) as avg_price, sum(stock_level) as total_stock FROM product_inventory GROUP BY category ORDER BY total_stock DESC;"
            return "SELECT category, count(*) as orders, round(sum(net_revenue), 2) as total_revenue, round(avg(profit_margin), 3) as avg_margin FROM ecommerce_orders GROUP BY category ORDER BY total_revenue DESC;"

        # Telemetry Template
        if "api_telemetry" in tables:
            if any(w in q for w in ["p95", "percentile", "latency"]):
                return "SELECT endpoint, round(avg(latency_ms), 2) as avg_latency_ms, round(quantile_cont(latency_ms, 0.95), 2) as p95_latency_ms, count(*) as request_volume FROM api_telemetry GROUP BY endpoint ORDER BY p95_latency_ms DESC;"
            if any(w in q for w in ["error", "status", "500", "400"]):
                return "SELECT endpoint, status_code, count(*) as error_count FROM api_telemetry WHERE status_code >= 400 GROUP BY endpoint, status_code ORDER BY error_count DESC LIMIT 15;"
            return "SELECT endpoint, http_method, count(*) as total_requests, round(avg(latency_ms), 2) as avg_latency_ms FROM api_telemetry GROUP BY endpoint, http_method ORDER BY total_requests DESC;"

        # Custom / Uploaded table fallback
        first_table = list(tables.keys())[0] if tables else None
        if first_table:
            return f'SELECT * FROM "{first_table}" LIMIT 25;'
        return "SELECT 1 as ping;"

    def _generate_heuristic_chart_spec(self, user_query: str, sql: str, result: Dict[str, Any]) -> Dict[str, Any]:
        """Generates structured chart specifications and metrics heuristically."""
        cols = result.get("columns", [])
        rows = result.get("rows", [])

        x_key = cols[0] if cols else "category"
        numeric_cols = []

        if rows:
            for c in cols[1:]:
                val = rows[0].get(c)
                if isinstance(val, (int, float)):
                    numeric_cols.append(c)

        if not numeric_cols and len(cols) > 1:
            numeric_cols = [cols[1]]

        chart_type = "bar"
        if len(rows) <= 1:
            chart_type = "metric_cards"
        elif any(k in sql.lower() for k in ["date", "time", "hour", "day", "month", "timestamp"]):
            chart_type = "line"
        elif (len(rows) <= 5 and len(rows) > 1) or any(k in sql.lower() for k in ["status", "tier", "share"]):
            chart_type = "pie"

        top_entity = rows[0].get(x_key, 'N/A') if rows else 'N/A'
        summary = f"Query executed successfully over {len(rows)} data groups. Top entry by '{x_key}' is '{top_entity}'."

        metrics = []
        if numeric_cols:
            first_num = numeric_cols[0]
            val_sum = sum(r.get(first_num, 0) for r in rows if isinstance(r.get(first_num), (int, float)))
            clean_label = first_num.replace('_', ' ').title()
            if not clean_label.lower().startswith("total"):
                clean_label = f"Total {clean_label}"
            metrics.append({"label": clean_label, "value": f"{val_sum:,.2f}" if isinstance(val_sum, float) else f"{val_sum:,}", "trend": "positive"})

        scanned = result.get('rows_scanned', len(rows))
        metrics.append({"label": "Rows Scanned", "value": f"{scanned:,}", "trend": "neutral"})

        lat = result.get('execution_time_ms', 0)
        metrics.append({"label": "Execution Latency", "value": f"{lat:.1f} ms", "trend": "positive" if lat < 50 else "neutral"})

        return {
            "title": f"Distribution by {x_key.replace('_', ' ').title()}",
            "chart_type": chart_type,
            "x_axis_key": x_key,
            "y_axis_keys": numeric_cols[:3],
            "series_names": [c.replace("_", " ").title() for c in numeric_cols[:3]],
            "color_palette": ["#3b82f6", "#10b981", "#f59e0b", "#8b5cf6"],
            "executive_summary": summary,
            "key_metrics": metrics,
            "suggested_followups": [
                "Break down metrics by month over time",
                "Filter to top 5 contributors only",
                "Show percentage of total distribution"
            ]
        }


agent_orchestrator = AgentOrchestrator()
