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
    collected_at DATETIME NOT NULL,
    collection_status TEXT DEFAULT 'pending',
    last_error TEXT,
    last_api_collected_at DATETIME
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

CREATE TABLE IF NOT EXISTS collection_progress (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    repo_id INTEGER NOT NULL,
    data_type TEXT NOT NULL,
    last_completed_month TEXT,
    items_processed INTEGER DEFAULT 0,
    cursor TEXT,
    state_json TEXT,
    updated_at DATETIME NOT NULL,
    UNIQUE (repo_id, data_type),
    FOREIGN KEY (repo_id) REFERENCES repos(id)
);

CREATE INDEX IF NOT EXISTS idx_collection_progress_repo ON collection_progress(repo_id);

-- Indexes for frequently-filtered columns
CREATE INDEX IF NOT EXISTS idx_repos_collection_status ON repos(collection_status);
CREATE INDEX IF NOT EXISTS idx_repos_cluster ON repos(cluster);
CREATE INDEX IF NOT EXISTS idx_repos_status_cluster ON repos(collection_status, cluster);
CREATE INDEX IF NOT EXISTS idx_releases_repo_published ON releases(repo_id, published_at);

CREATE TABLE IF NOT EXISTS repo_clones (
    repo_id INTEGER PRIMARY KEY,
    repo_path TEXT NOT NULL,
    cloned_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL,
    default_branch TEXT DEFAULT 'main',
    FOREIGN KEY (repo_id) REFERENCES repos(id)
);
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


def _migrate_add_status_columns(conn: sqlite3.Connection) -> None:
    """Add status columns to repos table if they don't exist.

    This handles migration for existing databases created before Phase 3.
    """
    try:
        conn.execute(
            "ALTER TABLE repos ADD COLUMN collection_status TEXT DEFAULT 'pending'"
        )
    except sqlite3.OperationalError:
        pass  # Column already exists

    try:
        conn.execute("ALTER TABLE repos ADD COLUMN last_error TEXT")
    except sqlite3.OperationalError:
        pass  # Column already exists


def _migrate_add_cursor_column(conn: sqlite3.Connection) -> None:
    """Add cursor column to collection_progress table for GraphQL resume support."""
    try:
        conn.execute("ALTER TABLE collection_progress ADD COLUMN cursor TEXT")
    except sqlite3.OperationalError:
        pass  # Column already exists


def _migrate_add_api_collected_at_column(conn: sqlite3.Connection) -> None:
    """Add last_api_collected_at column to repos table for stale detection."""
    try:
        conn.execute("ALTER TABLE repos ADD COLUMN last_api_collected_at DATETIME")
    except sqlite3.OperationalError:
        pass  # Column already exists


