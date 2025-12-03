"""Comparison analytics for repo vs repo, cluster vs cluster."""

from functools import lru_cache

import pandas as pd

from src.config import PRIMARY_BREAKPOINT

from .caching import cohort_cached, register_cache
from .data_service import RepoData
from .repo_analytics import analyze_repo, get_metric_time_series, get_pre_post_delta


@lru_cache(maxsize=64)
def compare_repos(
    repo_a: RepoData,
    repo_b: RepoData,
    metrics: tuple[str, ...] | None = None,
    breakpoint: str = PRIMARY_BREAKPOINT,
) -> dict:
    """Compare two repositories on selected metrics.

    Args:
        repo_a: First repository data
        repo_b: Second repository data
        metrics: Tuple of metrics to compare (None for all available).
                 Use tuple instead of list for hashability with caching.
        breakpoint: YYYY-MM format breakpoint

    Returns:
        Dict with entity names and metric comparisons
    """
    all_metrics = (
        "commit_count",
        "unique_authors",
        "prs_opened",
        "prs_merged",
        "pr_merge_time",
        "issues_opened",
        "issues_closed",
        "issue_close_time",
        "releases",
        "days_since_release",
    )

    if metrics is None:
        metrics = all_metrics

    result = {
        "entity_a": repo_a.full_name,
        "entity_b": repo_b.full_name,
        "metrics": {},
    }

    for metric in metrics:
        delta_a = get_pre_post_delta(repo_a, metric, breakpoint)
        delta_b = get_pre_post_delta(repo_b, metric, breakpoint)

        if delta_a.post_mean is None or delta_b.post_mean is None:
            continue

        diff = delta_b.post_mean - delta_a.post_mean
        pct_diff = (diff / delta_a.post_mean * 100) if delta_a.post_mean != 0 else None

        result["metrics"][metric] = {
            "a_pre": delta_a.pre_mean,
            "a_post": delta_a.post_mean,
            "a_pct_change": delta_a.pct_change,
            "b_pre": delta_b.pre_mean,
            "b_post": delta_b.post_mean,
            "b_pct_change": delta_b.pct_change,
            "diff": round(diff, 2),
            "pct_diff": round(pct_diff, 1) if pct_diff is not None else None,
        }

    return result


register_cache(compare_repos)


@cohort_cached(maxsize=32)
def compare_clusters(
    cohort_data: dict[int, RepoData],
    cluster_a: str,
    cluster_b: str,
    metric: str,
    breakpoint: str = PRIMARY_BREAKPOINT,
) -> dict:
    """Compare two clusters on a metric.

    Args:
        cohort_data: Dict mapping repo_id to RepoData
        cluster_a: First cluster name
        cluster_b: Second cluster name
        metric: Metric to compare
        breakpoint: YYYY-MM format breakpoint

    Returns:
        Dict with cluster names and comparison stats
    """
    # Get repos for each cluster
    repos_a = [r for r in cohort_data.values() if r.cluster == cluster_a]
    repos_b = [r for r in cohort_data.values() if r.cluster == cluster_b]

    def get_cluster_stats(repos: list[RepoData]) -> dict:
        if not repos:
            return {"mean_post": None, "mean_pct_change": None, "repo_count": 0}

        post_values = []
        pct_changes = []
        for repo in repos:
            delta = get_pre_post_delta(repo, metric, breakpoint)
            if delta.post_mean is not None:
                post_values.append(delta.post_mean)
            if delta.pct_change is not None:
                pct_changes.append(delta.pct_change)

        return {
            "mean_post": (
                round(sum(post_values) / len(post_values), 2) if post_values else None
            ),
            "mean_pct_change": (
                round(sum(pct_changes) / len(pct_changes), 1) if pct_changes else None
            ),
            "repo_count": len(repos),
        }

    stats_a = get_cluster_stats(repos_a)
    stats_b = get_cluster_stats(repos_b)

    diff = None
    if stats_a["mean_post"] is not None and stats_b["mean_post"] is not None:
        diff = round(stats_b["mean_post"] - stats_a["mean_post"], 2)

    return {
        "cluster_a": cluster_a,
        "cluster_b": cluster_b,
        "metric": metric,
        "a_stats": stats_a,
        "b_stats": stats_b,
        "diff": diff,
    }


