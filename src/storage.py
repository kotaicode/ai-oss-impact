"""SQLite storage operations."""

import sqlite3
from collections.abc import Generator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

import pandas as pd

from .config import PROJECT_ROOT
from .models import (
    CommitsMonthly,
    Contributor,
    IssuesMonthly,
    PRsMonthly,
    Release,
    RepoInfo,
)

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

CREATE TABLE IF NOT EXISTS issues_monthly (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    repo_id INTEGER NOT NULL,
    month TEXT NOT NULL,
    opened_count INTEGER NOT NULL,
    closed_count INTEGER NOT NULL,
    avg_time_to_close_days REAL,
    ai_mention_count INTEGER DEFAULT 0,
    FOREIGN KEY (repo_id) REFERENCES repos(id),
    UNIQUE (repo_id, month)
);

CREATE TABLE IF NOT EXISTS releases (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    repo_id INTEGER NOT NULL,
    tag_name TEXT NOT NULL,
    published_at DATETIME NOT NULL,
    month TEXT NOT NULL,
    FOREIGN KEY (repo_id) REFERENCES repos(id),
    UNIQUE (repo_id, tag_name)
);

CREATE TABLE IF NOT EXISTS contributors (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    repo_id INTEGER NOT NULL,
    username TEXT NOT NULL,
    first_contribution_date DATETIME NOT NULL,
    total_prs INTEGER DEFAULT 0,
    is_ai_era_joiner BOOLEAN NOT NULL,
    FOREIGN KEY (repo_id) REFERENCES repos(id),
    UNIQUE (repo_id, username)
);

CREATE INDEX IF NOT EXISTS idx_issues_monthly_repo ON issues_monthly(repo_id);
CREATE INDEX IF NOT EXISTS idx_issues_monthly_month ON issues_monthly(month);
CREATE INDEX IF NOT EXISTS idx_releases_repo ON releases(repo_id);
CREATE INDEX IF NOT EXISTS idx_contributors_repo ON contributors(repo_id);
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


def get_collection_status(repo_id: int) -> dict:
    """Get detailed collection status for all data types.

    Returns dict with counts and latest months for each table.
    Useful for debugging and verifying cache completeness.
    """
    with get_connection() as conn:
        status = {}

        # Monthly tables
        for table in ["commits_monthly", "prs_monthly", "issues_monthly"]:
            cursor = conn.execute(
                f"SELECT COUNT(*), MIN(month), MAX(month) FROM {table} WHERE repo_id = ?",
                (repo_id,),
            )
            row = cursor.fetchone()
            status[table] = {
                "count": row[0] if row else 0,
                "min_month": row[1] if row else None,
                "max_month": row[2] if row else None,
            }

        # Releases (count only, no monthly aggregation)
        cursor = conn.execute(
            "SELECT COUNT(*) FROM releases WHERE repo_id = ?", (repo_id,)
        )
        row = cursor.fetchone()
        status["releases"] = {"count": row[0] if row else 0}

        # Contributors (count only)
        cursor = conn.execute(
            "SELECT COUNT(*) FROM contributors WHERE repo_id = ?", (repo_id,)
        )
        row = cursor.fetchone()
        status["contributors"] = {"count": row[0] if row else 0}

        return status


def get_repo_collection_info(full_name: str) -> tuple[int, datetime, str | None] | None:
    """Get collection info for a repo.

    Returns (repo_id, collected_at, latest_month) or None if not in DB.
    latest_month is the EARLIEST latest_month across ALL data types,
    ensuring delta fetch covers any gaps.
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

        # Get latest month from ALL monthly tables (use MIN to be conservative)
        # If any table is missing data, we want to fetch from the earliest gap
        latest_months = []
        for table in ["commits_monthly", "prs_monthly", "issues_monthly"]:
            cursor = conn.execute(
                f"SELECT MAX(month) FROM {table} WHERE repo_id = ?", (repo_id,)
            )
            month_row = cursor.fetchone()
            if month_row and month_row[0]:
                latest_months.append(month_row[0])

        # If any table is completely empty, return None for latest_month (full fetch)
        if len(latest_months) < 3:
            return (repo_id, collected_at, None)

        # Use minimum of latest months to ensure we don't miss any data
        latest_month = min(latest_months)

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


def upsert_issues_monthly(issues: list[IssuesMonthly]) -> None:
    """Insert or update monthly issue data."""
    if not issues:
        return

    with get_connection() as conn:
        conn.executemany(
            """
            INSERT INTO issues_monthly (
                repo_id, month, opened_count, closed_count,
                avg_time_to_close_days, ai_mention_count
            )
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(repo_id, month) DO UPDATE SET
                opened_count = excluded.opened_count,
                closed_count = excluded.closed_count,
                avg_time_to_close_days = excluded.avg_time_to_close_days,
                ai_mention_count = excluded.ai_mention_count
            """,
            [
                (
                    i.repo_id,
                    i.month,
                    i.opened_count,
                    i.closed_count,
                    i.avg_time_to_close_days,
                    i.ai_mention_count,
                )
                for i in issues
            ],
        )
        conn.commit()


def upsert_releases(releases: list[Release]) -> None:
    """Insert or update releases."""
    if not releases:
        return

    with get_connection() as conn:
        conn.executemany(
            """
            INSERT INTO releases (repo_id, tag_name, published_at, month)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(repo_id, tag_name) DO UPDATE SET
                published_at = excluded.published_at,
                month = excluded.month
            """,
            [
                (
                    r.repo_id,
                    r.tag_name,
                    r.published_at.isoformat(),
                    r.month,
                )
                for r in releases
            ],
        )
        conn.commit()


def upsert_contributors(contributors: list[Contributor]) -> None:
    """Insert or update contributors."""
    if not contributors:
        return

    with get_connection() as conn:
        conn.executemany(
            """
            INSERT INTO contributors (
                repo_id, username, first_contribution_date,
                total_prs, is_ai_era_joiner
            )
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(repo_id, username) DO UPDATE SET
                first_contribution_date = MIN(contributors.first_contribution_date, excluded.first_contribution_date),
                total_prs = excluded.total_prs,
                is_ai_era_joiner = excluded.is_ai_era_joiner
            """,
            [
                (
                    c.repo_id,
                    c.username,
                    c.first_contribution_date.isoformat(),
                    c.total_prs,
                    c.is_ai_era_joiner,
                )
                for c in contributors
            ],
        )
        conn.commit()


def get_issues_df(repo_id: int) -> pd.DataFrame:
    """Get issues data as DataFrame."""
    with get_connection() as conn:
        return pd.read_sql_query(
            "SELECT * FROM issues_monthly WHERE repo_id = ? ORDER BY month",
            conn,
            params=(repo_id,),
        )


def get_releases_df(repo_id: int) -> pd.DataFrame:
    """Get releases data as DataFrame."""
    with get_connection() as conn:
        return pd.read_sql_query(
            "SELECT * FROM releases WHERE repo_id = ? ORDER BY published_at",
            conn,
            params=(repo_id,),
        )


def get_contributors_df(repo_id: int) -> pd.DataFrame:
    """Get contributors data as DataFrame."""
    with get_connection() as conn:
        return pd.read_sql_query(
            "SELECT * FROM contributors WHERE repo_id = ? ORDER BY first_contribution_date",
            conn,
            params=(repo_id,),
        )