def init_db() -> None:
    """Initialize database schema."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with get_connection() as conn:
        conn.executescript(SCHEMA)
        _migrate_add_status_columns(conn)
        _migrate_add_cursor_column(conn)
        _migrate_add_api_collected_at_column(conn)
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


def get_repo_by_id(repo_id: int) -> pd.DataFrame:
    """Get single repository by ID."""
    with get_connection() as conn:
        return pd.read_sql_query(
            "SELECT * FROM repos WHERE id = ?", conn, params=[repo_id]
        )


def get_repos_filtered(
    status: str | None = None,
    cluster: str | None = None,
) -> pd.DataFrame:
    """Get repositories with SQL filtering.

    Args:
        status: Filter by collection_status (e.g., 'completed')
        cluster: Filter by cluster name

    Returns:
        DataFrame of matching repositories
    """
    query = "SELECT * FROM repos WHERE 1=1"
    params: list[str] = []

    if status:
        query += " AND collection_status = ?"
        params.append(status)
    if cluster:
        query += " AND cluster = ?"
        params.append(cluster)

    query += " ORDER BY full_name"

    with get_connection() as conn:
        return pd.read_sql_query(query, conn, params=params)


def get_distinct_clusters(status: str = "completed") -> list[str]:
    """Get unique cluster names from repos with given status.

    Args:
        status: Filter repos by collection_status

    Returns:
        Sorted list of unique cluster names
    """
    with get_connection() as conn:
        cursor = conn.execute(
            "SELECT DISTINCT cluster FROM repos WHERE collection_status = ? ORDER BY cluster",
            (status,),
        )
        return [row[0] for row in cursor.fetchall()]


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
            params=[repo_id],
        )


def get_prs_df(repo_id: int) -> pd.DataFrame:
    """Get PRs data as DataFrame."""
    with get_connection() as conn:
        return pd.read_sql_query(
            "SELECT * FROM prs_monthly WHERE repo_id = ? ORDER BY month",
            conn,
            params=[repo_id],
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
            params=[repo_id],
        )


def get_releases_df(repo_id: int) -> pd.DataFrame:
    """Get releases data as DataFrame."""
    with get_connection() as conn:
        return pd.read_sql_query(
            "SELECT * FROM releases WHERE repo_id = ? ORDER BY published_at",
            conn,
            params=[repo_id],
        )


def get_contributors_df(repo_id: int) -> pd.DataFrame:
    """Get contributors data as DataFrame."""
    with get_connection() as conn:
        return pd.read_sql_query(
            "SELECT * FROM contributors WHERE repo_id = ? ORDER BY first_contribution_date",
            conn,
            params=[repo_id],
        )


# --- Collection Status Management ---


def update_repo_status(repo_id: int, status: str, error: str | None = None) -> None:
    """Update collection status for a repo.

    Args:
        repo_id: Repository ID
        status: One of:
            - 'pending': Initial state
            - 'git_in_progress': Cloning/extracting git data
            - 'git_complete': Commits/releases done, awaiting API
            - 'api_in_progress': Fetching PRs/issues via API
            - 'completed': All data collected
            - 'failed': Error occurred
        error: Error message (only used when status='failed')
    """
    with get_connection() as conn:
        if error:
            conn.execute(
                "UPDATE repos SET collection_status = ?, last_error = ? WHERE id = ?",
                (status, error, repo_id),
            )
        elif status == "completed":
            conn.execute(
                """UPDATE repos SET collection_status = ?, last_error = NULL,
                   last_api_collected_at = ? WHERE id = ?""",
                (status, datetime.now().isoformat(), repo_id),
            )
        else:
            conn.execute(
                "UPDATE repos SET collection_status = ?, last_error = NULL WHERE id = ?",
                (status, repo_id),
            )
        conn.commit()


def get_repos_by_status(status: str) -> list[dict]:
    """Get all repos with given status.

    Args:
        status: One of 'pending', 'in_progress', 'completed', 'failed'

    Returns:
        List of repo dicts with id, full_name, cluster, last_error
    """
    with get_connection() as conn:
        cursor = conn.execute(
            """
            SELECT id, full_name, cluster, collection_status, last_error
            FROM repos WHERE collection_status = ?
            ORDER BY full_name
            """,
            (status,),
        )
        return [dict(row) for row in cursor.fetchall()]


def get_collection_summary() -> dict:
    """Get counts by collection status.

    Returns:
        Dict with counts for each status.
    """
    with get_connection() as conn:
        cursor = conn.execute(
            """
            SELECT collection_status, COUNT(*) as count
            FROM repos
            GROUP BY collection_status
            """
        )
        result = {row["collection_status"]: row["count"] for row in cursor.fetchall()}

        # Ensure all statuses are present
        all_statuses = [
            "pending",
            "git_in_progress",
            "git_complete",
            "api_in_progress",
            "completed",
            "failed",
        ]
        for status in all_statuses:
            if status not in result:
                result[status] = 0

        return result


def get_repos_needing_api(repos_filter: list[str] | None = None) -> list[dict]:
    """Get repos that have git data but need API collection.

    Args:
        repos_filter: Optional list of repo names to filter by

    Returns:
        List of repo dicts with id, full_name, cluster
    """
    with get_connection() as conn:
        if repos_filter:
            placeholders = ",".join("?" * len(repos_filter))
            cursor = conn.execute(
                f"""
                SELECT id, full_name, cluster
                FROM repos
                WHERE collection_status = 'git_complete'
                AND full_name IN ({placeholders})
                ORDER BY full_name
                """,
                repos_filter,
            )
        else:
            cursor = conn.execute(
                """
                SELECT id, full_name, cluster
                FROM repos
                WHERE collection_status = 'git_complete'
                ORDER BY full_name
                """
            )
        return [dict(row) for row in cursor.fetchall()]


def get_stale_repos(
    stale_days: int, repos_filter: list[str] | None = None
) -> list[dict]:
    """Get repos that need API re-collection because they're stale.

    Returns repos where:
    - status is 'completed' AND last_api_collected_at is NULL, OR
    - status is 'completed' AND last_api_collected_at is older than stale_days

    Args:
        stale_days: Number of days after which a repo is considered stale
        repos_filter: Optional list of repo names to filter by

    Returns:
        List of repo dicts with id, full_name, cluster, last_api_collected_at
    """
    from datetime import timedelta

    cutoff = (datetime.now() - timedelta(days=stale_days)).isoformat()

    with get_connection() as conn:
        if repos_filter:
            placeholders = ",".join("?" * len(repos_filter))
            cursor = conn.execute(
                f"""
                SELECT id, full_name, cluster, last_api_collected_at
                FROM repos
                WHERE collection_status = 'completed'
                AND full_name IN ({placeholders})
                AND (last_api_collected_at IS NULL OR last_api_collected_at < ?)
                ORDER BY full_name
                """,
                (*repos_filter, cutoff),
            )
        else:
            cursor = conn.execute(
                """
                SELECT id, full_name, cluster, last_api_collected_at
                FROM repos
                WHERE collection_status = 'completed'
                AND (last_api_collected_at IS NULL OR last_api_collected_at < ?)
                ORDER BY full_name
                """,
                (cutoff,),
            )
        return [dict(row) for row in cursor.fetchall()]


def ensure_repo_exists(full_name: str) -> int:
    """Ensure a repo exists in the database with pending status.

    Creates a minimal repo entry if it doesn't exist.
    Used by collect_all.py to pre-register repos before collection.

    Args:
        full_name: Repository full name (e.g., "owner/repo")

    Returns:
        Repository ID
    """
    from .config import get_cluster

    repo_id = get_repo_id(full_name)
    if repo_id:
        return repo_id

    # Create minimal entry - will be updated during collection
    with get_connection() as conn:
        cursor = conn.execute(
            """
            INSERT INTO repos (
                full_name, language, cluster, stars, created_at, collected_at,
                collection_status
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            RETURNING id
            """,
            (
                full_name,
                None,  # language unknown until collection
                get_cluster(full_name),
                0,  # stars unknown until collection
                datetime.now().isoformat(),
                datetime.now().isoformat(),
                "pending",
            ),
        )
        row = cursor.fetchone()
        conn.commit()
        return row[0]


# --- Collection Progress Tracking ---


def get_collection_progress(repo_id: int, data_type: str) -> dict | None:
    """Get collection progress for a specific data type.

    Args:
        repo_id: Repository ID
        data_type: One of 'commits', 'prs', 'issues', 'releases', 'contributors'

    Returns:
        Dict with last_completed_month, items_processed, cursor, state_json or None
    """
    with get_connection() as conn:
        db_cursor = conn.execute(
            """
            SELECT last_completed_month, items_processed, cursor, state_json
            FROM collection_progress
            WHERE repo_id = ? AND data_type = ?
            """,
            (repo_id, data_type),
        )
        row = db_cursor.fetchone()
        if not row:
            return None
        return {
            "last_completed_month": row["last_completed_month"],
            "items_processed": row["items_processed"],
            "cursor": row["cursor"],
            "state_json": row["state_json"],
        }


def update_collection_progress(
    repo_id: int,
    data_type: str,
    last_completed_month: str | None = None,
    items_processed: int = 0,
    cursor: str | None = None,
    state_json: str | None = None,
) -> None:
    """Update collection progress for a specific data type.

    Args:
        repo_id: Repository ID
        data_type: One of 'commits', 'prs', 'issues', 'releases', 'contributors'
        last_completed_month: Last fully completed month (YYYY-MM format)
        items_processed: Total items processed so far
        cursor: GraphQL pagination cursor for exact resume position
        state_json: JSON string with cross-month state (e.g., known_contributors)
    """
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO collection_progress (
                repo_id, data_type, last_completed_month, items_processed, cursor, state_json, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(repo_id, data_type) DO UPDATE SET
                last_completed_month = excluded.last_completed_month,
                items_processed = excluded.items_processed,
                cursor = excluded.cursor,
                state_json = excluded.state_json,
                updated_at = excluded.updated_at
            """,
            (
                repo_id,
                data_type,
                last_completed_month,
                items_processed,
                cursor,
                state_json,
                datetime.now().isoformat(),
            ),
        )
        conn.commit()


