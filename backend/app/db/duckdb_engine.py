import json
import logging
import re
import threading
import time
from typing import Any, Dict, List, Optional
import duckdb
import pandas as pd

from app.db.seed_templates import (
    generate_saas_template,
    generate_ecommerce_template,
    generate_telemetry_template,
)

logger = logging.getLogger(__name__)

DANGEROUS_SQL_PATTERN = re.compile(
    r'\b(DROP|DELETE|UPDATE|INSERT|TRUNCATE|ALTER|ATTACH|DETACH|INSTALL|LOAD|PRAGMA|COPY)\b',
    re.IGNORECASE
)

ALLOWED_VERBS = {"SELECT", "WITH", "SHOW", "DESCRIBE", "EXPLAIN", "SUMMARIZE"}


def sanitize_db_error(error: Any) -> str:
    """Mask internal database URLs, ports, and exception codes."""
    msg = re.sub(r'https?://[^\s)]+', '[Database Engine]', str(error)).strip()
    msg = re.sub(r'Code:\s*\d+\.?\s*', '', msg)
    msg = re.sub(r'DB::Exception:\s*', '', msg)
    msg = re.sub(r'Received .* exception.*server response:\s*', '', msg, flags=re.IGNORECASE).strip()
    return msg


class DuckDBEngine:
    """Thread-safe embedded in-memory DuckDB analytical engine with multi-domain template support."""

    def __init__(self, db_path: str = ":memory:"):
        self.db_path = db_path
        self._lock = threading.Lock()
        self.mode = "Embedded DuckDB (Zero-Cost)"
        self.is_cloud_clickhouse = False
        self.available_templates = ["saas", "ecommerce", "telemetry"]
        self.active_template: str = "saas"
        self._current_template_tables: List[str] = []
        self._uploaded_tables: Dict[str, pd.DataFrame] = {}

        self.conn = duckdb.connect(database=self.db_path)
        try:
            self.conn.execute("INSTALL json;")
            self.conn.execute("LOAD json;")
        except Exception:
            pass

        self.load_template(self.active_template)

    def load_template(self, template_name: str) -> Dict[str, Any]:
        """Loads a chosen starter dataset template and registers its tables in DuckDB."""
        t_name = template_name.strip().lower()
        if t_name not in self.available_templates:
            raise ValueError(
                f"Unknown template '{template_name}'. Available templates: {self.available_templates}"
            )

        if t_name == "saas":
            tables = generate_saas_template()
        elif t_name == "ecommerce":
            tables = generate_ecommerce_template()
        elif t_name == "telemetry":
            tables = generate_telemetry_template()
        else:
            raise ValueError(f"Template '{template_name}' not implemented.")

        with self._lock:
            for old_tbl in self._current_template_tables:
                try:
                    self.conn.unregister(old_tbl)
                except Exception:
                    pass
            self._current_template_tables = []

            for tbl_name, df in tables.items():
                self.conn.register(tbl_name, df)
                self._current_template_tables.append(tbl_name)

            self.active_template = t_name

        logger.info(f"Loaded template '{t_name}' with tables: {list(tables.keys())}")
        return {
            "success": True,
            "active_template": self.active_template,
            "tables": list(tables.keys()),
        }

    def get_schema_summary(self) -> Dict[str, Any]:
        """Returns schemas and column metadata for all active tables in DuckDB."""
        tables_info: Dict[str, Any] = {}

        with self._lock:
            tables_res = self.conn.execute("SHOW TABLES;").fetchall()
            table_names = [t[0] for t in tables_res]

            for table in table_names:
                try:
                    cols_df = self.conn.execute(f'DESCRIBE "{table}";').df()
                    count = self.conn.execute(f'SELECT count(*) FROM "{table}";').fetchone()[0]
                    sample_df = self.conn.execute(f'SELECT * FROM "{table}" LIMIT 3;').df()

                    cols = [
                        {"name": row["column_name"], "type": str(row["column_type"])}
                        for _, row in cols_df.iterrows()
                    ]
                    sample_rows = json.loads(
                        sample_df.to_json(orient="records", date_format="iso")
                    )

                    tables_info[table] = {
                        "columns": cols,
                        "row_count": int(count),
                        "sample_rows": sample_rows,
                    }
                except Exception as e:
                    logger.warning(f"Failed to inspect DuckDB table {table}: {e}")

        return {
            "mode": self.mode,
            "active_template": self.active_template,
            "available_templates": self.available_templates,
            "tables": tables_info,
        }

    def execute_query(self, sql: str) -> Dict[str, Any]:
        """Validates and executes analytical SQL against DuckDB."""
        cleaned_sql = sql.strip().rstrip(";")

        stripped_sql = re.sub(r'/\*.*?\*/', '', cleaned_sql, flags=re.DOTALL)
        stripped_sql = re.sub(r'--.*$', '', stripped_sql, flags=re.MULTILINE).strip()

        if not stripped_sql:
            raise ValueError("Query cannot be empty.")

        dangerous_match = DANGEROUS_SQL_PATTERN.search(stripped_sql)
        if dangerous_match:
            keyword = dangerous_match.group(0).upper()
            raise ValueError(
                f"Security Policy: Mutating or restricted command '{keyword}' is disallowed. "
                f"Only read-only analytical queries are permitted."
            )

        first_token = stripped_sql.split()[0].upper()
        if first_token not in ALLOWED_VERBS:
            raise ValueError(
                f"Security Policy: Command verb '{first_token}' is disallowed. "
                f"Allowed verbs: {', '.join(sorted(ALLOWED_VERBS))}."
            )

        start_time = time.perf_counter()

        with self._lock:
            try:
                res = self.conn.execute(cleaned_sql)
                columns = [desc[0] for desc in res.description] if res.description else []
                raw_rows = res.fetchall()
                duration_ms = round((time.perf_counter() - start_time) * 1000, 2)

                rows = [dict(zip(columns, row)) for row in raw_rows]

                return {
                    "success": True,
                    "columns": columns,
                    "rows": rows[:500],
                    "total_rows_returned": len(rows),
                    "execution_time_ms": duration_ms,
                    "rows_scanned": len(rows),
                    "database_mode": self.mode,
                }
            except Exception as e:
                logger.error(f"DuckDB query execution error: {e}")
                raise e

    def register_uploaded_dataset(self, table_name: str, df: pd.DataFrame) -> Dict[str, Any]:
        """Dynamically ingests an uploaded DataFrame into the DuckDB database."""
        safe_table_name = re.sub(r'[^a-zA-Z0-9_]+', '_', table_name).strip('_').lower()
        if not safe_table_name or safe_table_name[0].isdigit():
            safe_table_name = f"dataset_{safe_table_name}"

        with self._lock:
            self._uploaded_tables[safe_table_name] = df
            self.conn.register(safe_table_name, df)

        logger.info(f"Registered uploaded dataset as table '{safe_table_name}' with {len(df)} rows.")
        return {
            "table_name": safe_table_name,
            "row_count": len(df),
            "columns": list(df.columns),
        }

    def close(self) -> None:
        with self._lock:
            try:
                self.conn.close()
            except Exception:
                pass


db_engine = DuckDBEngine()
