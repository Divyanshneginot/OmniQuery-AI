import ipaddress
import json
import logging
import os
import re
import socket
import threading
import time
import urllib.parse
from typing import Any, Dict, List, Optional, Tuple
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

LOCAL_FILE_ACCESS_PATTERN = re.compile(
    r'\b(read_csv|read_csv_auto|read_parquet|read_json|read_json_auto|read_ndjson|read_text|read_blob|scan_csv|scan_parquet)\b'
    r'|(?:\bFROM\s+\'[^\']*\')'
    r'|[a-zA-Z]:[\\\/]'
    r'|\/etc\/'
    r'|win\.ini',
    re.IGNORECASE
)

ALLOWED_VERBS = {"SELECT", "WITH", "SHOW", "DESCRIBE", "EXPLAIN", "SUMMARIZE"}

BLOCKED_IP_NETWORKS = [
    ipaddress.ip_network("127.0.0.0/8"),      # Loopback
    ipaddress.ip_network("10.0.0.0/8"),       # Private Class A
    ipaddress.ip_network("172.16.0.0/12"),    # Private Class B
    ipaddress.ip_network("192.168.0.0/16"),   # Private Class C
    ipaddress.ip_network("169.254.0.0/16"),   # Link-Local / Cloud metadata (AWS/GCP/Azure)
    ipaddress.ip_network("100.64.0.0/10"),    # Carrier-grade NAT
    ipaddress.ip_network("0.0.0.0/8"),        # This host / current network
    ipaddress.ip_network("::1/128"),          # IPv6 loopback
    ipaddress.ip_network("fe80::/10"),        # IPv6 link-local
    ipaddress.ip_network("fc00::/7"),         # IPv6 unique local (ULA)
    ipaddress.ip_network("::/128"),           # IPv6 unspecified
]


def sanitize_db_error(error: Any) -> str:
    """Mask internal database URLs, ports, and exception codes."""
    msg = re.sub(r'https?://[^\s)]+', '[Database Engine]', str(error)).strip()
    msg = re.sub(r'Code:\s*\d+\.?\s*', '', msg)
    msg = re.sub(r'DB::Exception:\s*', '', msg)
    msg = re.sub(r'Received .* exception.*server response:\s*', '', msg, flags=re.IGNORECASE).strip()
    return msg


def is_ip_blocked(ip: Any) -> bool:
    """Returns True if the IP address belongs to private, loopback, link-local, multicast, or cloud metadata ranges."""
    if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_unspecified or ip.is_reserved:
        return True
    for network in BLOCKED_IP_NETWORKS:
        if ip in network:
            return True
    return False


def is_safe_remote_url(url: str) -> bool:
    """SSRF validation helper: ensures scheme is http/https and host does not target loopback/private/metadata IP spaces."""
    try:
        parsed = urllib.parse.urlparse(url)
        scheme = parsed.scheme.lower()
        if scheme not in ("http", "https"):
            return False

        hostname = parsed.hostname
        if not hostname:
            return False

        hostname_lower = hostname.lower()
        if hostname_lower in ("localhost", "0.0.0.0", "127.0.0.1", "::1"):
            return False

        if hostname_lower.endswith(".local") or hostname_lower.endswith(".internal"):
            return False

        # Direct IP address validation
        try:
            ip = ipaddress.ip_address(hostname_lower)
            if is_ip_blocked(ip):
                return False
        except ValueError:
            pass

        # Resolve hostname via socket.getaddrinfo to validate all resolved IP addresses
        try:
            addr_info = socket.getaddrinfo(hostname, None)
            if not addr_info:
                return False
            for entry in addr_info:
                sockaddr = entry[4]
                ip_str = sockaddr[0]
                ip = ipaddress.ip_address(ip_str)
                if is_ip_blocked(ip):
                    return False
        except (socket.gaierror, ValueError):
            return False

        return True
    except Exception:
        return False


