"""SQLite storage operations."""

import sqlite3
from collections.abc import Generator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

import pandas as pd

from .config import PROJECT_ROOT
from .models import CommitsMonthly, PRsMonthly, RepoInfo

DB_PATH = PROJECT_ROOT / "data" / "oss_impact.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS repos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name TEXT UNIQUE NOT NULL,
    language TEXT,
    cluster TEXT NOT NULL,
    stars INTEGER NOT NULL,
    created_at DATETIME NOT NULL,
    collected_at DATETIME NOT NULL
);

CREATE TABLE IF NOT EXISTS commits_monthly (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    repo_id INTEGER NOT NULL,
    month TEXT NOT NULL,
    commit_count INTEGER NOT NULL,
    unique_authors INTEGER NOT NULL,
    lines_added INTEGER DEFAULT 0,
    lines_deleted INTEGER DEFAULT 0,
    avg_files_changed REAL DEFAULT 0.0,
    ai_mention_count INTEGER DEFAULT 0,
    FOREIGN KEY (repo_id) REFERENCES repos(id),
    UNIQUE (repo_id, month)
);

CREATE TABLE IF NOT EXISTS prs_monthly (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    repo_id INTEGER NOT NULL,
    month TEXT NOT NULL,
    opened_count INTEGER NOT NULL,
    merged_count INTEGER NOT NULL,
    closed_not_merged_count INTEGER NOT NULL,
    avg_time_to_merge_days REAL,
    first_time_contributor_prs INTEGER DEFAULT 0,
    first_time_contributor_merged INTEGER DEFAULT 0,
    ai_mention_count INTEGER DEFAULT 0,
    FOREIGN KEY (repo_id) REFERENCES repos(id),
    UNIQUE (repo_id, month)
);

CREATE INDEX IF NOT EXISTS idx_commits_monthly_repo ON commits_monthly(repo_id);
CREATE INDEX IF NOT EXISTS idx_commits_monthly_month ON commits_monthly(month);
CREATE INDEX IF NOT EXISTS idx_prs_monthly_repo ON prs_monthly(repo_id);
CREATE INDEX IF NOT EXISTS idx_prs_monthly_month ON prs_monthly(month);
"""


def get_db_path() -> Path:
    """Get database file path."""
    return DB_PATH


@contextmanager
def get_connection() -> Generator[sqlite3.Connection]:
    """Get a database connection as context manager."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


def init_db() -> None:
    """Initialize database schema."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with get_connection() as conn:
        conn.executescript(SCHEMA)
        conn.commit()


def upsert_repo(repo: RepoInfo) -> int:
    """Insert or update a repository, return its id."""
    with get_connection() as conn:
        cursor = conn.execute(
            """
            INSERT INTO repos (full_name, language, cluster, stars, created_at, collected_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(full_name) DO UPDATE SET
                language = excluded.language,
                cluster = excluded.cluster,
                stars = excluded.stars,
                collected_at = excluded.collected_at
            RETURNING id
            """,
            (
                repo.full_name,
                repo.language,
                repo.cluster,
                repo.stars,
                repo.created_at.isoformat(),
                (repo.collected_at or datetime.now()).isoformat(),
            ),
        )
        row = cursor.fetchone()
        conn.commit()
        return row[0]


def get_repo_id(full_name: str) -> int | None:
    """Get repository id by full name."""
    with get_connection() as conn:
        cursor = conn.execute("SELECT id FROM repos WHERE full_name = ?", (full_name,))
        row = cursor.fetchone()
        return row[0] if row else None


def get_repo_collection_info(full_name: str) -> tuple[int, datetime, str | None] | None:
    """Get collection info for a repo.

    Returns (repo_id, collected_at, latest_month) or None if not in DB.
    latest_month is the most recent month with data, or None if no data yet.
    """
    with get_connection() as conn:
        cursor = conn.execute(
            "SELECT id, collected_at FROM repos WHERE full_name = ?", (full_name,)
        )
        row = cursor.fetchone()
        if not row:
            return None

        repo_id = row[0]
        collected_at = datetime.fromisoformat(row[1])

        # Get latest month from commits data
        cursor = conn.execute(
            "SELECT MAX(month) FROM commits_monthly WHERE repo_id = ?", (repo_id,)
        )
        month_row = cursor.fetchone()
        latest_month = month_row[0] if month_row and month_row[0] else None

        return (repo_id, collected_at, latest_month)


def upsert_commits_monthly(commits: list[CommitsMonthly]) -> None:
    """Insert or update monthly commit data."""
    if not commits:
        return

    with get_connection() as conn:
        conn.executemany(
            """
            INSERT INTO commits_monthly (
                repo_id, month, commit_count, unique_authors,
                lines_added, lines_deleted, avg_files_changed, ai_mention_count
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(repo_id, month) DO UPDATE SET
                commit_count = excluded.commit_count,
                unique_authors = excluded.unique_authors,
                lines_added = excluded.lines_added,
                lines_deleted = excluded.lines_deleted,
                avg_files_changed = excluded.avg_files_changed,
                ai_mention_count = excluded.ai_mention_count
            """,
            [
                (
                    c.repo_id,
                    c.month,
                    c.commit_count,
                    c.unique_authors,
                    c.lines_added,
                    c.lines_deleted,
                    c.avg_files_changed,
                    c.ai_mention_count,
                )
                for c in commits
            ],
        )
        conn.commit()


def upsert_prs_monthly(prs: list[PRsMonthly]) -> None:
    """Insert or update monthly PR data."""
    if not prs:
        return

    with get_connection() as conn:
        conn.executemany(
            """
            INSERT INTO prs_monthly (
                repo_id, month, opened_count, merged_count, closed_not_merged_count,
                avg_time_to_merge_days, first_time_contributor_prs,
                first_time_contributor_merged, ai_mention_count
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(repo_id, month) DO UPDATE SET
                opened_count = excluded.opened_count,
                merged_count = excluded.merged_count,
                closed_not_merged_count = excluded.closed_not_merged_count,
                avg_time_to_merge_days = excluded.avg_time_to_merge_days,
                first_time_contributor_prs = excluded.first_time_contributor_prs,
                first_time_contributor_merged = excluded.first_time_contributor_merged,
                ai_mention_count = excluded.ai_mention_count
            """,
            [
                (
                    p.repo_id,
                    p.month,
                    p.opened_count,
                    p.merged_count,
                    p.closed_not_merged_count,
                    p.avg_time_to_merge_days,
                    p.first_time_contributor_prs,
                    p.first_time_contributor_merged,
                    p.ai_mention_count,
                )
                for p in prs
            ],
        )
        conn.commit()


def get_commits_df(repo_id: int) -> pd.DataFrame:
    """Get commits data as DataFrame."""
    with get_connection() as conn:
        return pd.read_sql_query(
            "SELECT * FROM commits_monthly WHERE repo_id = ? ORDER BY month",
            conn,
            params=(repo_id,),
        )


def get_prs_df(repo_id: int) -> pd.DataFrame:
    """Get PRs data as DataFrame."""
    with get_connection() as conn:
        return pd.read_sql_query(
            "SELECT * FROM prs_monthly WHERE repo_id = ? ORDER BY month",
            conn,
            params=(repo_id,),
        )


def get_all_repos_df() -> pd.DataFrame:
    """Get all repositories as DataFrame."""
    with get_connection() as conn:
        return pd.read_sql_query("SELECT * FROM repos ORDER BY full_name", conn)
