"""Single repository analytics functions."""

from dataclasses import dataclass
from functools import lru_cache

import pandas as pd

from src import metrics
from src.config import PRIMARY_BREAKPOINT
from src.result_models import PrePostMeans, SeasonalityResult

from .caching import register_cache
from .data_service import RepoData


@dataclass
class RepoSummary:
    """Summary statistics for a single repository."""

    repo_id: int
    full_name: str
    cluster: str
    language: str | None
    stars: int
    total_commits: int
    total_prs: int
    total_issues: int
    total_contributors: int
    total_releases: int
    date_range: tuple[str, str] | None
    pre_post_comparison: dict


@lru_cache(maxsize=128)
def get_repo_summary(
    repo_data: RepoData,
    breakpoint: str = PRIMARY_BREAKPOINT,
) -> RepoSummary:
    """Calculate summary statistics for a repository.

    Args:
        repo_data: RepoData container with all data loaded
        breakpoint: YYYY-MM format breakpoint for pre/post comparison

    Returns:
        RepoSummary with aggregate stats
    """
    commits = repo_data.commits
    prs = repo_data.prs
    issues = repo_data.issues
    contributors = repo_data.contributors
    releases = repo_data.releases

    # Calculate totals
    total_commits = int(commits["commit_count"].sum()) if not commits.empty else 0
    total_prs = int(prs["opened_count"].sum()) if not prs.empty else 0
    total_issues = int(issues["opened_count"].sum()) if not issues.empty else 0
    total_contributors = len(contributors) if not contributors.empty else 0
    total_releases = len(releases) if not releases.empty else 0

    # Get date range
    date_range: tuple[str, str] | None = None
    if not commits.empty:
        date_range = (str(commits["month"].min()), str(commits["month"].max()))

    # Pre/post comparison
    pre_post = {}
    if not commits.empty:
        pre_post = metrics.get_summary_metrics(
            commits,
            prs,
            issues if not issues.empty else None,
            breakpoint,
        )

    return RepoSummary(
        repo_id=repo_data.repo_id,
        full_name=repo_data.full_name,
        cluster=repo_data.cluster,
        language=repo_data.language,
        stars=repo_data.stars,
        total_commits=total_commits,
        total_prs=total_prs,
        total_issues=total_issues,
        total_contributors=total_contributors,
        total_releases=total_releases,
        date_range=date_range,
        pre_post_comparison=pre_post,
    )


register_cache(get_repo_summary)


@lru_cache(maxsize=128)
def analyze_repo(
    repo_data: RepoData,
    breakpoint: str = PRIMARY_BREAKPOINT,
) -> dict:
    """Run full statistical analysis on a single repo.

    Args:
        repo_data: RepoData container with all data loaded
        breakpoint: YYYY-MM format breakpoint

    Returns:
        Dict with all metrics and statistical test results
    """
    return metrics.run_full_analysis(
        repo_data.repo_id,
        repo_data.commits,
        repo_data.prs,
        repo_data.issues if not repo_data.issues.empty else None,
        breakpoint,
        repo_data.releases if not repo_data.releases.empty else None,
    )


register_cache(analyze_repo)


@lru_cache(maxsize=256)
def get_metric_time_series(
    repo_data: RepoData,
    metric: str,
) -> pd.DataFrame:
    """Get time series data for a specific metric.

    Args:
        repo_data: RepoData container
        metric: Metric name (commit_count, unique_authors, opened_count, etc.)

    Returns:
        DataFrame with month and value columns
    """
    from .derived_metrics import calculate_lines_per_commit

    # Handle derived metrics that need computation
    if metric == "lines_per_commit":
        if repo_data.commits.empty:
            return pd.DataFrame(columns=["month", "value"])  # type: ignore[arg-type]
        result = repo_data.commits[["month"]].copy()
        result["value"] = calculate_lines_per_commit(repo_data.commits).values
        sorted_result: pd.DataFrame = result.sort_values("month")  # type: ignore[assignment]
        return sorted_result

    # Handle release metrics (need aggregation via calculate_release_frequency)
    if metric in ("releases", "days_since_release"):
        release_freq = metrics.calculate_release_frequency(repo_data.releases)
        if release_freq.empty:
            return pd.DataFrame(columns=["month", "value"])  # type: ignore[arg-type]
        col = "release_count" if metric == "releases" else "avg_days_since_last"
        if col not in release_freq.columns:
            return pd.DataFrame(columns=["month", "value"])  # type: ignore[arg-type]
        result = release_freq[["month", col]].copy()
        result.columns = ["month", "value"]  # type: ignore[assignment]
        sorted_result: pd.DataFrame = result.sort_values("month")  # type: ignore[assignment]
        return sorted_result

    # Map metric to source DataFrame and column
    # Includes aliases for dashboard compatibility (e.g., "commits" -> "commit_count")
    metric_map = {
        # Commit metrics
        "commits": (repo_data.commits, "commit_count"),  # alias
        "commit_count": (repo_data.commits, "commit_count"),
        "unique_authors": (repo_data.commits, "unique_authors"),
        "lines_added": (repo_data.commits, "lines_added"),
        "lines_deleted": (repo_data.commits, "lines_deleted"),
        "ai_mention_count_commits": (repo_data.commits, "ai_mention_count"),
        # PR metrics
        "prs_opened": (repo_data.prs, "opened_count"),
        "prs_merged": (repo_data.prs, "merged_count"),
        "pr_merge_time": (repo_data.prs, "avg_time_to_merge_days"),
        "first_timer_prs": (repo_data.prs, "first_time_contributor_prs"),
        "first_timer_merged": (repo_data.prs, "first_time_contributor_merged"),
        "ai_mention_count_prs": (repo_data.prs, "ai_mention_count"),
        # Issue metrics
        "issues_opened": (repo_data.issues, "opened_count"),
        "issues_closed": (repo_data.issues, "closed_count"),
        "issue_close_time": (repo_data.issues, "avg_time_to_close_days"),
        "ai_mention_count_issues": (repo_data.issues, "ai_mention_count"),
    }

    if metric not in metric_map:
        return pd.DataFrame(columns=["month", "value"])  # type: ignore[arg-type]

    df, col = metric_map[metric]
    if df.empty or col not in df.columns:
        return pd.DataFrame(columns=["month", "value"])  # type: ignore[arg-type]

    result = df[["month", col]].copy()
    result.columns = ["month", "value"]  # type: ignore[assignment]
    sorted_result: pd.DataFrame = result.sort_values("month")  # type: ignore[assignment]
    return sorted_result


