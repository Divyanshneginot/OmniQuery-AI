import pytest
import socket
from unittest.mock import patch
from app.db.duckdb_engine import DuckDBEngine, is_safe_remote_url, db_engine


def test_duckdb_filesystem_lockdown_blocks_local_files():
    """Verify DuckDB blocks local filesystem access via SQL queries."""
    unauthorized_queries = [
        "SELECT * FROM read_csv('C:/Windows/win.ini');",
        "SELECT * FROM read_csv('/etc/passwd');",
        "SELECT * FROM read_parquet('secret.parquet');",
        "SELECT * FROM read_json('/etc/shadow');",
        "SELECT * FROM 'C:/Windows/win.ini';",
        "SELECT * FROM '/etc/passwd';",
        "SELECT * FROM read_text('/etc/hosts');",
    ]

    for sql in unauthorized_queries:
        with pytest.raises(ValueError, match="Security Policy"):
            db_engine.execute_query(sql)


def test_duckdb_disabled_filesystems_at_engine_level():
    """Verify engine-level LocalFileSystem disabling prevents direct file access."""
    test_engine = DuckDBEngine(":memory:")
    try:
        with pytest.raises(Exception):
            test_engine.conn.execute("SELECT * FROM read_csv('C:/Windows/win.ini');")
    finally:
        test_engine.close()


def test_ssrf_blocking_ip_ranges():
    """Verify is_safe_remote_url blocks all private, loopback, link-local, carrier-grade NAT, and cloud metadata ranges."""
    blocked_urls = [
        # Loopback IPv4
        "http://127.0.0.1:8000/data.csv",
        "http://127.0.0.2/test.csv",
        "http://localhost:3000/users.csv",
        # Unspecified / 0.0.0.0/8
        "http://0.0.0.0:8000/data.csv",
        "http://0.0.0.1/data.csv",
        # Private Class A (10.0.0.0/8)
        "http://10.0.0.1/data.csv",
        "http://10.254.1.1/data.csv",
        # Private Class B (172.16.0.0/12)
        "http://172.16.0.1/data.csv",
        "http://172.31.255.255/data.csv",
        # Private Class C (192.168.0.0/16)
        "http://192.168.0.1/data.csv",
        "http://192.168.1.100/data.csv",
        # Link-local / Cloud metadata (169.254.0.0/16)
        "http://169.254.169.254/latest/meta-data",
        "http://169.254.1.1/internal.csv",
        # Carrier-grade NAT (100.64.0.0/10)
        "http://100.64.0.1/data.csv",
        "http://100.127.255.255/data.csv",
        # IPv6 Loopback (::1)
        "http://[::1]:8080/data.csv",
        # IPv6 Link-Local (fe80::/10)
        "http://[fe80::1]/data.csv",
        # IPv6 Unique Local (fc00::/7)
        "http://[fc00::1]/data.csv",
        "http://[fd12:3456:789a::1]/data.csv",
        # Disallowed schemes
        "file:///C:/Windows/win.ini",
        "file:///etc/passwd",
        "ftp://example.com/data.csv",
        "gopher://127.0.0.1:70/",
    ]

    for url in blocked_urls:
        assert not is_safe_remote_url(url), f"Expected URL to be blocked: {url}"


def test_ssrf_dns_resolution_blocking():
    """Verify is_safe_remote_url resolves hostnames via getaddrinfo and blocks private target IPs."""
    fake_internal_addr = [(socket.AF_INET, socket.SOCK_STREAM, 6, '', ('127.0.0.1', 0))]
    with patch("socket.getaddrinfo", return_value=fake_internal_addr):
        assert not is_safe_remote_url("http://rebinding.malicious.com/data.csv")

    fake_metadata_addr = [(socket.AF_INET, socket.SOCK_STREAM, 6, '', ('169.254.169.254', 0))]
    with patch("socket.getaddrinfo", return_value=fake_metadata_addr):
        assert not is_safe_remote_url("http://custom-metadata-proxy.com/meta")


def test_safe_remote_urls_allowed():
    """Verify safe public URLs with http/https schemes and public IPs are accepted."""
    assert is_safe_remote_url("https://raw.githubusercontent.com/datasets/covid-19/master/data.csv")
    assert is_safe_remote_url("http://example.com/public_dataset.parquet")

    fake_public_addr = [(socket.AF_INET, socket.SOCK_STREAM, 6, '', ('93.184.215.14', 0))]
    with patch("socket.getaddrinfo", return_value=fake_public_addr):
        assert is_safe_remote_url("https://public-cdn.example.org/analytics.parquet")


