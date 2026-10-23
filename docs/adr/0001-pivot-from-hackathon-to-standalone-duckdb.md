# ADR-0001: Pivot from Hackathon Prototype to Standalone DuckDB OLAP Engine

## Status
Accepted

## Context
OmniQuery AI was originally developed as a hackathon submission ("Agentic Cinema") targeting film studio executives and analysts, relying on ClickHouse Cloud on GCP and the `mcp-clickhouse` server protocol.

Following the conclusion of the hackathon, the project is being pivoted into a standalone, universal Autonomous Business Intelligence (BI) and Data Analyst tool.

### Constraints & Drivers:
- **Zero Ongoing Infrastructure Cost:** ClickHouse Cloud clusters incur monthly hosting charges. The standalone product must run without database fees ($0.00/mo) for local-first users.
- **Universal Applicability:** The cinema/box-office schema is replaced with multi-industry starter templates (SaaS, E-Commerce, API Telemetry) and dynamic file upload (BYOD).
- **Sub-50ms Latency:** Local execution must eliminate WAN network roundtrips to remote cloud clusters.
- **Safety Perimeter:** Free-form LLM SQL execution against analytical tables must strictly block destructive statements (`DROP`, `DELETE`, `UPDATE`, `COPY`, `ATTACH`).

## Decision
1. **Adopt DuckDB In-Memory OLAP Engine:** Replace external ClickHouse Cloud connection and `mcp-clickhouse` with embedded DuckDB (`duckdb>=1.0.0`).
2. **Thread-Safe Singleton Concurrency:** Protect the in-process DuckDB connection using a threading lock (`threading.Lock`) for concurrent FastAPI request handling.
3. **Multi-Domain Synthetic Templates:** Implement reproducible data generators in `seed_templates.py` supporting one-click switching between SaaS metrics, E-Commerce transactions, and API Telemetry.
4. **Multi-Format BYOD Ingestion:** Support immediate registration of CSV, Parquet, JSON, and Excel (`openpyxl`) files directly into DuckDB tables.
5. **Dialect Retargeting:** Retarget Gemini SQL generation and self-healing reflection prompts to DuckDB ANSI SQL (`date_trunc`, `strftime`, `quantile_cont`, `count(DISTINCT)`).

## Consequences

### Positive:
- **Zero Cloud Bills:** Local and self-hosted instances run completely free.
- **Ultra-Low Latency:** Queries execute in microseconds to <20ms in-process.
- **Zero Setup Overhead:** Developers do not need to register, configure, or provision external database accounts.
- **Broad File Support:** Native querying over CSV, Parquet, and Excel without persistent storage duplication.

### Negative / Trade-offs:
- **Distributed Scale Limits:** Embedded in-memory DuckDB operates within single-node RAM boundaries (~millions of rows rather than petabytes). For petabyte-scale distributed data, an external OLAP warehouse would still be required.
- **Persistence Model:** Changes to embedded tables are ephemeral across process restarts unless backed by a local `.duckdb` file.
