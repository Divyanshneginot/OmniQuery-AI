# OmniQuery AI: Power Pack Upgrades Program Design & Vertical Slices

## 1. Vertical Slice Breakdown

### Slice 1: Backend DuckDB Engine Power Pack
- Add `register_remote_url(table_name, url)` with SSRF safety checks.
- Add `switch_storage_mode(db_path)` and `reset_database()`.
- Add `register_batch_datasets(datasets)`.
- Unit tests in `backend/tests/test_duckdb_engine_power_pack.py`.

### Slice 2: API Endpoints & Agent Chart Morphing
- Implement `POST /api/dataset/remote`.
- Implement `POST /api/dataset/upload-batch`.
- Implement `POST /api/database/config` and `POST /api/database/reset`.
- Implement `_detect_chart_morph_intent` in `orchestrator.py`.
- Integration tests in `backend/tests/test_api_power_pack.py`.

### Slice 3: Frontend Pinned Dashboard & Multi-Upload UI
- Implement `DashboardGrid.tsx` with responsive grid of pinned KPI cards and chart widgets.
- Add "Pin to Canvas" button with feedback in `ResultsWorkbench.tsx`.
- Enhance `UploadDatasetModal.tsx` to support multiple file selection + Remote URL tab.
- Add View Switcher (`Workbench` / `Dashboard`) in `TopBar.tsx`.
- Build verification via `npm run build`.

---

## 2. Deterministic Test Plan

| Test File | Scenario | Assertion |
|---|---|---|
| `test_duckdb_engine_power_pack.py` | Remote CSV URL ingestion | Verify valid remote CSV URL registers into DuckDB and is queryable. |
| `test_duckdb_engine_power_pack.py` | SSRF blocking | Verify `localhost` or private IP URLs raise `ValueError("SSRF Protection")`. |
| `test_duckdb_engine_power_pack.py` | Disk persistence mode switch | Verify switching from `:memory:` to `test_persist.duckdb` creates database file and unloads cleanly. |
| `test_duckdb_engine_power_pack.py` | Batch DataFrame ingestion | Verify passing 3 DataFrames registers all 3 tables with correct row counts. |
| `test_api_power_pack.py` | `/api/dataset/upload-batch` | Verify uploading 2 CSV files returns 200 OK with both table names. |
| `test_api_power_pack.py` | Agent chart morph | Verify asking "change to pie chart" morphs `chart_type` to "pie" on session results. |
