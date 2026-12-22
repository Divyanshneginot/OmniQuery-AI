import http.client
import io
import ipaddress
import json
import logging
import os
import re
import socket
import ssl
import threading
import time
import urllib.parse
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import duckdb
import pandas as pd

from app.db.seed_templates import (
    generate_saas_template,
    generate_ecommerce_template,
    generate_telemetry_template,
)

logger = logging.getLogger(__name__)

DATA_DIR = Path(os.getenv("OMNIQUERY_DATA_DIR", "data")).resolve()

ALLOWED_SQL_VERBS = {"SELECT", "WITH", "SHOW", "DESCRIBE", "EXPLAIN", "SUMMARIZE"}

BLOCKED_FUNCTION_PATTERN = re.compile(
    r'\b(read_\w+|\w+_scan|glob|sniff_csv|duckdb_\w+|pragma_\w+|current_setting|getenv|http_\w+|st_read|excel_text)\s*\(',
    re.IGNORECASE,
)

_SQL_COMMENT_LINE_RE = re.compile(r'--[^\n]*')
_SQL_COMMENT_BLOCK_RE = re.compile(r'/\*.*?\*/', re.DOTALL)
_SQL_SINGLE_QUOTED_RE = re.compile(r"'(?:''|[^'])*'")

BLOCKED_IP_NETWORKS = [
    ipaddress.ip_network("127.0.0.0/8"),
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.168.0.0/16"),
    ipaddress.ip_network("169.254.0.0/16"),
    ipaddress.ip_network("100.64.0.0/10"),
    ipaddress.ip_network("0.0.0.0/8"),
    ipaddress.ip_network("::1/128"),
    ipaddress.ip_network("fe80::/10"),
    ipaddress.ip_network("fc00::/7"),
    ipaddress.ip_network("::/128"),
]


def _resolve_safe_db_path(raw: str) -> str:
    stripped = raw.strip()
    if stripped == ":memory:":
        return ":memory:"
    if not stripped or "/" in stripped or "\\" in stripped or ".." in stripped or Path(stripped).name != stripped:
        raise ValueError(f"Security Policy: Invalid database filename '{raw}'.")
    if not stripped.lower().endswith(".duckdb"):
        raise ValueError(f"Security Policy: Database filename '{raw}' must end with '.duckdb'.")
    base_dir = DATA_DIR.resolve()
    base_dir.mkdir(parents=True, exist_ok=True)
    candidate = (base_dir / stripped).resolve()
    if not candidate.is_relative_to(base_dir):
        raise ValueError(f"Security Policy: Database path '{raw}' escapes data directory.")
    return str(candidate)


def sanitize_db_error(error: Any) -> str:
    """Mask internal database URLs, ports, and exception codes."""
    msg = re.sub(r'https?://[^\s)]+', '[Database Engine]', str(error)).strip()
    msg = re.sub(r'Code:\s*\d+\.?\s*', '', msg)
    msg = re.sub(r'DB::Exception:\s*', '', msg)
    msg = re.sub(r'Received .* exception.*server response:\s*', '', msg, flags=re.IGNORECASE).strip()
    return msg


def is_ip_blocked(ip: Any) -> bool:
    """Returns True if the IP address belongs to private, loopback, link-local, multicast, or cloud metadata ranges."""
    unwrapped = getattr(ip, "ipv4_mapped", None) or ip
    if (
        not unwrapped.is_global
        or unwrapped.is_private
        or unwrapped.is_loopback
        or unwrapped.is_link_local
        or unwrapped.is_multicast
        or unwrapped.is_unspecified
        or unwrapped.is_reserved
    ):
        return True
    for network in BLOCKED_IP_NETWORKS:
        if unwrapped in network:
            return True
    return False


