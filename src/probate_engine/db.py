"""Database initialization and access."""

import sqlite3
from pathlib import Path

from probate_engine.config import DB_PATH


def get_connection(db_path: Path | None = None) -> sqlite3.Connection:
    """Get a SQLite connection with WAL mode and foreign keys enabled."""
    path = db_path or DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    """Create all tables and indexes."""
    conn.executescript("""
        -- HCAD property data
        CREATE TABLE IF NOT EXISTS properties (
            account_number TEXT PRIMARY KEY,
            site_address TEXT,
            mailing_address TEXT,
            legal_description TEXT,
            appraised_value INTEGER,
            land_value INTEGER,
            improvement_value INTEGER,
            neighborhood_code TEXT,
            state_class TEXT,
            acreage REAL
        );

        CREATE TABLE IF NOT EXISTS owners (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            account_number TEXT NOT NULL,
            owner_name TEXT NOT NULL,
            normalized_name TEXT NOT NULL,
            mailing_address TEXT,
            FOREIGN KEY (account_number) REFERENCES properties(account_number)
        );

        CREATE INDEX IF NOT EXISTS idx_owners_account
            ON owners(account_number);
        CREATE INDEX IF NOT EXISTS idx_owners_normalized
            ON owners(normalized_name);

        CREATE TABLE IF NOT EXISTS buildings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            account_number TEXT NOT NULL,
            year_built INTEGER,
            total_sqft REAL,
            bedrooms INTEGER,
            bathrooms REAL,
            stories REAL,
            FOREIGN KEY (account_number) REFERENCES properties(account_number)
        );

        CREATE INDEX IF NOT EXISTS idx_buildings_account
            ON buildings(account_number);

        -- FTS5 index on owner names
        CREATE VIRTUAL TABLE IF NOT EXISTS owners_fts USING fts5(
            normalized_name,
            content='owners',
            content_rowid='id'
        );

        -- Triggers to keep FTS in sync
        CREATE TRIGGER IF NOT EXISTS owners_ai AFTER INSERT ON owners BEGIN
            INSERT INTO owners_fts(rowid, normalized_name)
            VALUES (new.id, new.normalized_name);
        END;

        CREATE TRIGGER IF NOT EXISTS owners_ad AFTER DELETE ON owners BEGIN
            INSERT INTO owners_fts(owners_fts, rowid, normalized_name)
            VALUES ('delete', old.id, old.normalized_name);
        END;

        CREATE TRIGGER IF NOT EXISTS owners_au AFTER UPDATE ON owners BEGIN
            INSERT INTO owners_fts(owners_fts, rowid, normalized_name)
            VALUES ('delete', old.id, old.normalized_name);
            INSERT INTO owners_fts(rowid, normalized_name)
            VALUES (new.id, new.normalized_name);
        END;

        -- Probate case data
        CREATE TABLE IF NOT EXISTS probate_cases (
            case_number TEXT PRIMARY KEY,
            court TEXT,
            case_type TEXT,
            decedent_name TEXT NOT NULL,
            decedent_normalized TEXT NOT NULL,
            date_of_death TEXT,
            applicant_name TEXT,
            personal_rep_name TEXT,
            attorney_name TEXT,
            filing_date TEXT,
            case_status TEXT,
            scraped_at TEXT NOT NULL DEFAULT (datetime('now')),
            source TEXT DEFAULT 'county_clerk'
        );

        CREATE INDEX IF NOT EXISTS idx_probate_filing_date
            ON probate_cases(filing_date);
        CREATE INDEX IF NOT EXISTS idx_probate_decedent
            ON probate_cases(decedent_normalized);

        -- Matched leads
        CREATE TABLE IF NOT EXISTS leads (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            case_number TEXT NOT NULL,
            account_number TEXT NOT NULL,
            confidence_score REAL NOT NULL,
            match_method TEXT NOT NULL DEFAULT 'fuzzy',
            match_date TEXT NOT NULL DEFAULT (datetime('now')),
            lead_status TEXT NOT NULL DEFAULT 'new',
            notes TEXT,
            FOREIGN KEY (case_number) REFERENCES probate_cases(case_number),
            FOREIGN KEY (account_number) REFERENCES properties(account_number),
            UNIQUE(case_number, account_number)
        );

        CREATE INDEX IF NOT EXISTS idx_leads_status ON leads(lead_status);
        CREATE INDEX IF NOT EXISTS idx_leads_confidence ON leads(confidence_score);

        -- Scraper state tracking
        CREATE TABLE IF NOT EXISTS scraper_runs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            source TEXT NOT NULL,
            started_at TEXT NOT NULL DEFAULT (datetime('now')),
            completed_at TEXT,
            status TEXT NOT NULL DEFAULT 'running',
            records_found INTEGER DEFAULT 0,
            date_range_start TEXT,
            date_range_end TEXT,
            strategy_used TEXT,
            error_message TEXT
        );

        -- Enrichment results (extensible)
        CREATE TABLE IF NOT EXISTS enrichment_results (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            lead_id INTEGER NOT NULL,
            source TEXT NOT NULL,
            enriched_at TEXT NOT NULL DEFAULT (datetime('now')),
            data_json TEXT NOT NULL,
            FOREIGN KEY (lead_id) REFERENCES leads(id)
        );
    """)
    conn.commit()
