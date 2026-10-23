# OmniQuery AI: Standalone Universal Autonomous BI & Analytics Spec

## 1. Executive Summary & Pivot Scope
- **Previous State:** Hackathon demo ("Agentic Cinema") locked to film studio metrics (box office, film reviews) and external ClickHouse Cloud.
- **Pivoted State:** Free, standalone, zero-cost, local-first Autonomous BI & Data Analyst platform powered by DuckDB and Google Gemini.
- **Target Persona:** Data analysts, product managers, engineers, and founders wanting instant conversational insights, SQL synthesis, and executive dashboards over any tabular dataset without cloud data warehouse bills.

---

## 2. Core User & System Flows

### Flow 1: Zero-Cost Initialization & Template Selection
1. System boots without requiring external database connections, cloud cluster URLs, or credit cards.
2. User selects an industry starter template on first load or from the template picker:
   - **SaaS Metrics:** `saas_subscriptions` (MRR, ARR, churn, plan tiers, signups).
   - **E-Commerce & Retail:** `ecommerce_orders` (order value, SKU, customer segment, margin, status).
   - **Web / API Telemetry:** `api_telemetry` (latency ms, HTTP codes, endpoints, error rates).
3. System loads selected template into embedded DuckDB tables in memory and introspects schemas.

### Flow 2: Bring-Your-Own-Data (BYOD) File Ingestion
1. User drops or selects CSV, Parquet, JSON, or Excel files into Upload Modal.
2. Backend parses dataset, generates sanitized table name, registers table into DuckDB engine.
3. Schema metadata immediately reflects in UI schema viewer and agent prompt context.

### Flow 3: Autonomous Natural Language Querying & Reflection Loop
1. User enters natural language business or technical question in chat input.
2. Agent inspects current active schemas in DuckDB.
3. Agent plans and emits DuckDB SQL query.
4. Engine executes query against embedded DuckDB in-process:
   - **Success:** Returns tabular rows, execution time (<50ms typical), metadata, and chart configuration.
   - **Failure / Syntax Error:** Engine triggers Self-Healing reflection loop (up to 3 retries) with error message and schema context to repair SQL.
5. Frontend renders interactive workbench:
   - Natural language executive summary narrative.
   - Tabular grid with pagination and CSV export.
   - Auto-selected dynamic chart (Bar, Line, Area, Pie, Metric Card) via Recharts.
   - Live agent reasoning trace log.

### Flow 4: Custom SQL & Raw Execution
1. User inspects or edits generated SQL directly in code block or Raw SQL console.
2. Query runs with strict safety validation (blocks destructive commands like `DROP DATABASE`, `ALTER SYSTEM`).

---

## 3. Exhaustive Edge Cases, Failure Modes & Idempotency Rules

| Failure Mode / Edge Case | Prevention & Handling Mechanism |
|---|---|
| Large file upload (>100MB) | Stream file directly to DuckDB file reader without holding full raw buffer in Python memory; set max upload cap to 250MB with user-facing validation. |
| Duplicate column names in uploaded CSV | DuckDB auto-deduplication / column name sanitization (`col_1`, `col_2`) during registration. |
| Schema collision on repeated upload | Upload route supports `overwrite=true` or automatically appends incremented table suffix (`orders_2`). |
| Incompatible SQL dialect generation | System prompt strictly enforces standard ANSI / DuckDB dialect rules; self-healing loop catches dialect discrepancies. |
| Dangerous / mutating statements | SQL parser / validator regex rejects any non-SELECT statements (`DROP`, `DELETE`, `UPDATE`, `INSERT`, `TRUNCATE`, `ALTER`). |
| Missing Gemini API key | App gracefully indicates API key status in top bar and allows Raw SQL / schema exploration even without LLM key. |
| Zero results returned by valid SQL | UI shows informative empty state ("No rows match these filters") with suggestion to loosen WHERE conditions. |

---

## 4. Explicit Out-of-Scope Boundaries
- **External ClickHouse Cloud integration:** Deprecated and completely removed per user decision to eliminate cloud infrastructure costs.
- **Multi-tenant cloud auth:** Local-first / single-tenant deployment architecture; enterprise SSO/SAML is out of scope for this pivot.
- **Direct database writeback / ETL mutations:** Read-only analytical queries exclusively. No automated writes to source datasets.
