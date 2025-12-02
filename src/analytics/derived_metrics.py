"""Derived metrics computed from stored data."""

import pandas as pd


def calculate_merge_rate(prs_df: pd.DataFrame) -> pd.Series:
    """Calculate PR merge rate per month.

    Args:
        prs_df: DataFrame from get_prs_df()

    Returns:
        Series with merge rate (merged/opened * 100)
    """
    if prs_df.empty or "opened_count" not in prs_df.columns:
        return pd.Series(dtype=float)

    return (prs_df["merged_count"] / prs_df["opened_count"] * 100).fillna(0).round(1)


def calculate_first_timer_success_rate(prs_df: pd.DataFrame) -> pd.Series:
    """Calculate first-time contributor success rate per month.

    Args:
        prs_df: DataFrame from get_prs_df()

    Returns:
        Series with success rate (merged/opened * 100)
    """
    if prs_df.empty or "first_time_contributor_prs" not in prs_df.columns:
        return pd.Series(dtype=float)

    return (
        (
            (
                prs_df["first_time_contributor_merged"]
                / prs_df["first_time_contributor_prs"]
            )
            * 100
        )
        .fillna(0)
        .round(1)
    )


def calculate_net_code_change(commits_df: pd.DataFrame) -> pd.Series:
    """Calculate net code change (lines added - deleted) per month.

    Args:
        commits_df: DataFrame from get_commits_df()

    Returns:
        Series with net lines changed
    """
    if commits_df.empty:
        return pd.Series(dtype=int)

    return commits_df["lines_added"] - commits_df["lines_deleted"]


def calculate_churn_rate(commits_df: pd.DataFrame) -> pd.Series:
    """Calculate code churn rate (deleted / total changes * 100) per month.

    Args:
        commits_df: DataFrame from get_commits_df()

    Returns:
        Series with churn rate percentage
    """
    if commits_df.empty:
        return pd.Series(dtype=float)

    total = commits_df["lines_added"] + commits_df["lines_deleted"]
    return (commits_df["lines_deleted"] / total * 100).fillna(0).round(1)


def calculate_author_productivity(commits_df: pd.DataFrame) -> pd.Series:
    """Calculate commits per author per month.

    Args:
        commits_df: DataFrame from get_commits_df()

    Returns:
        Series with commits per author
    """
    if commits_df.empty or "unique_authors" not in commits_df.columns:
        return pd.Series(dtype=float)

    return (
        (commits_df["commit_count"] / commits_df["unique_authors"]).fillna(0).round(2)
    )


def calculate_lines_per_commit(commits_df: pd.DataFrame) -> pd.Series:
    """Calculate lines changed per commit per month.

    Args:
        commits_df: DataFrame from get_commits_df()

    Returns:
        Series with (lines_added + lines_deleted) / commit_count
    """
    if commits_df.empty or "commit_count" not in commits_df.columns:
        return pd.Series(dtype=float)

    total_lines = commits_df["lines_added"] + commits_df["lines_deleted"]
    return (total_lines / commits_df["commit_count"]).fillna(0).round(1)


def calculate_issue_velocity(issues_df: pd.DataFrame) -> pd.Series:
    """Calculate issue velocity (closed / opened) per month.

    Args:
        issues_df: DataFrame from get_issues_df()

    Returns:
        Series with velocity ratio
    """
    if issues_df.empty or "opened_count" not in issues_df.columns:
        return pd.Series(dtype=float)

    return (issues_df["closed_count"] / issues_df["opened_count"]).fillna(0).round(2)


def calculate_pr_rejection_rate(prs_df: pd.DataFrame) -> pd.Series:
    """Calculate PR rejection rate per month.

    Args:
        prs_df: DataFrame from get_prs_df()

    Returns:
        Series with rejection rate (closed_not_merged / opened * 100)
    """
    if prs_df.empty or "closed_not_merged_count" not in prs_df.columns:
        return pd.Series(dtype=float)

    return (
        ((prs_df["closed_not_merged_count"] / prs_df["opened_count"]) * 100)
        .fillna(0)
        .round(1)
    )


def add_derived_columns(
    commits_df: pd.DataFrame,
    prs_df: pd.DataFrame,
    issues_df: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Add all derived metrics to a combined DataFrame.

    Args:
        commits_df: DataFrame from get_commits_df()
        prs_df: DataFrame from get_prs_df()
        issues_df: Optional DataFrame from get_issues_df()

    Returns:
        DataFrame with month and all derived metrics
    """
    # Start with months from commits
    if commits_df.empty:
        return pd.DataFrame()

    result = commits_df[["month"]].copy()

    # Commit-based metrics
    result["net_code_change"] = calculate_net_code_change(commits_df).values
    result["churn_rate"] = calculate_churn_rate(commits_df).values
    result["author_productivity"] = calculate_author_productivity(commits_df).values
    result["lines_per_commit"] = calculate_lines_per_commit(commits_df).values

    # PR-based metrics (merge on month)
    if not prs_df.empty:
        pr_derived = prs_df[["month"]].copy()
        pr_derived["merge_rate"] = calculate_merge_rate(prs_df).values
        pr_derived["first_timer_success_rate"] = calculate_first_timer_success_rate(
            prs_df
        ).values
        pr_derived["pr_rejection_rate"] = calculate_pr_rejection_rate(prs_df).values

        result = result.merge(pr_derived, on="month", how="outer")

    # Issue-based metrics
    if issues_df is not None and not issues_df.empty:
        issue_derived = issues_df[["month"]].copy()
        issue_derived["issue_velocity"] = calculate_issue_velocity(issues_df).values

        result = result.merge(issue_derived, on="month", how="outer")

    sorted_result: pd.DataFrame = result.sort_values("month")  # type: ignore[assignment]
    return sorted_result


def calculate_rolling_average(
    df: pd.DataFrame,
    value_col: str,
    window: int = 3,
) -> pd.Series:
    """Calculate rolling average for a metric.

    Args:
        df: DataFrame with value column
        value_col: Column to average
        window: Rolling window size in months

    Returns:
        Series with rolling averages
    """
    if df.empty or value_col not in df.columns:
        return pd.Series(dtype=float)

    result: pd.Series = (
        df[value_col].rolling(window=window, min_periods=1).mean().round(2)
    )  # type: ignore[assignment]
    return result


def calculate_yoy_change(
    df: pd.DataFrame,
    value_col: str,
) -> pd.DataFrame:
    """Calculate year-over-year change for a metric.

    Args:
        df: DataFrame with month column and value column
        value_col: Column to compare

    Returns:
        DataFrame with month, current_value, yoy_value, yoy_change, yoy_pct
    """
    if df.empty or value_col not in df.columns or "month" not in df.columns:
        return pd.DataFrame()

    df = df.copy()
    df["year"] = df["month"].str[:4]
    df["month_num"] = df["month"].str[5:]

    # Get previous year value
    df["prev_year"] = (df["year"].astype(int) - 1).astype(str)
    df["prev_month"] = df["prev_year"] + "-" + df["month_num"]

    # Self-join to get previous year
    prev_df = df[["month", value_col]].copy()
    prev_df.columns = ["prev_month", "prev_value"]

    result = df.merge(prev_df, on="prev_month", how="left")
    result["yoy_change"] = result[value_col] - result["prev_value"]
    result["yoy_pct"] = (
        ((result["yoy_change"] / result["prev_value"]) * 100).fillna(0).round(1)
    )

    final_result: pd.DataFrame = result[
        ["month", value_col, "prev_value", "yoy_change", "yoy_pct"]
    ]  # type: ignore[assignment]
    return final_result
