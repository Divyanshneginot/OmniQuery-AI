# OmniQuery AI: UI/UX Modernization & Bug Elimination Program Design & Test Plan

## 1. Slices Breakdown

### Slice 1: Backend Mishap Resolution & API Completion
- Add `backend/tests/conftest.py` setting `sys.path` so `pytest tests/` runs cleanly without manual environment overrides.
- Update `backend/app/api/routes.py` with `RemoteDatasetRequest`, `DatabaseConfigRequest`, `/api/dataset/remote`, `/api/dataset/upload-batch`, `/api/database/config`, `/api/database/reset`.
- Update `backend/app/agent/orchestrator.py` with `CHART_MORPH_PATTERN` and zero-latency chart morphing.
- Add unit/integration tests in `backend/tests/test_duckdb_engine_power_pack.py` and `backend/tests/test_api_power_pack.py`.
- Run pytest ground truth check.

### Slice 2: Frontend Data Models & Dashboard Component
- Add `PinnedDashboardCard` and `ActiveView` to `frontend/src/types/index.ts`.
- Create `frontend/src/components/DashboardGrid.tsx` with responsive KPI/chart tiles, removal, drilldown, and empty state.
- Wire `localStorage` persistence (`omniquery_pinned_cards_v1`).

### Slice 3: Navigation, Workbench Pinning & Modals
- Update `TopBar.tsx` with view toggle (`Workbench` vs `Dashboard [count]`).
- Update `ResultsWorkbench.tsx` with "Pin to Dashboard" action and instant visual confirmation.
- Upgrade `UploadDatasetModal.tsx` to handle multi-file batch uploads and remote URL ingestion.
- Upgrade `SettingsModal.tsx` with storage mode selector and reset button.
- Wire view state and handlers in `App.tsx`.

### Slice 4: Verification & Headless Smoke Test
- Execute `npm run build` in `frontend/`.
- Run Playwright test script to verify full UI interaction, pinning, view switching, and chart morphing.