class DuckDBEngine:
    """Thread-safe embedded in-memory or persistent DuckDB analytical engine."""

    def __init__(self, db_path: str = ":memory:"):
        self.db_path = db_path
        self._lock = threading.RLock()
        self.mode = "Embedded DuckDB (Zero-Cost)" if db_path == ":memory:" else f"Persistent DuckDB ({os.path.basename(db_path)})"
        self.is_cloud_clickhouse = False
        self.available_templates = ["saas", "ecommerce", "telemetry"]
        self.active_template: str = "saas"
        self._current_template_tables: List[str] = []
        self._uploaded_tables: Dict[str, Any] = {}

        self.conn = duckdb.connect(database=self.db_path)
        try:
            self.conn.execute("INSTALL json;")
            self.conn.execute("LOAD json;")
        except Exception:
            pass
        try:
            self.conn.execute("INSTALL httpfs;")
            self.conn.execute("LOAD httpfs;")
        except Exception:
            pass

        if self.db_path == ":memory:":
            try:
                self.conn.execute("SET disabled_filesystems = 'LocalFileSystem';")
            except Exception as e:
                logger.warning(f"Could not disable LocalFileSystem on startup: {e}")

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

        if LOCAL_FILE_ACCESS_PATTERN.search(stripped_sql):
            raise ValueError(
                "Security Policy: Access to local filesystem or file-reading functions is disallowed."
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
                err_str = str(e)
                if "LocalFileSystem" in err_str or "Permission Error" in err_str:
                    raise ValueError(
                        f"Security Policy: Local filesystem access is disabled by configuration: {err_str}"
                    )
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

    def register_remote_url(self, table_name: str, url: str) -> Dict[str, Any]:
        """Validates remote URL for SSRF safety, installs httpfs, and loads remote Parquet/CSV dataset."""
        if not is_safe_remote_url(url):
            raise ValueError(f"SSRF Protection: Remote URL '{url}' is disallowed or targets a restricted host.")

        safe_table = re.sub(r'[^a-zA-Z0-9_]+', '_', table_name).strip('_').lower()
        if not safe_table or safe_table[0].isdigit():
            safe_table = f"dataset_{safe_table}"

        with self._lock:
            try:
                self.conn.execute("INSTALL httpfs;")
                self.conn.execute("LOAD httpfs;")
            except Exception as e:
                logger.warning(f"httpfs extension installation/load note: {e}")

            url_path = urllib.parse.urlparse(url).path.lower()
            escaped_url = url.replace("'", "''")
            if url_path.endswith(".parquet") or ".parquet" in url_path:
                create_sql = f'CREATE OR REPLACE TABLE "{safe_table}" AS SELECT * FROM read_parquet(\'{escaped_url}\');'
            else:
                create_sql = f'CREATE OR REPLACE TABLE "{safe_table}" AS SELECT * FROM read_csv_auto(\'{escaped_url}\');'

            self.conn.execute(create_sql)
            count = self.conn.execute(f'SELECT count(*) FROM "{safe_table}";').fetchone()[0]
            cols_df = self.conn.execute(f'DESCRIBE "{safe_table}";').df()
            columns = [str(c) for c in cols_df["column_name"]]

            self._uploaded_tables[safe_table] = url

        logger.info(f"Registered remote dataset '{safe_table}' from '{url}' with {count} rows.")
        return {
            "success": True,
            "table_name": safe_table,
            "row_count": int(count),
            "columns": columns,
        }

    def switch_storage_mode(self, db_path: str = ":memory:") -> Dict[str, Any]:
        """Safely closes existing DuckDB connection and connects to new file or memory database."""
        with self._lock:
            cleared_custom_tables = list(self._uploaded_tables.keys())
            try:
                self.conn.close()
            except Exception as e:
                logger.warning(f"Error closing previous connection: {e}")

            self.db_path = db_path
            self.conn = duckdb.connect(database=self.db_path)
            try:
                self.conn.execute("INSTALL json;")
                self.conn.execute("LOAD json;")
            except Exception:
                pass
            try:
                self.conn.execute("INSTALL httpfs;")
                self.conn.execute("LOAD httpfs;")
            except Exception:
                pass

            if db_path == ":memory:":
                try:
                    self.conn.execute("SET disabled_filesystems = 'LocalFileSystem';")
                except Exception as e:
                    logger.warning(f"Could not disable LocalFileSystem: {e}")

            if db_path == ":memory:":
                self.mode = "Embedded DuckDB (Zero-Cost)"
            else:
                self.mode = f"Persistent DuckDB ({os.path.basename(db_path)})"

            self._uploaded_tables.clear()
            self._current_template_tables.clear()

        self.load_template(self.active_template)

        warning = None
        if cleared_custom_tables:
            warning = f"Cleared {len(cleared_custom_tables)} uploaded dataset(s): {', '.join(cleared_custom_tables)}."

        logger.info(f"Switched storage mode to '{self.mode}' (path: {db_path})")
        return {
            "success": True,
            "storage_mode": "memory" if db_path == ":memory:" else "disk",
            "db_path": self.db_path,
            "mode": self.mode,
            "active_template": self.active_template,
            "warning": warning,
            "cleared_tables": cleared_custom_tables,
        }

    def reset_database(self) -> Dict[str, Any]:
        """Drops uploaded/custom tables and reloads current active template."""
        with self._lock:
            try:
                tables_res = self.conn.execute("SHOW TABLES;").fetchall()
                all_tables = [t[0] for t in tables_res]
                for tbl in all_tables:
                    if tbl not in self._current_template_tables:
                        try:
                            self.conn.unregister(tbl)
                        except Exception:
                            pass
                        try:
                            self.conn.execute(f'DROP VIEW IF EXISTS "{tbl}";')
                        except Exception:
                            pass
                        try:
                            self.conn.execute(f'DROP TABLE IF EXISTS "{tbl}";')
                        except Exception as de:
                            logger.warning(f"Failed to drop table '{tbl}': {de}")
                self._uploaded_tables.clear()
            except Exception as e:
                logger.warning(f"Error during table reset cleanup: {e}")

        res = self.load_template(self.active_template)
        logger.info(f"Database reset complete for active template '{self.active_template}'.")
        return {
            "success": True,
            "message": f"Database reset successfully. Active template: '{self.active_template}'.",
            "active_template": self.active_template,
            "tables": res.get("tables", []),
        }

    def register_batch_datasets(self, datasets: List[Tuple[str, pd.DataFrame]]) -> List[Dict[str, Any]]:
        """Registers a batch of (table_name, DataFrame) tuples into DuckDB."""
        results: List[Dict[str, Any]] = []
        for table_name, df in datasets:
            meta = self.register_uploaded_dataset(table_name, df)
            results.append(meta)
        return results

    def close(self) -> None:
        with self._lock:
            try:
                self.conn.close()
            except Exception:
                pass


db_engine = DuckDBEngine()
