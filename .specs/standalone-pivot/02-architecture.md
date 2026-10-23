# OmniQuery AI: Architecture & Pattern Anchoring Spec

## 1. Canonical Pattern Anchors
- **Primary Backend Anchor:** [`backend/app/api/routes.py`](file:///C:/Users/Divyansh/Desktop/Projects/omniquery-ai/backend/app/api/routes.py)
  - Canonical patterns: FastAPI router endpoints, Pydantic request models, unified SSE streaming with keep-alive, typed error handling with HTTP status codes.
- **Secondary Backend Anchor:** [`backend/app/agent/orchestrator.py`](file:///C:/Users/Divyansh/Desktop/Projects/omniquery-ai/backend/app/agent/orchestrator.py)
  - Canonical patterns: Asynchronous generator (`run_pipeline`), step-by-step UI events (`type: "step"`, `type: "result"`), Pydantic structured output models (`ChartSpecModel`, `KeyMetricModel`), self-healing SQL reflection retry loops.
- **Frontend Anchor:** [`frontend/src/App.tsx`](file:///C:/Users/Divyansh/Desktop/Projects/omniquery-ai/frontend/src/App.tsx) & [`frontend/src/types/index.ts`](file:///C:/Users/Divyansh/Desktop/Projects/omniquery-ai/frontend/src/types/index.ts)
  - Canonical patterns: Type-safe EventSource/SSE parser, responsive dashboard layout, tabbed workbench for summary, charts, raw data, and agent traces.

---

## 2. System Architecture & Module Boundaries

```
[ Frontend: React 19 + TypeScript + Vite + Tailwind CSS ]
           │
           │ HTTP REST & SSE (/api/query/stream)
           ▼
[ Backend: FastAPI Gateway ]
   ├── app.api.routes
   │       │
   │       ├── app.agent.orchestrator (Google Gemini 2.5/3 Flash)
   │       │       ├── app.agent.prompts (DuckDB SQL Generation & Reflection)
   │       │       └── app.agent.template_manager (Multi-Domain Dataset Templates)
   │       │
   │       └── app.db.duckdb_engine (In-Process Embedded High-Speed OLAP)
   │               ├── Core Tables (SaaS / E-Commerce / Telemetry / Uploads)
   │               └── Dynamic File Ingestion (CSV / Parquet / JSON / Excel)
```

### Dependency Rules:
1. `app.api.routes` depends on `app.agent.orchestrator` and `app.db.duckdb_engine`.
2. `app.agent.orchestrator` depends on `app.db.duckdb_engine` and `app.agent.prompts`.
3. `app.db.duckdb_engine` has ZERO dependencies on agent or routes (strictly in-process database layer).
4. `mcp-clickhouse` and `clickhouse-connect` packages are completely pruned.

---

## 3. Database Engine & Template Schemas (DuckDB)

### Engine: `DuckDBEngine`
- In-memory database with persistent thread-safe connection lock.
- Zero external daemons, zero network hops, zero cloud infrastructure cost.
- Native vector distance functions (`array_cosine_similarity` or normalized dot product) for semantic embeddings.

### Starter Templates:
1. **Template `saas` (Default):**
   - `saas_subscriptions` (customer_id, plan_tier, mrr, signup_date, status, country, churn_date)
   - `customer_activity` (event_id, customer_id, event_name, session_duration_sec, timestamp)
2. **Template `ecommerce`:**
   - `ecommerce_orders` (order_id, customer_id, order_date, sku, category, units, unit_price, discount, net_revenue, profit_margin, delivery_status)
   - `product_inventory` (sku, product_name, category, cost_price, retail_price, stock_level)
3. **Template `telemetry`:**
   - `api_telemetry` (request_id, timestamp, endpoint, http_method, status_code, latency_ms, user_agent, error_message)

---

## 4. API & Type Contracts

### 4.1 Health Check: `GET /api/health`
```json
{
  "status": "healthy",
  "service": "OmniQuery AI Autonomous BI",
  "database_mode": "Embedded High-Speed DuckDB",
  "gemini_active": true,
  "model": "gemini-2.5-flash",
  "active_template": "saas"
}
```

### 4.2 Schema Introspection: `GET /api/schema`
```json
{
  "mode": "Embedded DuckDB (Zero-Cost)",
  "active_template": "saas",
  "available_templates": ["saas", "ecommerce", "telemetry"],
  "tables": {
    "saas_subscriptions": {
      "row_count": 15000,
      "columns": [
        {"name": "customer_id", "type": "VARCHAR"},
        {"name": "mrr", "type": "DOUBLE"}
      ]
    }
  }
}
```

### 4.3 Template Switcher: `POST /api/template/switch`
- Request: `{"template": "ecommerce"}`
- Response: `{"success": true, "active_template": "ecommerce", "schema": { ... }}`

### 4.4 Dataset Upload: `POST /api/dataset/upload`
- Multipart form: file (CSV, Parquet, JSON, XLSX)
- Response: `{"success": true, "table_name": "q3_churn_report", "row_count": 5240, "columns": [...]}`

### 4.5 Autonomous Query Stream: `POST /api/query/stream`
- Request: `{"query": "Show MRR growth by plan tier", "session_id": "optional-uuid"}`
- SSE Events emitted in sequence:
  1. `{"type": "step", "step": "schema_introspection", "status": "completed", ...}`
  2. `{"type": "step", "step": "sql_planning", "status": "in_progress", ...}`
  3. `{"type": "step", "step": "sql_execution", "sql": "SELECT plan_tier, sum(mrr)...", ...}`
  4. (Optional reflection step if SQL error occurs)
  5. `{"type": "result", "payload": { "sql": "...", "rows": [...], "chart_spec": {...}, "executive_summary": "..." }}`
