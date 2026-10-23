# OmniQuery AI: UI/UX Modernization & Bug Elimination Product Spec

## 1. Objectives & Scope
This upgrade elevates OmniQuery AI from a functional prototype to a world-class, fluid Autonomous BI experience while eliminating all identified backend/frontend mishaps.

### Key Pillars:
1. **Executive Dashboard (Canvas)**:
   - Dedicated "Dashboard" view alongside "Workbench".
   - Top-level KPI cards and multi-card visual analytics grid.
   - Pinned card management: persistent storage (`localStorage`), remove, clear all, direct drill-down back into Workbench.
2. **Interactive Chart Polymorphism & Pinning**:
   - One-click morphing toolbar across Bar, Line, Area, Pie, and Ledger Table views.
   - "Pin to Dashboard" action on results with toast feedback.
3. **Multi-File Batch Ingest & Remote Dataset Modal**:
   - Modern tabbed dialog: "Batch File Upload" (multiple files, type indicators, individual remove) and "Remote URL" (Parquet/S3/HTTP).
   - Instant schema reflection and auto-query suggestions.
4. **Settings & Analytical Engine Controls**:
   - Storage mode switch between In-Memory (`:memory:`) and Persistent Disk (`omniquery.duckdb`).
   - Clean "Reset Database" action returning to starter templates.
5. **Mishap Resolution (Zero Tolerance)**:
   - Fix pytest module import error by providing `conftest.py`.
   - Complete Slice 1 & 2 backend wiring (`/api/dataset/remote`, `/api/dataset/upload-batch`, `/api/database/config`, `/api/database/reset`, zero-latency chart morphing).
   - Ensure WCAG AA contrast, explicit keyboard navigation, visible focus indicators, and mobile-friendly responsive breakpoints.
