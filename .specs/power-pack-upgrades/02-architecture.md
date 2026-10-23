# OmniQuery AI: Power Pack Upgrades Architecture Spec

## 1. Canonical Pattern References
- Backend Engine Pattern: [`backend/app/db/duckdb_engine.py`](file:///C:/Users/Divyansh/Desktop/Projects/omniquery-ai/backend/app/db/duckdb_engine.py)
- Route Architecture Pattern: [`backend/app/api/routes.py`](file:///C:/Users/Divyansh/Desktop/Projects/omniquery-ai/backend/app/api/routes.py)
- Orchestration Pattern: [`backend/app/agent/orchestrator.py`](file:///C:/Users/Divyansh/Desktop/Projects/omniquery-ai/backend/app/agent/orchestrator.py)
- Frontend Workbench: [`frontend/src/components/ResultsWorkbench.tsx`](file:///C:/Users/Divyansh/Desktop/Projects/omniquery-ai/frontend/src/components/ResultsWorkbench.tsx)

---

## 2. Component Boundaries & Endpoints

### 2.1 Backend Engine Enhancements (`duckdb_engine.py`):
```python
class DuckDBEngine:
    # 1. Persistence Mode
    def switch_storage_mode(self, db_path: str) -> Dict[str, Any]: ...
    def reset_database(self) -> Dict[str, Any]: ...
    
    # 2. Remote URL Registration
    def register_remote_url(self, table_name: str, url: str) -> Dict[str, Any]: ...
    
    # 3. Batch Registration
    def register_batch_datasets(self, datasets: List[Tuple[str, pd.DataFrame]]) -> List[Dict[str, Any]]: ...
```

### 2.2 New & Updated API Contracts (`routes.py`):
- `POST /api/dataset/remote`
  - Body: `{"table_name": "global_temperatures", "url": "https://..."}`
  - Response: `{"success": true, "table_name": "...", "row_count": 1200, "columns": [...]}`
- `POST /api/dataset/upload-batch`
  - Multipart: `files: List[UploadFile]`
  - Response: `{"success": true, "ingested_tables": [...], "total_rows": 8500}`
- `POST /api/database/config`
  - Body: `{"storage_mode": "memory" | "disk", "file_name": "omniquery.duckdb"}`
- `POST /api/database/reset`
  - Resets active database back to clean starter templates.

### 2.3 Orchestrator Intent Disambiguation (`orchestrator.py`):
- Adds `_detect_chart_morph_intent(user_query, session_history)`:
  If user prompt matches layout change patterns (`"make this a line chart"`, `"switch to bar"`, `"show as pie"`, etc.) and a previous query result exists in active session:
  Emits immediate `morph` event updating `chart_spec` without re-executing identical SQL!

### 2.4 Frontend Dashboard Store (`frontend/src/`):
- Pinned Dashboard Grid: `DashboardGrid.tsx` component.
- LocalStorage store for pinned widgets (`omniquery_pinned_cards`).
- TopBar navigation tab: `Analysis (Workbench) | Executive Dashboard (Canvas)`.
