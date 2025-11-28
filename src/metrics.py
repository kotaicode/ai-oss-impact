"""Derived metrics calculations."""

import pandas as pd

from .config import PRIMARY_BREAKPOINT


def calculate_pre_post_means(
    df: pd.DataFrame,
    value_col: str,
    breakpoint: str = PRIMARY_BREAKPOINT,
) -> dict:
    """Calculate pre/post breakpoint means for a metric.

    Args:
        df: DataFrame with 'month' column and value column
        value_col: Column name to calculate means for
        breakpoint: YYYY-MM format breakpoint (default: PRIMARY_BREAKPOINT)

    Returns:
        Dict with pre_mean, post_mean, delta, pct_change
    """
    if "month" not in df.columns or value_col not in df.columns:
        raise ValueError(f"DataFrame must have 'month' and '{value_col}' columns")

    pre = df[df["month"] < breakpoint][value_col]
    post = df[df["month"] >= breakpoint][value_col]

    pre_mean = pre.mean() if len(pre) > 0 else None
    post_mean = post.mean() if len(post) > 0 else None

    if pre_mean is not None and post_mean is not None:
        delta = post_mean - pre_mean
        pct_change = (delta / pre_mean * 100) if pre_mean != 0 else None
    else:
        delta = None
        pct_change = None

    return {
        "pre_mean": round(pre_mean, 2) if pre_mean is not None else None,
        "post_mean": round(post_mean, 2) if post_mean is not None else None,
        "delta": round(delta, 2) if delta is not None else None,
        "pct_change": round(pct_change, 1) if pct_change is not None else None,
        "pre_months": len(pre),
        "post_months": len(post),
    }


def calculate_monthly_growth_rate(
    df: pd.DataFrame,
    value_col: str,
) -> pd.Series:
    """Calculate month-over-month percentage change.

    Args:
        df: DataFrame with value column (must be sorted by month)
        value_col: Column name to calculate growth for

    Returns:
        Series with growth rates (same index as input)
    """
    return df[value_col].pct_change() * 100


def calculate_first_timer_success_rate(prs_df: pd.DataFrame) -> pd.DataFrame:
    """Calculate percentage of first-time contributor PRs that get merged.

    Args:
        prs_df: DataFrame from get_prs_df()

    Returns:
        DataFrame with month, first_timer_prs, first_timer_merged, success_rate
    """
    result = prs_df[
        ["month", "first_time_contributor_prs", "first_time_contributor_merged"]
    ].copy()
    result["success_rate"] = (
        (
            result["first_time_contributor_merged"]
            / result["first_time_contributor_prs"]
            * 100
        )
        .fillna(0)
        .round(1)
    )
    return result


def calculate_ai_mention_rate(
    commits_df: pd.DataFrame,
    prs_df: pd.DataFrame,
) -> pd.DataFrame:
    """Calculate AI mentions as percentage of total activity per month.

    Args:
        commits_df: DataFrame from get_commits_df()
        prs_df: DataFrame from get_prs_df()

    Returns:
        DataFrame with month, total_activity, ai_mentions, ai_mention_rate
    """
    # Merge on month
    merged = (
        commits_df[["month", "commit_count", "ai_mention_count"]]
        .merge(
            prs_df[["month", "opened_count", "ai_mention_count"]],
            on="month",
            how="outer",
            suffixes=("_commits", "_prs"),
        )
        .fillna(0)
    )

    merged["total_activity"] = merged["commit_count"] + merged["opened_count"]
    merged["ai_mentions"] = (
        merged["ai_mention_count_commits"] + merged["ai_mention_count_prs"]
    )
    merged["ai_mention_rate"] = (
        (merged["ai_mentions"] / merged["total_activity"] * 100).fillna(0).round(2)
    )

    return merged[
        ["month", "total_activity", "ai_mentions", "ai_mention_rate"]
    ].sort_values("month")


def calculate_contributor_growth(contributors_df: pd.DataFrame) -> pd.DataFrame:
    """Calculate cumulative and new contributors per month.

    Args:
        contributors_df: DataFrame from get_contributors_df()

    Returns:
        DataFrame with month, new_contributors, cumulative_contributors, ai_era_joiners
    """
    if contributors_df.empty:
        return pd.DataFrame(
            columns=[
                "month",
                "new_contributors",
                "cumulative_contributors",
                "ai_era_joiners",
            ]
        )

    # Extract month from first_contribution_date
    df = contributors_df.copy()
    df["first_month"] = pd.to_datetime(df["first_contribution_date"]).dt.strftime(
        "%Y-%m"
    )

    # Group by first contribution month
    monthly = (
        df.groupby("first_month")
        .agg(
            new_contributors=("username", "count"),
            ai_era_joiners=("is_ai_era_joiner", "sum"),
        )
        .reset_index()
    )
    monthly.columns = ["month", "new_contributors", "ai_era_joiners"]

    # Calculate cumulative
    monthly = monthly.sort_values("month")
    monthly["cumulative_contributors"] = monthly["new_contributors"].cumsum()

    return monthly


def calculate_release_frequency(releases_df: pd.DataFrame) -> pd.DataFrame:
    """Calculate release frequency metrics by month.

    Args:
        releases_df: DataFrame from get_releases_df()

    Returns:
        DataFrame with month, release_count, days_since_last
    """
    if releases_df.empty:
        return pd.DataFrame(columns=["month", "release_count", "days_since_last"])

    df = releases_df.copy()
    df["published_at"] = pd.to_datetime(df["published_at"])

    # Sort by date and calculate days between releases
    df = df.sort_values("published_at")
    df["days_since_last"] = df["published_at"].diff().dt.total_seconds() / 86400

    # Aggregate by month
    monthly = (
        df.groupby("month")
        .agg(
            release_count=("tag_name", "count"),
            avg_days_since_last=("days_since_last", "mean"),
        )
        .reset_index()
    )

    return monthly


def get_summary_metrics(
    commits_df: pd.DataFrame,
    prs_df: pd.DataFrame,
    issues_df: pd.DataFrame | None = None,
    breakpoint: str = PRIMARY_BREAKPOINT,
) -> dict:
    """Get summary of all key metrics with pre/post comparison.

    Args:
        commits_df: DataFrame from get_commits_df()
        prs_df: DataFrame from get_prs_df()
        issues_df: Optional DataFrame from get_issues_df()
        breakpoint: YYYY-MM format breakpoint

    Returns:
        Dict with pre/post stats for all key metrics
    """
    summary = {
        "commit_count": calculate_pre_post_means(
            commits_df, "commit_count", breakpoint
        ),
        "unique_authors": calculate_pre_post_means(
            commits_df, "unique_authors", breakpoint
        ),
        "lines_added": calculate_pre_post_means(commits_df, "lines_added", breakpoint),
        "pr_opened": calculate_pre_post_means(prs_df, "opened_count", breakpoint),
        "pr_merged": calculate_pre_post_means(prs_df, "merged_count", breakpoint),
        "pr_merge_time": calculate_pre_post_means(
            prs_df, "avg_time_to_merge_days", breakpoint
        ),
    }

    if issues_df is not None and not issues_df.empty:
        summary["issue_opened"] = calculate_pre_post_means(
            issues_df, "opened_count", breakpoint
        )
        summary["issue_closed"] = calculate_pre_post_means(
            issues_df, "closed_count", breakpoint
        )
        summary["issue_close_time"] = calculate_pre_post_means(
            issues_df, "avg_time_to_close_days", breakpoint
        )

    return summary
