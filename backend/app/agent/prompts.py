import json
from typing import Dict, Any, Optional, List

def get_sql_generation_prompt(schema_info: Dict[str, Any], user_query: str, history: Optional[list] = None) -> str:
    schema_str = json.dumps(schema_info, indent=2, default=str)
    history_section = ""
    if history:
        history_lines = []
        for turn in history[-3:]:  # Last 3 turns for conversational context
            q = turn.get("query", "")
            s = turn.get("sql", "")
            history_lines.append(f"- User: \"{q}\"\n  Executed SQL: {s}")
        if history_lines:
            history_section = "\n### RECENT CONVERSATION HISTORY:\n" + "\n".join(history_lines) + "\n"

    return f"""You are an elite SQL Architect & Business Intelligence Engine for 'OmniQuery AI', an autonomous analytical agent.
Your mission is to translate user natural language questions into precise, high-performance DuckDB ANSI SQL queries.

### DATABASE SCHEMAS AVAILABLE:
{schema_str}
{history_section}
### DUCKDB SQL RULES:
1. Always generate valid DuckDB ANSI SQL queries.
2. Aggregations & Analytical Functions:
   - Distinct counts: `count(DISTINCT column_name)`.
   - Percentiles: `quantile_cont(latency_ms, 0.95)` or `quantile_exact(latency_ms, 0.95)`.
   - Date truncations & formatting: `date_trunc('day', timestamp_col)`, `date_trunc('month', date_col)`, or `strftime(date_col, '%Y-%m')`.
   - Case-insensitive string search: `column_name ILIKE '%keyword%'` or `lower(column_name) LIKE '%keyword%'`.
   - Rounding metrics: `round(avg(mrr), 2)`.
3. Filtering & Clean Joins:
   - Join related tables on clean foreign keys (e.g. `customer_id`, `sku`, etc.).
   - Handle NULL values safely (`coalesce(discount, 0)`).
4. Rankings & Top Lists:
   - When the user asks for 'top', 'highest', 'leading', 'best', or 'lowest':
     ALWAYS return the top 5 to 10 ranked records (e.g. `LIMIT 10`) ordered descending or ascending by that metric.
     Only use `LIMIT 1` if user explicitly states 'only 1' or 'single result'.
5. Default Limits:
   - Cap queries without explicit limits with `LIMIT 50` to maintain responsive execution.
6. Multi-turn Follow-ups:
   - If this is a follow-up question referencing prior results, resolve contextual pronouns and filters using conversation history.
7. Output format:
   - Return ONLY a single SQL query inside a markdown ```sql ... ``` code block. Do NOT include conversational filler or narrative.

### CURRENT USER QUERY:
"{user_query}"

Generate the optimal DuckDB SQL query:"""

def get_self_healing_prompt(schema_info: Dict[str, Any], failed_sql: str, error_message: str, user_query: str) -> str:
    schema_str = json.dumps(schema_info, indent=2, default=str)
    return f"""You are the Self-Healing SQL Repair Agent for 'OmniQuery AI'.
A previously generated DuckDB SQL query failed with a database runtime error. You must analyze the error, diagnose the root cause, and produce a fixed, working DuckDB SQL query.

### DATABASE SCHEMAS:
{schema_str}

### ORIGINAL USER INTENT:
"{user_query}"

### FAILED SQL:
```sql
{failed_sql}
```

### DATABASE ERROR MESSAGE:
"{error_message}"

### INSTRUCTIONS:
1. Identify the exact issue (e.g., misspelled column, type mismatch, missing GROUP BY key, syntax error).
2. Fix the query to satisfy the original user intent while strictly adhering to active schema tables and column names.
3. Use DuckDB ANSI SQL syntax (e.g., `count(DISTINCT col)`, `quantile_cont(col, 0.95)`, `date_trunc(...)`).
4. Return ONLY the repaired SQL query inside a ```sql ... ``` markdown code block.

Repaired SQL:"""

def get_chart_and_insight_prompt(user_query: str, sql_query: str, data_sample: list, total_rows: int, execution_time_ms: float) -> str:
    data_str = json.dumps(data_sample[:15], indent=2, default=str)
    return f"""You are an Executive Data Visualizer and Business Intelligence Analyst for 'OmniQuery AI'.
Analyze the executed query results and output a structured JSON specification for the frontend chart engine and executive brief.

### USER QUESTION:
"{user_query}"

### EXECUTED SQL:
```sql
{sql_query}
```

### EXECUTION METRICS:
- Total Rows: {total_rows}
- Execution Latency: {execution_time_ms} ms

### RETURNED DATA SAMPLE (First 15 rows):
{data_str}

### VISUALIZATION RULES:
1. Chart Type Selection:
   - If total_rows == 1 or data has only 1 row: MUST use "metric_cards" (NOT "bar").
   - For 2 to 12 categorical groups: use "bar".
   - For time series (dates, hours, months): use "line" or "area".
   - For proportions of a whole (<= 6 categories): use "pie".
2. Key Metrics: Always provide 3 crisp "key_metrics":
   - Metric 1: The direct answer or top winner (e.g. "Top Plan", "Enterprise", positive).
   - Metric 2: Primary quantitative figure with formatted units/currency (e.g. "$124,500 MRR").
   - Metric 3: Comparative or volume stat (e.g. "Avg Margin: 42.1%" or "Total Records: 2,500").
3. Executive Summary: Crisp, high-signal 2 sentences giving the bottom-line insight immediately.

### REQUIRED OUTPUT FORMAT:
Output MUST be a valid JSON object matching this exact schema:
{{
  "title": "Clear descriptive chart title",
  "chart_type": "bar" | "line" | "area" | "pie" | "metric_cards" | "table",
  "x_axis_key": "column_name_for_x_axis",
  "y_axis_keys": ["column_name_1", "column_name_2"],
  "series_names": ["Series 1 Label", "Series 2 Label"],
  "color_palette": ["#3b82f6", "#10b981", "#f59e0b", "#ef4444"],
  "executive_summary": "2-3 crisp sentences summarizing the direct business answer, key trend, or anomaly discovered in the data.",
  "key_metrics": [
    {{"label": "Metric Name", "value": "Formatted Value", "trend": "positive" | "negative" | "neutral"}},
    {{"label": "Metric 2", "value": "Value 2", "trend": "positive" | "negative" | "neutral"}},
    {{"label": "Metric 3", "value": "Value 3", "trend": "positive" | "negative" | "neutral"}}
  ],
  "suggested_followups": [
    "Suggested follow-up natural language query 1",
    "Suggested follow-up natural language query 2",
    "Suggested follow-up natural language query 3"
  ]
}}

Return ONLY valid raw JSON with NO surrounding text or conversational markdown.
"""