def _resolve_and_validate_url(url: str) -> Tuple[urllib.parse.SplitResult, str, int, str]:
    parsed = urllib.parse.urlsplit(url)
    scheme = parsed.scheme.lower()
    if scheme not in ("http", "https"):
        raise ValueError(f"SSRF Protection: Disallowed URL scheme '{scheme}'.")
    if parsed.username or parsed.password:
        raise ValueError("SSRF Protection: Embedded URL credentials are disallowed.")

    hostname = parsed.hostname
    if not hostname:
        raise ValueError("SSRF Protection: Missing hostname.")

    hostname_lower = hostname.lower()
    if hostname_lower in ("localhost", "0.0.0.0", "127.0.0.1", "::1"):
        raise ValueError("SSRF Protection: Localhost targets are disallowed.")
    if hostname_lower.endswith(".local") or hostname_lower.endswith(".internal"):
        raise ValueError("SSRF Protection: Internal domain targets are disallowed.")

    default_port = 443 if scheme == "https" else 80
    try:
        port = parsed.port if parsed.port is not None else default_port
    except ValueError:
        raise ValueError("SSRF Protection: Invalid URL port.")

    try:
        direct_ip = ipaddress.ip_address(hostname_lower)
        if is_ip_blocked(direct_ip):
            raise ValueError(f"SSRF Protection: Blocked IP address '{hostname_lower}'.")
    except ValueError as ve:
        if str(ve).startswith("SSRF Protection:"):
            raise

    try:
        addr_info = socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
    except (socket.gaierror, ValueError, OSError) as e:
        raise ValueError(f"SSRF Protection: Failed to resolve host '{hostname}': {e}")

    if not addr_info:
        raise ValueError(f"SSRF Protection: No addresses resolved for '{hostname}'.")

    pinned_ip: Optional[str] = None
    for entry in addr_info:
        ip_str = entry[4][0]
        try:
            ip = ipaddress.ip_address(ip_str)
        except ValueError:
            raise ValueError(f"SSRF Protection: Invalid resolved IP '{ip_str}'.")
        if is_ip_blocked(ip):
            raise ValueError(f"SSRF Protection: Resolved IP '{ip_str}' is restricted.")
        if pinned_ip is None:
            unwrapped = getattr(ip, "ipv4_mapped", None) or ip
            pinned_ip = str(unwrapped)

    if not pinned_ip:
        raise ValueError(f"SSRF Protection: No valid public IP resolved for '{hostname}'.")

    host_header = f"[{hostname}]" if ":" in hostname else hostname
    if port != default_port:
        host_header = f"{host_header}:{port}"

    return parsed, pinned_ip, port, host_header


def is_safe_remote_url(url: str) -> bool:
    """SSRF validation helper: ensures scheme is http/https and host does not target loopback/private/metadata IP spaces."""
    try:
        _resolve_and_validate_url(url)
        return True
    except Exception:
        return False


class _PinnedHTTPConnection(http.client.HTTPConnection):
    def __init__(self, pinned_ip: str, hostname: str, port: int, timeout: float = 15.0):
        super().__init__(host=hostname, port=port, timeout=timeout)
        self._pinned_ip = pinned_ip

    def connect(self) -> None:
        self.sock = socket.create_connection((self._pinned_ip, self.port), self.timeout)


class _PinnedHTTPSConnection(http.client.HTTPSConnection):
    def __init__(self, pinned_ip: str, hostname: str, port: int, timeout: float = 15.0):
        super().__init__(host=hostname, port=port, timeout=timeout)
        self._pinned_ip = pinned_ip
        self._sni_hostname = hostname

    def connect(self) -> None:
        raw_sock = socket.create_connection((self._pinned_ip, self.port), self.timeout)
        ctx = ssl.create_default_context()
        self.sock = ctx.wrap_socket(raw_sock, server_hostname=self._sni_hostname)


def _fetch_remote_bytes(url: str, max_bytes: int = 50 * 1024 * 1024, max_redirects: int = 3) -> bytes:
    current_url = url
    for redirect_count in range(max_redirects + 1):
        parsed, pinned_ip, port, host_header = _resolve_and_validate_url(current_url)
        hostname = parsed.hostname or ""
        path = parsed.path or "/"
        if parsed.query:
            path = f"{path}?{parsed.query}"

        conn: http.client.HTTPConnection
        if parsed.scheme.lower() == "https":
            conn = _PinnedHTTPSConnection(pinned_ip, hostname, port, timeout=15.0)
        else:
            conn = _PinnedHTTPConnection(pinned_ip, hostname, port, timeout=15.0)

        try:
            conn.request(
                "GET",
                path,
                headers={
                    "Host": host_header,
                    "User-Agent": "OmniQuery/2.0",
                    "Connection": "close",
                },
            )
            resp = conn.getresponse()

            if resp.status in (301, 302, 303, 307, 308):
                location = resp.getheader("Location")
                if not location:
                    raise ValueError("Remote server returned redirect without Location header.")
                if redirect_count >= max_redirects:
                    raise ValueError(f"Too many redirects while fetching remote dataset (max {max_redirects}).")
                current_url = urllib.parse.urljoin(current_url, location)
                continue

            if resp.status >= 400:
                raise ValueError(f"Remote dataset fetch failed with HTTP {resp.status}.")

            content_length = resp.getheader("Content-Length")
            if content_length and content_length.isdigit() and int(content_length) > max_bytes:
                raise ValueError(
                    f"Remote dataset exceeds maximum allowed size of {max_bytes // (1024 * 1024)}MB."
                )

            buf = bytearray()
            while True:
                chunk = resp.read(65536)
                if not chunk:
                    break
                buf.extend(chunk)
                if len(buf) > max_bytes:
                    raise ValueError(
                        f"Remote dataset exceeds maximum allowed size of {max_bytes // (1024 * 1024)}MB."
                    )
            return bytes(buf)
        finally:
            try:
                conn.close()
            except Exception:
                pass

    raise ValueError(f"Too many redirects while fetching remote dataset (max {max_redirects}).")


