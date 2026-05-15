from __future__ import annotations

import threading
import uuid
from typing import Literal

from fastapi import BackgroundTasks, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .database import get_connection, init_db, row_to_query
from .models import QueryOut, ScrapeJobOut, ScrapeOptions, StatsOut
from .scrapers import scrape_all

app = FastAPI(title="Naive Query Discovery Engine")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

jobs: dict[str, ScrapeJobOut] = {}
jobs_lock = threading.Lock()


@app.on_event("startup")
def on_startup() -> None:
    init_db()


def _set_job(job_id: str, status: str, inserted: int = 0, errors: list[str] | None = None) -> None:
    with jobs_lock:
        jobs[job_id] = ScrapeJobOut(job_id=job_id, status=status, inserted=inserted, errors=errors or [])


def _run_scrape(job_id: str, options: ScrapeOptions) -> None:
    _set_job(job_id, "running")
    try:
        rows, errors = scrape_all(options)
        inserted = 0
        with get_connection() as conn:
            if options.clear_existing:
                conn.execute("DELETE FROM queries")
            for row in rows:
                cursor = conn.execute(
                    """
                    INSERT OR IGNORE INTO queries
                    (text, source, url, raw_score, category, competition_score, opportunity_score, naive_has_content)
                    VALUES (:text, :source, :url, :raw_score, :category, :competition_score, :opportunity_score, :naive_has_content)
                    """,
                    {**row, "naive_has_content": int(row["naive_has_content"])},
                )
                inserted += cursor.rowcount
        _set_job(job_id, "completed" if not errors else "completed_with_errors", inserted, errors)
    except Exception as exc:
        _set_job(job_id, "failed", 0, [str(exc)])


@app.get("/queries", response_model=list[QueryOut])
def get_queries(
    category: str | None = None,
    source: str | None = None,
    competition: Literal["low", "medium", "high"] | None = None,
    sort: Literal["opportunity", "volume", "competition", "alpha", "created"] = "opportunity",
) -> list[dict]:
    order_by = {
        "opportunity": "opportunity_score DESC",
        "volume": "raw_score DESC",
        "competition": "competition_score ASC",
        "alpha": "text COLLATE NOCASE ASC",
        "created": "created_at DESC",
    }[sort]
    clauses: list[str] = []
    params: dict[str, object] = {}
    if category:
        clauses.append("category = :category")
        params["category"] = category
    if source:
        clauses.append("source = :source")
        params["source"] = source
    if competition:
        ranges = {"low": (0, 33), "medium": (34, 66), "high": (67, 100)}
        low, high = ranges[competition]
        clauses.append("competition_score BETWEEN :comp_low AND :comp_high")
        params["comp_low"] = low
        params["comp_high"] = high
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    with get_connection() as conn:
        rows = conn.execute(f"SELECT * FROM queries {where} ORDER BY {order_by}", params).fetchall()
    return [row_to_query(row) for row in rows]


@app.get("/stats", response_model=StatsOut)
def get_stats() -> dict:
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT
                COUNT(*) AS total,
                COALESCE(SUM(CASE WHEN naive_has_content = 0 THEN 1 ELSE 0 END), 0) AS gaps,
                COALESCE(SUM(CASE WHEN opportunity_score >= 80 AND naive_has_content = 0 THEN 1 ELSE 0 END), 0) AS high_opportunity_count,
                COALESCE(SUM(raw_score), 0) AS total_volume,
                COUNT(DISTINCT source) AS sources
            FROM queries
            """
        ).fetchone()
    return dict(row)


@app.post("/scrape", response_model=ScrapeJobOut)
def create_scrape(background_tasks: BackgroundTasks, options: ScrapeOptions | None = None) -> ScrapeJobOut:
    job_id = uuid.uuid4().hex
    _set_job(job_id, "queued")
    background_tasks.add_task(_run_scrape, job_id, options or ScrapeOptions())
    return jobs[job_id]


@app.get("/scrape/{job_id}", response_model=ScrapeJobOut)
def get_scrape_job(job_id: str) -> ScrapeJobOut:
    with jobs_lock:
        return jobs.get(job_id, ScrapeJobOut(job_id=job_id, status="not_found"))
