# OmniQuery AI: Power Pack Upgrades Product Spec

## 1. Scope & Feature Summary
This specification defines five unified capabilities for OmniQuery AI:
1. **Persistent DuckDB Storage Mode:** Option to persist embedded tables to a local database file (`omniquery.duckdb`) alongside ephemeral in-memory mode.
2. **Remote URL & S3 / Parquet Querying:** Ingest and query remote public datasets directly by URL (e.g. `https://raw.githubusercontent.com/.../data.csv` or remote `.parquet`) via DuckDB `httpfs`.
3. **Pinned Executive Dashboard (Canvas):** "Pin to Dashboard" action storing charts and summaries into an interactive grid canvas persisted in localStorage.
4. **Batch Multi-File Ingestion:** Drag-and-drop multiple files (`.csv`, `.parquet`, `.json`, `.xlsx`) simultaneously, registering multi-table schemas in a single action.
5. **Conversational Chart Morphing:** Agent detects chart layout/type directives ("change to line chart", "show as bar", "display as table") and adjusts visualization spec instantly.

---

## 2. User & System Flows

### Flow 1: Disk Persistence Configuration
1. User opens Settings Modal or passes `DUCKDB_DATABASE=omniquery.duckdb`.
2. System initializes persistent file connection with write-ahead log.
3. Uploads and tables survive server reboots. A "Reset Database" button allows clearing back to starter templates.

### Flow 2: Remote URL Ingestion (`POST /api/dataset/remote`)
1. User enters URL in "Add Remote Dataset" input (e.g., public GitHub raw CSV or Parquet URL).
2. Backend validates URL scheme (`http://` or `https://`), extracts table name, and executes DuckDB `CREATE OR REPLACE TABLE <name> AS SELECT * FROM read_csv_auto(...)` or `read_parquet(...)`.
3. Table is introspected and immediately available to the conversational agent.

### Flow 3: Batch Multi-File Ingestion (`POST /api/dataset/upload-batch`)
1. User selects 1 to 10 files in Upload Modal.
2. Endpoint parses each file, registers tables with sanitized names, and returns array of created table schemas.
3. UI updates catalog accordion with all newly ingested tables.

### Flow 4: Conversational Chart Morphing
1. User submits directive (e.g., "switch to line chart" or "make it an area chart").
2. Agent detects morphing intent; instead of regenerating SQL from scratch, it transforms the active `chart_spec.chart_type` and axis mappings if existing query results satisfy the target structure.
3. Workbench updates visualization smoothly without re-executing query.

### Flow 5: Pinned Executive Dashboard Canvas
1. User clicks "Pin to Dashboard" button on query results.
2. Card (title, chart type, config, data points, executive takeaway, timestamp) is added to Pinned Dashboard store.
3. User navigates to "Dashboard" view from top bar or sidebar to inspect unified KPI grid with reordering and removal.

---

## 3. Security & Edge Cases
- **Remote URL SSRF Protection:** Disallow private/loopback IP ranges (`localhost`, `127.0.0.1`, `10.0.0.0/8`, `192.168.0.0/16`, `169.254.169.254`). Only `http` and `https` allowed.
- **Batch Upload Caps:** Max 10 files per batch, max 200MB total payload.
- **DuckDB File Lock:** Ensure graceful file lock recovery on Windows when switching between memory and file paths.
- **Chart Morph Fallback:** If existing data cannot support requested chart type (e.g., requesting line chart over single scalar number), system explains constraint and shows metric card.