def clear_collection_progress(repo_id: int, data_type: str | None = None) -> None:
    """Clear collection progress on successful completion.

    Args:
        repo_id: Repository ID
        data_type: Specific data type to clear, or None to clear all for repo
    """
    with get_connection() as conn:
        if data_type:
            conn.execute(
                "DELETE FROM collection_progress WHERE repo_id = ? AND data_type = ?",
                (repo_id, data_type),
            )
        else:
            conn.execute(
                "DELETE FROM collection_progress WHERE repo_id = ?",
                (repo_id,),
            )
        conn.commit()


# --- Repo Clone Tracking ---


def get_repo_clone(repo_id: int) -> dict | None:
    """Get clone info for a repository.

    Returns dict with repo_path, cloned_at, updated_at, default_branch or None.
    """
    with get_connection() as conn:
        cursor = conn.execute(
            """
            SELECT repo_path, cloned_at, updated_at, default_branch
            FROM repo_clones WHERE repo_id = ?
            """,
            (repo_id,),
        )
        row = cursor.fetchone()
        if not row:
            return None
        return {
            "repo_path": row["repo_path"],
            "cloned_at": datetime.fromisoformat(row["cloned_at"]),
            "updated_at": datetime.fromisoformat(row["updated_at"]),
            "default_branch": row["default_branch"],
        }


def upsert_repo_clone(
    repo_id: int,
    repo_path: str,
    default_branch: str = "main",
) -> None:
    """Insert or update repo clone info."""
    now = datetime.now().isoformat()
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO repo_clones (repo_id, repo_path, cloned_at, updated_at, default_branch)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(repo_id) DO UPDATE SET
                repo_path = excluded.repo_path,
                updated_at = excluded.updated_at,
                default_branch = excluded.default_branch
            """,
            (repo_id, repo_path, now, now, default_branch),
        )
        conn.commit()


def update_repo_clone_timestamp(repo_id: int) -> None:
    """Update the updated_at timestamp for a repo clone."""
    with get_connection() as conn:
        conn.execute(
            "UPDATE repo_clones SET updated_at = ? WHERE repo_id = ?",
            (datetime.now().isoformat(), repo_id),
        )
        conn.commit()
