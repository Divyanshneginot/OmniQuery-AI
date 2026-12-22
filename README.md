# OmniQuery AI

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Engine: DuckDB](https://img.shields.io/badge/Engine-DuckDB_In--Memory-FFF000?logo=duckdb&logoColor=black)](https://duckdb.org/)
[![AI: Google Gemini](https://img.shields.io/badge/AI-Google_Gemini-4285F4?logo=google)](https://aistudio.google.com/)
[![Frontend: React 19](https://img.shields.io/badge/Frontend-React_19-61DAFB?logo=react&logoColor=black)](https://react.dev/)
[![Infrastructure: Zero-Cost](https://img.shields.io/badge/Cloud_Bills-%240.00-emerald)](https://github.com/Divyanshneginot/OmniQuery-AI)

**Autonomous conversational business intelligence and real-time analytics, powered by DuckDB in-memory OLAP and Google Gemini.**

OmniQuery AI translates natural language business questions into optimized ANSI SQL, executes queries in sub-50ms directly in-process via DuckDB, automatically recovers from schema or dialect exceptions via closed-loop self-healing reflection, and streams interactive visualizations directly to a React 19 dashboard.

---

## Architecture

```
User Query (Natural Language)
          │
          ▼
FastAPI SSE Gateway (`/api/query/stream`)
          │
          ▼
Google Gemini Agent (Flash / Pro)
  ├── 1. Schema Introspection (DuckDB active tables & columns)
  ├── 2. SQL Planning (ANSI SQL dialect with aggregations & CTEs)
  ├── 3. Execution & Reflection Loop (Automatic query repair up to 3x)
  └── 4. Visualization & Executive Brief Synthesis
          │
          ▼
Embedded DuckDB OLAP Engine (In-Memory, Zero-Cost)
  ├── Multi-Domain Starter Templates (SaaS, E-Commerce, API Telemetry)
  └── Dynamic BYOD Ingestion (CSV, Parquet, JSON, Excel)
          │
          ▼
Live SSE Stream ──► React 19 Dashboard (Recharts + Tailwind CSS)
```

### Key Technical Pillars

- **100% Zero-Cost Local-First Architecture:** Operates entirely in-process using embedded DuckDB. No external database daemons, network hops, or recurring cloud data warehouse bills ($0.00/mo).
- **Multi-Industry Starter Templates:** Ready out of the box with realistic synthetic datasets:
  - **SaaS Metrics:** `saas_subscriptions` (MRR, ARR, churn, plan tiers) & `customer_activity` (event tracking, session durations).
  - **E-Commerce & Retail:** `ecommerce_orders` (order values, SKU, margin, status) & `product_inventory` (stock levels, cost, retail prices).
  - **API & Web Telemetry:** `api_telemetry` (p95 latency, error codes, endpoints, throughput).
- **Bring-Your-Own-Data (BYOD) Ingestion:** Drag-and-drop CSV, Parquet, JSON, or Excel (`.xlsx`, `.xls`) files. Tables are sanitized and immediately registered into DuckDB for natural language analysis.
- **Closed-Loop Self-Healing Reflection:** When a generated query encounters syntax or schema mismatch errors, the runner catches the database exception, diagnoses the root cause, and regenerates corrected SQL automatically (up to 3 retries).
- **Deterministic Security Perimeter:** Built-in validation guard blocks any destructive DDL/DML mutations (`DROP`, `DELETE`, `UPDATE`, `INSERT`, `TRUNCATE`, `ALTER`, `ATTACH`, `LOAD`, `COPY`).
- **Interactive Visualizations:** Dynamically synthesizes Bar, Line, Area, Pie, and Metric cards rendered with Recharts.

---

## Quick Start

### Prerequisites

- Python 3.10+
- Node.js 18+
- (Optional) Free Google Gemini API Key from [Google AI Studio](https://aistudio.google.com/)

---

### 1. Setup Backend

```bash
cd backend

# Create virtual environment
python -m venv venv
venv\Scripts\activate      # On Windows
# source venv/bin/activate # On Linux/macOS

# Install dependencies
pip install -r requirements.txt

# Configure environment
cp .env.example .env
```

Edit `backend/.env` with your Gemini API key:
```ini
GEMINI_API_KEY=your_gemini_api_key_here
GEMINI_MODEL=gemini-3.5-flash-lite
```
*(Note: If no API key is supplied, OmniQuery AI runs in heuristic query synthesis mode).*

Start the backend server:
```bash
python -m app.main
```
The API server starts at `http://localhost:8000` (interactive documentation at `/docs`).

---

### 2. Setup Frontend

In a separate terminal:
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173` in your browser.

---

## Example Inquiries

OmniQuery AI answers complex analytical questions in plain English:

#### SaaS MRR & Tier Distribution
```
"What is our total MRR and customer breakdown across plan tiers?"
```
*Generated DuckDB SQL:*
```sql
SELECT
    plan_tier,
    count(*) AS customer_count,
    round(sum(mrr), 2) AS total_mrr,
    round(avg(mrr), 2) AS avg_mrr
FROM saas_subscriptions
GROUP BY plan_tier
ORDER BY total_mrr DESC;
```

#### E-Commerce Profit Margins by Category
```
"Which product categories generate the highest net revenue and profit margins?"
```
*Generated DuckDB SQL:*
```sql
SELECT
    category,
    count(*) AS order_count,
    round(sum(net_revenue), 2) AS total_revenue,
    round(avg(profit_margin), 3) AS avg_margin
FROM ecommerce_orders
GROUP BY category
ORDER BY total_revenue DESC;
```

#### API Performance & p95 Latency Spikes
```
"Show me average latency and p95 latency by endpoint ordered by slowest."
```
*Generated DuckDB SQL:*
```sql
SELECT
    endpoint,
    round(avg(latency_ms), 2) AS avg_latency_ms,
    round(quantile_cont(latency_ms, 0.95), 2) AS p95_latency_ms,
    count(*) AS request_volume
FROM api_telemetry
GROUP BY endpoint
ORDER BY p95_latency_ms DESC;
```

---

## Running Automated Tests

### Backend Unit & Integration Tests
```bash
cd backend
python -m pytest tests/ -v
```

The test harness covers:
- `GET /api/health` — Service readiness & DuckDB mode verification
- `GET /api/schema` — Schema reflection across active template tables
- `POST /api/template/switch` — Dynamic switching between SaaS, E-Commerce, and Telemetry
- `POST /api/sql/raw` — Safe read-only execution
- Mutation & dangerous keyword rejection — Direct blocking of destructive statements (`DROP`, `DELETE`, `UPDATE`, `COPY`, `ATTACH`)
- Dynamic multi-format dataset ingestion — Stream ingestion of CSV, Parquet, JSON, and Excel
- Multi-step streaming agent pipeline with Google Gemini

### Frontend TypeScript & Production Build
```bash
cd frontend
npm run build
```

---

## Tech Stack

| Component | Technologies |
|---|---|
| **Analytical Database** | Embedded DuckDB (Zero-Cost In-Process Columnar OLAP) |
| **AI & Orchestration** | Google Gemini (3.5 Flash-Lite / 3.8 Flash / 4 Helium) (`google-genai`), Pydantic |
| **API Gateway** | FastAPI, Uvicorn, SSE Starlette, Pandas, OpenPyXL |
| **Frontend Framework** | React 19, TypeScript, Vite, Tailwind CSS |
| **Visualizations & UI** | Recharts, Lucide Icons |

---

## License

Distributed under the MIT License. See [LICENSE](LICENSE) for details.