def test_sql_sandbox_allows_string_literals_ctes_and_read_commands():
    db_engine.load_template("saas")
    allowed_queries = [
        "SELECT count(*) as cnt FROM saas_subscriptions WHERE status = 'UPDATED';",
        "WITH cte AS (SELECT plan_tier, mrr FROM saas_subscriptions) SELECT plan_tier, sum(mrr) FROM cte GROUP BY plan_tier;",
        "SHOW TABLES;",
        "DESCRIBE saas_subscriptions;",
        "SUMMARIZE saas_subscriptions;",
        "EXPLAIN SELECT count(*) FROM saas_subscriptions;",
    ]
    for sql in allowed_queries:
        res = db_engine.execute_query(sql)
        assert res["success"] is True


def test_sql_sandbox_blocks_chaining_quoted_paths_and_functions():
    db_engine.load_template("saas")
    blocked_queries = [
        "SELECT 1; DROP TABLE saas_subscriptions;",
        "SELECT * FROM 'secret.csv';",
        'SELECT * FROM "secret.csv";',
        "SELECT * FROM glob('*');",
        "SELECT * FROM read_csv('a.csv');",
        "SELECT * FROM duckdb_settings();",
        "COPY saas_subscriptions TO 'x.csv';",
        "PRAGMA version;",
    ]
    for sql in blocked_queries:
        with pytest.raises(ValueError, match="Security Policy"):
            db_engine.execute_query(sql)


def test_bounded_fetch_truncates_at_limit():
    import pandas as pd
    df = pd.DataFrame({"n": list(range(600))})
    db_engine.register_uploaded_dataset("big_bound_tbl", df)
    res = db_engine.execute_query("SELECT n FROM big_bound_tbl;")
    assert res["success"] is True
    assert len(res["rows"]) == 500
    assert res["total_rows_returned"] == 500
    assert res["truncated"] is True


def test_path_traversal_and_symlink_escape_rejected(tmp_path, monkeypatch):
    import app.db.duckdb_engine as engine_mod
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    outside = tmp_path / "outside.duckdb"
    outside.write_bytes(b"")
    monkeypatch.setattr(engine_mod, "DATA_DIR", data_dir.resolve())

    bad_paths = [
        "../escape.duckdb",
        str(outside),
        "sub/dir.duckdb",
        "not_a_db.txt",
        "",
    ]
    for bad in bad_paths:
        with pytest.raises(ValueError, match="Security Policy"):
            engine_mod._resolve_safe_db_path(bad)

    link_path = data_dir / "link.duckdb"
    try:
        link_path.symlink_to(outside)
    except OSError:
        pytest.skip("Symlink creation requires elevated privileges on Windows")
    with pytest.raises(ValueError, match="Security Policy"):
        engine_mod._resolve_safe_db_path("link.duckdb")


def test_duckdb_database_env_var_and_disk_upload_persistence(tmp_path, monkeypatch):
    import pandas as pd
    import app.db.duckdb_engine as engine_mod
    monkeypatch.setattr(engine_mod, "DATA_DIR", tmp_path.resolve())
    monkeypatch.setenv("DUCKDB_DATABASE", "env_persist.duckdb")

    eng1 = DuckDBEngine()
    try:
        assert eng1.storage_mode == "disk"
        assert eng1.db_file == "env_persist.duckdb"
        df = pd.DataFrame({"k": ["a", "b"], "v": [10, 25]})
        eng1.register_uploaded_dataset("persisted_sales", df)
    finally:
        eng1.close()

    eng2 = DuckDBEngine()
    try:
        res = eng2.execute_query("SELECT sum(v) as total FROM persisted_sales;")
        assert res["rows"][0]["total"] == 35
    finally:
        eng2.close()


def test_ssrf_ipv4_mapped_and_redirect_blocked():
    import app.db.duckdb_engine as engine_mod

    for mapped in ("::ffff:127.0.0.1", "::ffff:169.254.169.254"):
        fake_addr = [(socket.AF_INET6, socket.SOCK_STREAM, 6, "", (mapped, 0, 0, 0))]
        with patch("socket.getaddrinfo", return_value=fake_addr):
            assert not is_safe_remote_url("http://mapped.malicious.example/data.csv")

    class _RedirectResp:
        status = 302
        def getheader(self, name, default=None):
            return "http://169.254.169.254/latest/meta-data/" if name.lower() == "location" else default
        def read(self, n=-1):
            return b""

    class _FakeConn:
        def __init__(self, *args, **kwargs):
            pass
        def request(self, *args, **kwargs):
            pass
        def getresponse(self):
            return _RedirectResp()
        def close(self):
            pass

    def fake_getaddr(host, port, *args, **kwargs):
        if host == "public.example.com":
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.215.14", port or 80))]
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("169.254.169.254", port or 80))]

    with patch("socket.getaddrinfo", side_effect=fake_getaddr), patch.object(engine_mod, "_PinnedHTTPConnection", _FakeConn):
        with pytest.raises(ValueError, match="SSRF Protection"):
            engine_mod._fetch_remote_bytes("http://public.example.com/start.csv")
