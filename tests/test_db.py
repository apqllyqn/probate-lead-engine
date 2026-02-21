"""Tests for database initialization."""

import sqlite3
import tempfile
from pathlib import Path

from probate_engine.db import get_connection, init_db


class TestDatabase:
    def test_init_creates_tables(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "test.db"
            conn = get_connection(db_path)
            init_db(conn)

            # Check all expected tables exist
            tables = conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
            table_names = {row["name"] for row in tables}

            assert "properties" in table_names
            assert "owners" in table_names
            assert "buildings" in table_names
            assert "probate_cases" in table_names
            assert "leads" in table_names
            assert "scraper_runs" in table_names
            assert "enrichment_results" in table_names

            conn.close()

    def test_init_is_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "test.db"
            conn = get_connection(db_path)
            init_db(conn)
            init_db(conn)  # Should not raise
            conn.close()

    def test_wal_mode(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "test.db"
            conn = get_connection(db_path)
            mode = conn.execute("PRAGMA journal_mode").fetchone()[0]
            assert mode == "wal"
            conn.close()
