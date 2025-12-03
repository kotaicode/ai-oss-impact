"""Multi-repository and cluster-level analytics."""

import pandas as pd

from src import metrics
from src.config import PRIMARY_BREAKPOINT
from src.result_models import PrePostMeans

from .caching import cohort_cached
from .data_service import RepoData
from .repo_analytics import analyze_repo, get_repo_summary


@cohort_cached(maxsize=8)
def get_cohort_summary(cohort_data: dict[int, RepoData]) -> dict:
    """Calculate aggregate statistics across all repos.

    Args:
        cohort_data: Dict mapping repo_id to RepoData

    Returns:
        Dict with cohort-level statistics
    """
    if not cohort_data:
        return {
            "total_repos": 0,
            "total_commits": 0,
            "total_prs": 0,
            "total_issues": 0,
            "total_contributors": 0,
            "total_releases": 0,
            "clusters": {},
        }

    total_commits = 0
    total_prs = 0
    total_issues = 0
    total_contributors = 0
    total_releases = 0
    clusters: dict[str, int] = {}

    for repo_data in cohort_data.values():
        summary = get_repo_summary(repo_data)
        total_commits += summary.total_commits
        total_prs += summary.total_prs
        total_issues += summary.total_issues
        total_contributors += summary.total_contributors
        total_releases += summary.total_releases

        cluster = repo_data.cluster
        clusters[cluster] = clusters.get(cluster, 0) + 1

    return {
        "total_repos": len(cohort_data),
        "total_commits": total_commits,
        "total_prs": total_prs,
        "total_issues": total_issues,
        "total_contributors": total_contributors,
        "total_releases": total_releases,
        "clusters": clusters,
    }


@cohort_cached(maxsize=8)
def get_cluster_summaries(
    cohort_data: dict[int, RepoData],
) -> dict[str, dict]:
    """Get summaries grouped by cluster.

    Args:
        cohort_data: Dict mapping repo_id to RepoData

    Returns:
        Dict mapping cluster name to cluster summary
    """
    clusters: dict[str, list[RepoData]] = {}
    for repo_data in cohort_data.values():
        cluster = repo_data.cluster
        if cluster not in clusters:
            clusters[cluster] = []
        clusters[cluster].append(repo_data)

    summaries = {}
    for cluster, repos in clusters.items():
        total_commits = sum(
            repo.commits["commit_count"].sum() if not repo.commits.empty else 0
            for repo in repos
        )
        total_prs = sum(
            repo.prs["opened_count"].sum() if not repo.prs.empty else 0
            for repo in repos
        )
        total_contributors = sum(len(repo.contributors) for repo in repos)
        total_releases = sum(len(repo.releases) for repo in repos)

        summaries[cluster] = {
            "cluster_name": cluster,
            "repos": [repo.full_name for repo in repos],
            "repo_count": len(repos),
            "total_commits": int(total_commits),
            "total_prs": int(total_prs),
            "total_contributors": total_contributors,
            "total_releases": total_releases,
        }

    return summaries


@cohort_cached(maxsize=16)
def get_effect_size_matrix(
    cohort_data: dict[int, RepoData],
    breakpoint: str = PRIMARY_BREAKPOINT,
) -> pd.DataFrame:
    """Get matrix of effect sizes (repos x metrics).

    Args:
        cohort_data: Dict mapping repo_id to RepoData
        breakpoint: YYYY-MM format breakpoint

    Returns:
        DataFrame with repos as rows, metrics as columns, effect sizes as values
    """
    results = []
    for repo_data in cohort_data.values():
        analysis = analyze_repo(repo_data, breakpoint)
        row = {"repo_id": repo_data.repo_id, "repo_name": repo_data.full_name}

        for metric_name, metric_data in analysis.items():
            if metric_name == "repo_id":
                continue
            if hasattr(metric_data, "effect_size"):
                effect_size = metric_data.effect_size
                if effect_size is not None:
                    row[metric_name] = effect_size

        results.append(row)

    return pd.DataFrame(results)


@cohort_cached(maxsize=32)
def get_significant_findings(
    cohort_data: dict[int, RepoData],
    alpha: float = 0.05,
    breakpoint: str = PRIMARY_BREAKPOINT,
) -> pd.DataFrame:
    """Get all statistically significant findings.

    Args:
        cohort_data: Dict mapping repo_id to RepoData
        alpha: Significance level
        breakpoint: YYYY-MM format breakpoint

    Returns:
        DataFrame with significant findings sorted by effect size
    """
    # Run analysis for all repos
    results_list = []
    repo_names = {}
    for repo_data in cohort_data.values():
        analysis = analyze_repo(repo_data, breakpoint)
        results_list.append(analysis)
        repo_names[repo_data.repo_id] = repo_data.full_name

    if not results_list:
        return pd.DataFrame()

    # Aggregate and find significant
    cohort_df = metrics.aggregate_cohort_results(results_list)
    findings = metrics.summarize_significant_findings(cohort_df, alpha)

    # Add repo names
    if not findings.empty:
        findings["repo_name"] = findings["repo_id"].map(repo_names)  # type: ignore[arg-type]

    return findings


