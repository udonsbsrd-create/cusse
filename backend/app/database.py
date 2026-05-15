from __future__ import annotations

import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parents[1] / "query_discovery.sqlite3"


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS queries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                text TEXT NOT NULL,
                source TEXT NOT NULL,
                url TEXT NOT NULL,
                raw_score INTEGER NOT NULL,
                category TEXT NOT NULL,
                competition_score INTEGER NOT NULL,
                opportunity_score REAL NOT NULL,
                naive_has_content INTEGER NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(text, source, url)
            )
            """
        )
        conn.execute("CREATE INDEX IF NOT EXISTS idx_queries_category ON queries(category)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_queries_source ON queries(source)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_queries_opportunity ON queries(opportunity_score)")


def row_to_query(row: sqlite3.Row) -> dict:
    item = dict(row)
    score = int(item["competition_score"])
    item["competition"] = "low" if score < 34 else "medium" if score < 67 else "high"
    item["naive_has_content"] = bool(item["naive_has_content"])
    return item
