# Changelog

All notable changes to OmniQuery AI will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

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
