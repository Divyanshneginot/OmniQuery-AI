# OmniQuery AI: Program Design & Vertical Slice Plan

## 1. Module Signatures & Error Taxonomies

### 1.1 DuckDB Analytical Engine (`backend/app/db/duckdb_engine.py`)
```python
class DuckDBEngine:
    def __init__(self, db_path: str = ":memory:"): ...
    def load_template(self, template_name: str) -> Dict[str, Any]: ...
    def get_schema_summary(self) -> Dict[str, Any]: ...
    def execute_query(self, sql: str) -> Dict[str, Any]: ...
    def register_uploaded_dataset(self, table_name: str, df: pd.DataFrame) -> Dict[str, Any]: ...
    def close(self) -> None: ...
```

#### Error Taxonomy:
- `TableNotFoundError`: Raised when referenced table does not exist in schema.
- `DialectSyntaxError`: Caught and surfaced to self-healing reflection loop.
- `DangerousQueryError`: Raised when SQL contains destructive keywords (`DROP`, `DELETE`, `UPDATE`, `INSERT`, `TRUNCATE`, `ALTER`).
- `FileFormatUnsupportedError`: Raised when an unparseable upload is supplied.

---

### 1.2 Multi-Domain Seed Generator (`backend/app/db/seed_templates.py`)
```python
def generate_saas_template() -> Dict[str, pd.DataFrame]: ...
def generate_ecommerce_template() -> Dict[str, pd.DataFrame]: ...
def generate_telemetry_template() -> Dict[str, pd.DataFrame]: ...
```

---

### 1.3 Agent Orchestrator & Prompts Refactor (`backend/app/agent/`)
- Remove all `mcp_clickhouse` references and imports.
- Update `backend/app/agent/prompts.py` to target DuckDB SQL dialect (standard ANSI SQL, `strftime`, `regexp_matches`, `quantile_cont`, etc.).
- Update `backend/app/agent/orchestrator.py` to route all queries strictly through `DuckDBEngine`.

---

### 1.4 API Endpoints (`backend/app/api/routes.py`)
- `GET /api/health` -> Returns DuckDB mode, active template, Gemini status.
- `GET /api/schema` -> Returns current active DuckDB schema + list of available templates.
- `POST /api/template/switch` -> Loads selected template (`saas`, `ecommerce`, `telemetry`).
- `POST /api/sql/raw` -> Executes raw SQL query via DuckDB.
- `POST /api/dataset/upload` -> Accepts CSV, Parquet, JSON, XLSX, registers in DuckDB.
- `POST /api/query/stream` -> SSE endpoint streaming reasoning steps, reflection (if needed), SQL, tabular results, and dynamic chart specs.

---

### 1.5 Frontend Modernization (`frontend/src/`)
- Replace cinema branding and hardcoded film icons with clean modern BI theme.
- Add Template Switcher pill dropdown in `TopBar.tsx` / `Sidebar.tsx`.
- Update Curated Prompts in `App.tsx` dynamically according to active template.
- Remove references to ClickHouse Cloud and replace with DuckDB In-Memory OLAP badge.

---

## 2. Deterministic Test Plan

| Test File | Target Scenario | Verification Assertion |
|---|---|---|
| `tests/test_duckdb_engine.py` | Engine initialization & template loading | Verify SaaS, E-Commerce, and Telemetry templates register with >1,000 rows each. |
| `tests/test_duckdb_engine.py` | Query execution latency & accuracy | Verify standard aggregations execute in <50ms. |
| `tests/test_duckdb_engine.py` | SQL injection / mutation rejection | Verify `DROP TABLE` or `DELETE` raises `DangerousQueryError` / HTTP 400. |
| `tests/test_duckdb_engine.py` | File upload ingestion | Verify mock CSV and Parquet DataFrames register dynamically and become queryable. |
| `tests/test_api_routes.py` | API endpoints & template switching | Verify `GET /api/health`, `GET /api/schema`, `POST /api/template/switch` return 200 OK. |
| `tests/test_api_routes.py` | SSE Stream event format | Verify `/api/query/stream` emits valid JSON events with `type: step` and `type: result`. |

---

## 3. Vertical Slice Roadmap

- **Slice 4.1: Zero-Cost DuckDB Engine & Seed Templates**
  - Implement `seed_templates.py` (SaaS, E-Commerce, Telemetry).
  - Implement `duckdb_engine.py` with zero ClickHouse deps, safety guards, and upload support.
  - Delete `app/agent/mcp_client.py` and remove `mcp-clickhouse`/`clickhouse-connect` from `requirements.txt`.
  - Write and pass `tests/test_duckdb_engine.py`.

- **Slice 4.2: Prompts & Orchestrator Refactoring**
  - Update `app/agent/prompts.py` for DuckDB ANSI SQL dialect.
  - Update `app/agent/orchestrator.py` to query DuckDB directly without MCP.
  - Update `app/api/routes.py` with `/api/template/switch` and updated health/schema contracts.
  - Write and pass `tests/test_api_routes.py`.

- **Slice 4.3: Frontend Pivot & Template Integration**
  - Update `frontend/src/types/index.ts` with template types and updated metadata.
  - Update `TopBar.tsx`, `Sidebar.tsx`, and `App.tsx` with template selector and general BI theme.
  - Verify Vite TypeScript build (`npm run build`).

- **Slice 4.4: Project Docs & Standalone Packaging**
  - Rewrite `README.md` and `.env.example` as standalone zero-cost BI platform.
  - Run full test suite end-to-end to verify 100% green ground truth.