@cohort_cached(maxsize=64)
def rank_repos_by_metric(
    cohort_data: dict[int, RepoData],
    metric: str,
    period: str = "post",
    ascending: bool = False,
    breakpoint: str = PRIMARY_BREAKPOINT,
) -> pd.DataFrame:
    """Rank repos by a metric value.

    Args:
        cohort_data: Dict mapping repo_id to RepoData
        metric: Metric to rank by
        period: 'pre', 'post', or 'delta'
        ascending: Sort ascending (True) or descending (False)
        breakpoint: YYYY-MM format breakpoint

    Returns:
        DataFrame with repo_name, cluster, value, rank
    """
    rows = []
    for repo_data in cohort_data.values():
        delta = get_pre_post_delta(repo_data, metric, breakpoint)

        if period == "pre":
            value = delta.pre_mean
        elif period == "post":
            value = delta.post_mean
        elif period == "delta":
            value = delta.pct_change
        else:
            raise ValueError(f"Unknown period: {period}")

        if value is None:
            continue

        rows.append(
            {
                "repo_id": repo_data.repo_id,
                "repo_name": repo_data.full_name,
                "cluster": repo_data.cluster,
                "value": value,
            }
        )

    df = pd.DataFrame(rows)
    if df.empty:
        return df

    df = df.sort_values("value", ascending=ascending).reset_index(drop=True)
    df["rank"] = range(1, len(df) + 1)
    return df


@cohort_cached(maxsize=64)
def rank_repos_by_effect_size(
    cohort_data: dict[int, RepoData],
    metric: str,
    ascending: bool = False,
    breakpoint: str = PRIMARY_BREAKPOINT,
) -> pd.DataFrame:
    """Rank repos by effect size for a metric.

    Args:
        cohort_data: Dict mapping repo_id to RepoData
        metric: Metric to rank by (e.g., 'commits', 'prs_merged')
        ascending: Sort ascending (True) or descending (False)
        breakpoint: YYYY-MM format breakpoint

    Returns:
        DataFrame with repo_name, cluster, effect_size, p_value, rank
    """
    rows = []
    for repo_data in cohort_data.values():
        analysis = analyze_repo(repo_data, breakpoint)

        if metric not in analysis:
            continue

        metric_data = analysis[metric]
        effect_size = metric_data.effect_size
        p_value = metric_data.p_value

        if effect_size is None:
            continue

        rows.append(
            {
                "repo_id": repo_data.repo_id,
                "repo_name": repo_data.full_name,
                "cluster": repo_data.cluster,
                "effect_size": effect_size,
                "p_value": p_value,
                "pct_change": metric_data.pct_change,
            }
        )

    df = pd.DataFrame(rows)
    if df.empty:
        return df

    # Sort by absolute effect size
    df["abs_effect"] = df["effect_size"].abs()
    df = df.sort_values("abs_effect", ascending=ascending).reset_index(drop=True)
    df = df.drop(columns=["abs_effect"])
    df["rank"] = range(1, len(df) + 1)
    return df


def get_time_series_comparison(
    repos: list[RepoData],
    metric: str,
) -> pd.DataFrame:
    """Get time series for multiple repos for comparison.

    Args:
        repos: List of RepoData objects
        metric: Metric to compare

    Returns:
        DataFrame with month and value columns for each repo
    """
    dfs = []
    for repo_data in repos:
        ts = get_metric_time_series(repo_data, metric)
        if not ts.empty:
            ts = ts.rename(columns={"value": repo_data.full_name})
            dfs.append(ts)

    if not dfs:
        return pd.DataFrame()

    # Merge all on month
    result = dfs[0]
    for df in dfs[1:]:
        result = result.merge(df, on="month", how="outer")

    return result.sort_values("month")