@cohort_cached(maxsize=64)
def aggregate_metric_by_cluster(
    cohort_data: dict[int, RepoData],
    metric: str,
    aggregation: str = "mean",
    breakpoint: str = PRIMARY_BREAKPOINT,
) -> pd.DataFrame:
    """Aggregate a metric across clusters.

    Args:
        cohort_data: Dict mapping repo_id to RepoData
        metric: Metric name (e.g., 'commits', 'prs_merged')
        aggregation: Aggregation method ('mean', 'median', 'sum')
        breakpoint: YYYY-MM format breakpoint

    Returns:
        DataFrame with cluster, pre_value, post_value, delta, pct_change
    """
    from .repo_analytics import get_pre_post_delta

    # Collect pre/post deltas by cluster
    cluster_data: dict[str, list[PrePostMeans]] = {}
    for repo_data in cohort_data.values():
        cluster = repo_data.cluster
        delta = get_pre_post_delta(repo_data, metric, breakpoint)

        if cluster not in cluster_data:
            cluster_data[cluster] = []
        cluster_data[cluster].append(delta)

    # Aggregate per cluster
    rows = []
    for cluster, deltas in cluster_data.items():
        pre_values = [d.pre_mean for d in deltas if d.pre_mean is not None]
        post_values = [d.post_mean for d in deltas if d.post_mean is not None]

        if not pre_values or not post_values:
            continue

        if aggregation == "mean":
            pre_agg = sum(pre_values) / len(pre_values)
            post_agg = sum(post_values) / len(post_values)
        elif aggregation == "median":
            pre_values_sorted = sorted(pre_values)
            post_values_sorted = sorted(post_values)
            pre_agg = pre_values_sorted[len(pre_values_sorted) // 2]
            post_agg = post_values_sorted[len(post_values_sorted) // 2]
        elif aggregation == "sum":
            pre_agg = sum(pre_values)
            post_agg = sum(post_values)
        else:
            raise ValueError(f"Unknown aggregation: {aggregation}")

        delta = post_agg - pre_agg
        pct_change = (delta / pre_agg * 100) if pre_agg != 0 else None

        rows.append(
            {
                "cluster": cluster,
                "pre_value": round(pre_agg, 2),
                "post_value": round(post_agg, 2),
                "delta": round(delta, 2),
                "pct_change": round(pct_change, 1) if pct_change is not None else None,
                "repo_count": len(deltas),
            }
        )

    return pd.DataFrame(rows).sort_values("cluster")


@cohort_cached(maxsize=16)
def get_cohort_effect_sizes(
    cohort_data: dict[int, RepoData],
    breakpoint: str = PRIMARY_BREAKPOINT,
) -> dict[str, dict]:
    """Get aggregated effect sizes across the cohort.

    Args:
        cohort_data: Dict mapping repo_id to RepoData
        breakpoint: YYYY-MM format breakpoint

    Returns:
        Dict mapping metric to mean/median effect size and counts
    """
    effect_matrix = get_effect_size_matrix(cohort_data, breakpoint)
    if effect_matrix.empty:
        return {}

    # Get numeric columns (metrics)
    metric_cols = [
        c for c in effect_matrix.columns if c not in ["repo_id", "repo_name"]
    ]

    results = {}
    for col in metric_cols:
        values = effect_matrix[col].dropna()
        if len(values) == 0:
            continue

        results[col] = {
            "mean_effect": round(values.mean(), 4),
            "median_effect": round(values.median(), 4),
            "large_positive": int((values > 0.8).sum()),
            "large_negative": int((values < -0.8).sum()),
            "total_repos": len(values),
        }

    return results


@cohort_cached(maxsize=16)
def get_ai_adoption_summary(
    cohort_data: dict[int, RepoData],
    breakpoint: str = PRIMARY_BREAKPOINT,
) -> pd.DataFrame:
    """Get AI adoption summary across all repos.

    Args:
        cohort_data: Dict mapping repo_id to RepoData
        breakpoint: YYYY-MM format breakpoint

    Returns:
        DataFrame with repo, pre_ai_rate, post_ai_rate, change
    """
    from .repo_analytics import get_ai_mention_rate

    rows = []
    for repo_data in cohort_data.values():
        ai_df = get_ai_mention_rate(repo_data)
        if ai_df.empty:
            continue

        pre = ai_df[ai_df["month"] < breakpoint]
        post = ai_df[ai_df["month"] >= breakpoint]

        pre_rate = pre["ai_mention_rate"].mean() if not pre.empty else 0
        post_rate = post["ai_mention_rate"].mean() if not post.empty else 0
        total_mentions = ai_df["ai_mentions"].sum()

        rows.append(
            {
                "repo_id": repo_data.repo_id,
                "repo_name": repo_data.full_name,
                "cluster": repo_data.cluster,
                "pre_ai_rate": round(pre_rate, 4),
                "post_ai_rate": round(post_rate, 4),
                "ai_rate_change": round(post_rate - pre_rate, 4),
                "total_ai_mentions": int(total_mentions),
            }
        )

    return pd.DataFrame(rows).sort_values("ai_rate_change", ascending=False)
