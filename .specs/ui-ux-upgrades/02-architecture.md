# OmniQuery AI: UI/UX Modernization & Bug Elimination Architecture Spec

## 1. Canonical Pattern References
- Frontend Stage Layout: [`frontend/src/App.tsx`](file:///C:/Users/Divyansh/Desktop/Projects/omniquery-ai/frontend/src/App.tsx)
- Top Navigation: [`frontend/src/components/TopBar.tsx`](file:///C:/Users/Divyansh/Desktop/Projects/omniquery-ai/frontend/src/components/TopBar.tsx)
- Results Workbench: [`frontend/src/components/ResultsWorkbench.tsx`](file:///C:/Users/Divyansh/Desktop/Projects/omniquery-ai/frontend/src/components/ResultsWorkbench.tsx)
- Backend Engine: [`backend/app/db/duckdb_engine.py`](file:///C:/Users/Divyansh/Desktop/Projects/omniquery-ai/backend/app/db/duckdb_engine.py)

---

## 2. Component Structure

### New Component: `DashboardGrid.tsx`
- Location: `frontend/src/components/DashboardGrid.tsx`
- Props:
  - `cards: PinnedDashboardCard[]`
  - `onRemoveCard: (id: string) => void`
  - `onClearAll: () => void`
  - `onDrilldown: (query: string) => void`
  - `onSwitchToWorkbench: () => void`
- Responsive 2-column or 3-column grid rendering mini-charts (Bar, Line, Area, Pie) and KPI summary metrics.

### Enhanced Navigation: `TopBar.tsx`
- Adds Tab Switcher:
  - `Studio Workbench`
  - `Executive Canvas (Dashboard)` with badge showing count of pinned items.

### Ingestion Modal: `UploadDatasetModal.tsx`
- Tab 1: "Batch Files" (drag-and-drop multiple files, chip list of selected files with sizes, upload all at once).
- Tab 2: "Remote URL / Parquet / S3" (URL input, sanitized table name, format detection, SSRF validation feedback).

### Settings Modal: `SettingsModal.tsx`
- Engine Persistence Card:
  - In-Memory DuckDB (Ephemeral, fast, $0.00)
  - Persistent DuckDB File (`omniquery.duckdb`)
  - Reset Database button with confirmation.

### Types: `types/index.ts`
- `PinnedDashboardCard` interface.
- `ActiveView` type (`'workbench' | 'dashboard'`).
