# Changelog

All notable changes to OmniQuery AI will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [2.0.1] - 2026-10-28

### Security
- **DuckDB Filesystem Lockdown:** Enforced `disabled_filesystems = 'LocalFileSystem'` on startup and regex guards preventing unauthorized local host file reads (`read_csv`, `read_parquet`, `win.ini`, `/etc/passwd`).
- **Comprehensive SSRF Perimeter:** Enhanced `is_safe_remote_url` with multi-IP `socket.getaddrinfo` resolution blocking private CIDRs, loopbacks, link-local, carrier-grade NAT, and cloud metadata endpoints (`169.254.169.254`, `[::1]`).
- **Upload Payload Limits:** Implemented strict file size constraints enforcing HTTP 413 for uploads > 50MB and batch uploads > 200MB.

### Stability & Performance
- **Event Loop Starvation Elimination:** Wrapped all synchronous DuckDB analytical calls with `asyncio.to_thread` to maintain fluid SSE streaming and event loop responsiveness.
- **LocalStorage Quota Protection:** Capped cached pinned card rows (50 records maximum) and bounded card collections (max 20 cards) with unhandled `QuotaExceededError` detection.
- **Storage Switch Data Guard:** Provided clear notices and state tracking when toggling between in-memory and persistent disk DuckDB instances.

### UX & Interface Resilience
- **Template-Aware Dashboard Pins:** Tagged pinned canvas cards with originating template ID; disabled drilldown and added warning badges when active schema does not match card dataset.
- **Intelligent Chart Morph Validation:** Added dimensional validation ensuring requested chart types (line, area, pie, bar) match dataset shape before morphing.
- **React Error Boundaries:** Wrapped Executive Dashboard Canvas and Results Workbench in resilient `<ErrorBoundary>` wrappers.
- **Background Health Polling Hygiene:** Paused health status polling when the browser tab is hidden/inactive.

---

## [2.0.0] - 2026-10-23

### Added
- **Embedded DuckDB OLAP Engine:** Thread-safe, in-process columnar database with sub-50ms query execution and zero cloud infrastructure costs ($0.00/mo).
- **Multi-Industry Starter Templates:** One-click dynamic switching across SaaS Metrics (`saas_subscriptions`, `customer_activity`), E-Commerce Orders (`ecommerce_orders`, `product_inventory`), and API Telemetry (`api_telemetry`).
- **Bring-Your-Own-Data (BYOD) Ingestion:** Drag-and-drop ingestion supporting CSV, Parquet, JSON, and Excel (`.xlsx`, `.xls` via `openpyxl`).
- **Deterministic SQL Security Perimeter:** Regex guard blocking 12 dangerous/mutating SQL commands (`DROP`, `DELETE`, `UPDATE`, `INSERT`, `TRUNCATE`, `ALTER`, `ATTACH`, `DETACH`, `INSTALL`, `LOAD`, `PRAGMA`, `COPY`).
- **DuckDB Dialect Reflection:** Self-healing SQL repair prompt tailored for DuckDB ANSI SQL functions (`date_trunc`, `strftime`, `quantile_cont`, `count(DISTINCT)`).
- **Architecture Decision Record:** ADR-0001 documenting pivot from hackathon prototype to standalone DuckDB.

### Changed
- **Universal BI Branding:** Cleaned out hackathon cinema/entertainment references and replaced with universal autonomous BI terminology.
- **Frontend Modernization:** Updated React 19 / Tailwind interface with starter template selector, dynamic curated benchmarks, and DuckDB OLAP engine status.
- **Test Harness:** Comprehensive 21-test automated suite covering engine lifecycle, template switching, API routes, security blocking, and streaming pipelines.

### Removed
- **ClickHouse Cloud Dependencies:** Completely excised `clickhouse-connect` and `mcp-clickhouse` packages.
- **Dead Hackathon Assets:** Removed `seed_data.py` (synthetic film records), `mcp_client.py`, and legacy cloud configuration variables.

---

## [1.0.0] - 2026-03-01

### Added
- Initial hackathon prototype ("Agentic Cinema") with ClickHouse Cloud on GCP and Google Agent Development Kit (ADK).