class DuckDBEngine:
    """Thread-safe embedded in-memory or persistent DuckDB analytical engine."""

    def __init__(self, db_path: Optional[str] = None):
        raw_path = db_path if db_path is not None else (os.getenv("DUCKDB_DATABASE", ":memory:").strip() or ":memory:")
        self.db_path = _resolve_safe_db_path(raw_path)
        self._lock = threading.Lock()
        is_memory = self.db_path == ":memory:"
        self.storage_mode = "memory" if is_memory else "disk"
        self.db_file = ":memory:" if is_memory else os.path.basename(self.db_path)
        self.mode = "Embedded DuckDB (Zero-Cost)" if is_memory else f"Persistent DuckDB ({self.db_file})"
        self.is_cloud_clickhouse = False
        self.available_templates = ["saas", "ecommerce", "telemetry"]
        self.active_template: str = "saas"
        self._current_template_tables: List[str] = []
        self._uploaded_tables: Dict[str, Any] = {}

        self.conn = duckdb.connect(database=self.db_path)
        self._configure_connection(self.conn, is_memory)
        self.load_template(self.active_template)

    def _configure_connection(self, conn: duckdb.DuckDBPyConnection, is_memory: bool) -> None:
        conn.execute("SET autoinstall_known_extensions = false;")
        conn.execute("SET autoload_known_extensions = false;")
        conn.execute("SET allow_community_extensions = false;")
        try:
            conn.execute("LOAD json;")
        except Exception:
            pass
        if is_memory:
            try:
                conn.execute("SET disabled_filesystems = 'LocalFileSystem';")
            except Exception as e:
                logger.warning(f"Could not disable LocalFileSystem on startup: {e}")

    def _build_template_tables(self, template_name: str) -> Tuple[str, Dict[str, pd.DataFrame]]:
        t_name = template_name.strip().lower()
        if t_name not in self.available_templates:
            raise ValueError(
                f"Unknown template '{template_name}'. Available templates: {self.available_templates}"
            )
        if t_name == "saas":
            return t_name, generate_saas_template()
        if t_name == "ecommerce":
            return t_name, generate_ecommerce_template()
        if t_name == "telemetry":
            return t_name, generate_telemetry_template()
        raise ValueError(f"Template '{template_name}' not implemented.")

    def _load_template_unlocked(self, template_name: str) -> Dict[str, Any]:
        t_name, tables = self._build_template_tables(template_name)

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

    def load_template(self, template_name: str) -> Dict[str, Any]:
        """Loads a chosen starter dataset template and registers its tables in DuckDB."""
        with self._lock:
            return self._load_template_unlocked(template_name)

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

    def execute_query(self, sql: str, limit: int = 500) -> Dict[str, Any]:
        """Validates and executes analytical SQL against DuckDB."""
        cleaned_sql = sql.strip().rstrip(";").strip()
        if not cleaned_sql:
            raise ValueError("Query cannot be empty.")

        sanitized = _SQL_COMMENT_BLOCK_RE.sub(' ', cleaned_sql)
        sanitized = _SQL_COMMENT_LINE_RE.sub(' ', sanitized)
        sanitized = _SQL_SINGLE_QUOTED_RE.sub(' ', sanitized).strip()

        if not sanitized:
            raise ValueError("Query cannot be empty.")

        first_token = sanitized.split()[0].upper()
        if first_token not in ALLOWED_SQL_VERBS:
            raise ValueError(
                f"Security Policy: Command verb '{first_token}' is disallowed. "
                f"Allowed verbs: {', '.join(sorted(ALLOWED_SQL_VERBS))}."
            )

        blocked_match = BLOCKED_FUNCTION_PATTERN.search(sanitized)
        if blocked_match:
            fn_name = blocked_match.group(1)
            raise ValueError(
                f"Security Policy: Function '{fn_name}' is disallowed. "
                f"Only read-only analytical queries against active tables are permitted."
            )

        start_time = time.perf_counter()

        with self._lock:
            try:
                stmts = self.conn.extract_statements(cleaned_sql)
            except duckdb.ParserException as pe:
                raise ValueError(f"Security Policy: Invalid SQL statement: {sanitize_db_error(pe)}")

            if len(stmts) != 1:
                raise ValueError("Security Policy: Only a single read-only SQL statement is permitted.")

            stmt_type = stmts[0].type
            if stmt_type not in (duckdb.StatementType.SELECT, duckdb.StatementType.EXPLAIN):
                raise ValueError(
                    f"Security Policy: Statement type '{stmt_type.name}' is disallowed. "
                    f"Only read-only analytical queries are permitted."
                )

            catalog_tables = {row[0].lower() for row in self.conn.execute("SHOW TABLES;").fetchall()}
            try:
                referenced_tables = self.conn.get_table_names(cleaned_sql)
            except Exception as e:
                raise ValueError(
                    f"Security Policy: Could not validate query table references: {sanitize_db_error(e)}"
                )

            for tbl in referenced_tables:
                if tbl.lower() not in catalog_tables:
                    raise ValueError(
                        f"Security Policy: Access to unknown table or external file '{tbl}' is disallowed."
                    )

            try:
                res = self.conn.execute(cleaned_sql)
                columns = [desc[0] for desc in res.description] if res.description else []
                raw_rows = res.fetchmany(limit + 1)
                truncated = len(raw_rows) > limit
                raw_rows = raw_rows[:limit]
                duration_ms = round((time.perf_counter() - start_time) * 1000, 2)

                rows = [dict(zip(columns, row)) for row in raw_rows]

                return {
                    "success": True,
                    "columns": columns,
                    "rows": rows,
                    "total_rows_returned": len(rows),
                    "truncated": truncated,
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
        """Dynamically ingests an uploaded DataFrame as a materialized table in DuckDB."""
        safe_table_name = re.sub(r'[^a-zA-Z0-9_]+', '_', table_name).strip('_').lower()
        if not safe_table_name or safe_table_name[0].isdigit():
            safe_table_name = f"dataset_{safe_table_name}"

        tmp_view = f"__upload_{uuid.uuid4().hex}"
        with self._lock:
            self.conn.register(tmp_view, df)
            try:
                self.conn.execute(f'CREATE OR REPLACE TABLE "{safe_table_name}" AS SELECT * FROM "{tmp_view}";')
            finally:
                try:
                    self.conn.unregister(tmp_view)
                except Exception:
                    pass
            self._uploaded_tables[safe_table_name] = True

        logger.info(f"Registered uploaded dataset as table '{safe_table_name}' with {len(df)} rows.")
        return {
            "table_name": safe_table_name,
            "row_count": len(df),
            "columns": list(df.columns),
        }

    def register_remote_url(self, table_name: str, url: str) -> Dict[str, Any]:
        """Validates remote URL for SSRF safety, fetches bytes safely via Python stdlib, and materializes table."""
        if not is_safe_remote_url(url):
            raise ValueError(f"SSRF Protection: Remote URL '{url}' is disallowed or targets a restricted host.")

        raw_bytes = _fetch_remote_bytes(url)
        url_path = urllib.parse.urlparse(url).path.lower()
        if url_path.endswith(".parquet") or ".parquet" in url_path:
            df = pd.read_parquet(io.BytesIO(raw_bytes))
        elif url_path.endswith(".json"):
            df = pd.read_json(io.BytesIO(raw_bytes))
        else:
            df = pd.read_csv(io.BytesIO(raw_bytes))

        meta = self.register_uploaded_dataset(table_name, df)
        logger.info(f"Registered remote dataset '{meta['table_name']}' from '{url}' with {meta['row_count']} rows.")
        return {
            "success": True,
            "table_name": meta["table_name"],
            "row_count": meta["row_count"],
            "columns": meta["columns"],
        }

    def switch_storage_mode(self, db_path: str = ":memory:") -> Dict[str, Any]:
        """Safely validates target path, closes existing DuckDB connection, and connects to new database."""
        resolved = _resolve_safe_db_path(db_path)
        is_memory = resolved == ":memory:"

        with self._lock:
            cleared_custom_tables = list(self._uploaded_tables.keys())
            try:
                self.conn.close()
            except Exception as e:
                logger.warning(f"Error closing previous connection: {e}")

            new_conn = duckdb.connect(database=resolved)
            self._configure_connection(new_conn, is_memory)

            self.conn = new_conn
            self.db_path = resolved
            self.storage_mode = "memory" if is_memory else "disk"
            self.db_file = ":memory:" if is_memory else os.path.basename(resolved)
            self.mode = "Embedded DuckDB (Zero-Cost)" if is_memory else f"Persistent DuckDB ({self.db_file})"

            self._uploaded_tables.clear()
            self._current_template_tables.clear()
            self._load_template_unlocked(self.active_template)

        warning = None
        if cleared_custom_tables:
            warning = f"Cleared {len(cleared_custom_tables)} uploaded dataset(s): {', '.join(cleared_custom_tables)}."

        logger.info(f"Switched storage mode to '{self.mode}' (path: {resolved})")
        return {
            "success": True,
            "storage_mode": self.storage_mode,
            "db_path": self.db_path,
            "db_file": self.db_file,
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

            res = self._load_template_unlocked(self.active_template)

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