register_cache(get_metric_time_series)


@lru_cache(maxsize=512)
def get_pre_post_delta(
    repo_data: RepoData,
    metric: str,
    breakpoint: str = PRIMARY_BREAKPOINT,
) -> PrePostMeans:
    """Get pre/post delta for a specific metric.

    Args:
        repo_data: RepoData container
        metric: Metric name
        breakpoint: YYYY-MM format breakpoint

    Returns:
        PrePostMeans with pre_mean, post_mean, delta, pct_change
    """
    ts = get_metric_time_series(repo_data, metric)
    if ts.empty:
        return PrePostMeans()

    return metrics.calculate_pre_post_means(ts, "value", breakpoint)


register_cache(get_pre_post_delta)


@lru_cache(maxsize=64)
def get_ai_mention_rate(repo_data: RepoData) -> pd.DataFrame:
    """Get AI mention rate time series.

    Args:
        repo_data: RepoData container

    Returns:
        DataFrame with month, total_activity, ai_mentions, ai_mention_rate
    """
    if repo_data.commits.empty or repo_data.prs.empty:
        return pd.DataFrame(
            columns=["month", "total_activity", "ai_mentions", "ai_mention_rate"]  # type: ignore[arg-type]
        )

    return metrics.calculate_ai_mention_rate(repo_data.commits, repo_data.prs)


register_cache(get_ai_mention_rate)


def get_contributor_growth(repo_data: RepoData) -> pd.DataFrame:
    """Get contributor growth time series.

    Args:
        repo_data: RepoData container

    Returns:
        DataFrame with month, new_contributors, cumulative_contributors
    """
    return metrics.calculate_contributor_growth(repo_data.contributors)


def get_release_frequency(repo_data: RepoData) -> pd.DataFrame:
    """Get release frequency time series.

    Args:
        repo_data: RepoData container

    Returns:
        DataFrame with month, release_count, days_since_last
    """
    return metrics.calculate_release_frequency(repo_data.releases)


def get_correlation_with_ai(repo_data: RepoData) -> dict:
    """Get correlations between AI mentions and other metrics.

    Args:
        repo_data: RepoData container

    Returns:
        Dict mapping metric name to correlation info
    """
    return metrics.calculate_ai_correlation_summary(
        repo_data.commits,
        repo_data.prs,
        repo_data.issues if not repo_data.issues.empty else None,
    )


def get_seasonality(
    repo_data: RepoData,
    metric: str = "commit_count",
) -> SeasonalityResult:
    """Detect seasonality patterns in a metric.

    Args:
        repo_data: RepoData container
        metric: Metric to analyze

    Returns:
        SeasonalityResult with has_seasonality, seasonal_strength, autocorrelation
    """
    ts = get_metric_time_series(repo_data, metric)
    if ts.empty:
        return SeasonalityResult()

    # Rename column for metrics function
    ts_renamed = ts.rename(columns={"value": metric})
    return metrics.detect_seasonality(ts_renamed, metric)


def get_comparison_data(
    repo_ids: list[int],
    metric: str,
) -> list[tuple[str, pd.DataFrame]]:
    """Get metric time series for multiple repos.

    Args:
        repo_ids: List of repository IDs
        metric: Metric name

    Returns:
        List of (repo_name, DataFrame) tuples for overlay chart
    """
    from .data_service import load_repo_data

    result = []
    for repo_id in repo_ids:
        repo_data = load_repo_data(repo_id)
        if repo_data is None:
            continue
        ts = get_metric_time_series(repo_data, metric)
        if not ts.empty:
            result.append((repo_data.full_name, ts))
    return result
