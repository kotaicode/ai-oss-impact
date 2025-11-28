"""Pydantic models for data validation."""

from datetime import datetime

from pydantic import BaseModel


class RepoInfo(BaseModel):
    """Repository metadata."""

    full_name: str
    language: str | None
    cluster: str
    stars: int
    created_at: datetime
    collected_at: datetime | None = None


class CommitsMonthly(BaseModel):
    """Monthly commit aggregation."""

    repo_id: int
    month: str  # YYYY-MM format
    commit_count: int
    unique_authors: int
    lines_added: int = 0
    lines_deleted: int = 0
    avg_files_changed: float = 0.0
    ai_mention_count: int = 0


class PRsMonthly(BaseModel):
    """Monthly pull request aggregation."""

    repo_id: int
    month: str  # YYYY-MM format
    opened_count: int
    merged_count: int
    closed_not_merged_count: int
    avg_time_to_merge_days: float | None = None
    first_time_contributor_prs: int = 0
    first_time_contributor_merged: int = 0
    ai_mention_count: int = 0
