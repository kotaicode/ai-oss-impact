"""Data loading and caching for dashboard analytics."""

from dataclasses import dataclass
from functools import lru_cache

import pandas as pd

from src import storage
from src.config import CLUSTER_MAP


@dataclass(frozen=True)
class RepoData:
    """Immutable container for all repo data.

    Frozen dataclass ensures hashability for caching.
    DataFrames are stored but not used for hashing.
    """

    repo_id: int
    full_name: str
    cluster: str
    language: str | None
    stars: int
    # DataFrames stored separately (not part of hash)
    _commits: pd.DataFrame | None = None
    _prs: pd.DataFrame | None = None
    _issues: pd.DataFrame | None = None
    _releases: pd.DataFrame | None = None
    _contributors: pd.DataFrame | None = None

    def __hash__(self) -> int:
        """Hash based on repo_id only."""
        return hash(self.repo_id)

    def __eq__(self, other: object) -> bool:
        """Equality based on repo_id."""
        if not isinstance(other, RepoData):
            return NotImplemented
        return self.repo_id == other.repo_id

    @property
    def commits(self) -> pd.DataFrame:
        """Get commits DataFrame, empty if None."""
        return self._commits if self._commits is not None else pd.DataFrame()

    @property
    def prs(self) -> pd.DataFrame:
        """Get PRs DataFrame, empty if None."""
        return self._prs if self._prs is not None else pd.DataFrame()

    @property
    def issues(self) -> pd.DataFrame:
        """Get issues DataFrame, empty if None."""
        return self._issues if self._issues is not None else pd.DataFrame()

    @property
    def releases(self) -> pd.DataFrame:
        """Get releases DataFrame, empty if None."""
        return self._releases if self._releases is not None else pd.DataFrame()

    @property
    def contributors(self) -> pd.DataFrame:
        """Get contributors DataFrame, empty if None."""
        return self._contributors if self._contributors is not None else pd.DataFrame()


def _create_repo_data(repo_row: pd.Series) -> RepoData:
    """Create RepoData from a repos table row."""
    repo_id = int(repo_row["id"])
    return RepoData(
        repo_id=repo_id,
        full_name=str(repo_row["full_name"]),
        cluster=str(repo_row["cluster"]),
        language=repo_row.get("language"),
        stars=int(repo_row.get("stars", 0) or 0),  # type: ignore[arg-type]
        _commits=storage.get_commits_df(repo_id),
        _prs=storage.get_prs_df(repo_id),
        _issues=storage.get_issues_df(repo_id),
        _releases=storage.get_releases_df(repo_id),
        _contributors=storage.get_contributors_df(repo_id),
    )


@lru_cache(maxsize=32)
def load_repo_data(repo_id: int) -> RepoData | None:
    """Load all data for a repository (cached).

    Args:
        repo_id: Repository ID

    Returns:
        RepoData with all tables loaded, or None if not found
    """
    repos_df = storage.get_all_repos_df()
    repo_row = repos_df[repos_df["id"] == repo_id]
    if repo_row.empty:
        return None
    return _create_repo_data(repo_row.iloc[0])


def load_repo_data_by_name(full_name: str) -> RepoData | None:
    """Load repo data by full name.

    Args:
        full_name: Repository full name (e.g., "facebook/react")

    Returns:
        RepoData or None if not found
    """
    repo_id = storage.get_repo_id(full_name)
    if repo_id is None:
        return None
    return load_repo_data(repo_id)


def load_cohort_data(
    cluster_filter: str | None = None,
    status_filter: str = "completed",
) -> dict[int, RepoData]:
    """Load data for multiple repos with optional filtering.

    Args:
        cluster_filter: Only include repos from this cluster
        status_filter: Only include repos with this collection status

    Returns:
        Dict mapping repo_id to RepoData
    """
    repos_df = storage.get_all_repos_df()

    # Apply filters
    if status_filter:
        repos_df = repos_df[repos_df["collection_status"] == status_filter]
    if cluster_filter:
        repos_df = repos_df[repos_df["cluster"] == cluster_filter]

    result = {}
    for _, row in repos_df.iterrows():  # type: ignore[union-attr]
        repo_data = _create_repo_data(row)
        result[repo_data.repo_id] = repo_data

    return result


def get_available_repos(status_filter: str = "completed") -> pd.DataFrame:
    """Get list of repos with metadata for selectors.

    Args:
        status_filter: Only include repos with this status

    Returns:
        DataFrame with id, full_name, cluster, stars, language
    """
    repos_df = storage.get_all_repos_df()
    if status_filter:
        repos_df = repos_df[repos_df["collection_status"] == status_filter]
    result: pd.DataFrame = repos_df[
        ["id", "full_name", "cluster", "stars", "language"]
    ].copy()  # type: ignore[assignment]
    return result


def get_available_clusters() -> list[str]:
    """Get unique cluster names from completed repos."""
    repos_df = storage.get_all_repos_df()
    completed = repos_df[repos_df["collection_status"] == "completed"]
    cluster_col: pd.Series = completed["cluster"]  # type: ignore[assignment]
    return sorted(cluster_col.unique().tolist())


def get_all_clusters() -> list[str]:
    """Get all cluster names from CLUSTER_MAP."""
    return sorted(set(CLUSTER_MAP.values()))


def filter_by_date_range(
    df: pd.DataFrame,
    start_month: str | None = None,
    end_month: str | None = None,
    month_col: str = "month",
) -> pd.DataFrame:
    """Filter DataFrame by date range.

    Args:
        df: DataFrame with month column
        start_month: Start month (inclusive), YYYY-MM format
        end_month: End month (inclusive), YYYY-MM format
        month_col: Name of month column

    Returns:
        Filtered DataFrame
    """
    if df.empty or month_col not in df.columns:
        return df

    result: pd.DataFrame = df.copy()
    if start_month:
        result = result[result[month_col] >= start_month]  # type: ignore[assignment]
    if end_month:
        result = result[result[month_col] <= end_month]  # type: ignore[assignment]
    return result


def clear_cache() -> None:
    """Clear the data loading cache."""
    load_repo_data.cache_clear()
