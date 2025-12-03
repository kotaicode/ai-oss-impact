"""Derived metrics calculations and statistical analysis."""

import numpy as np
import pandas as pd
from scipy import stats

from .config import PRIMARY_BREAKPOINT
from .result_models import (
    MetricAnalysis,
    NormalityTest,
    PrePostMeans,
    SeasonalityResult,
    SlopeAnalysis,
    StatisticalTest,
)


def calculate_pre_post_means(
    df: pd.DataFrame,
    value_col: str,
    breakpoint: str = PRIMARY_BREAKPOINT,
) -> PrePostMeans:
    """Calculate pre/post breakpoint means for a metric.

    Args:
        df: DataFrame with 'month' column and value column
        value_col: Column name to calculate means for
        breakpoint: YYYY-MM format breakpoint (default: PRIMARY_BREAKPOINT)

    Returns:
        PrePostMeans with pre_mean, post_mean, delta, pct_change
    """
    if "month" not in df.columns or value_col not in df.columns:
        raise ValueError(f"DataFrame must have 'month' and '{value_col}' columns")

    pre = df[df["month"] < breakpoint][value_col]
    post = df[df["month"] >= breakpoint][value_col]

    pre_mean: float | None = pre.mean() if len(pre) > 0 else None  # type: ignore[assignment]
    post_mean: float | None = post.mean() if len(post) > 0 else None  # type: ignore[assignment]

    if pre_mean is not None and post_mean is not None:
        delta = post_mean - pre_mean
        pct_change = (delta / pre_mean * 100) if pre_mean != 0 else None
    else:
        delta = None
        pct_change = None

    return PrePostMeans(
        pre_mean=round(pre_mean, 2) if pre_mean is not None else None,
        post_mean=round(post_mean, 2) if post_mean is not None else None,
        delta=round(delta, 2) if delta is not None else None,
        pct_change=round(pct_change, 1) if pct_change is not None else None,
        pre_months=len(pre),
        post_months=len(post),
    )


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
        .fillna(0)  # type: ignore[union-attr]
        .round(1)
    )
    return result  # type: ignore[return-value]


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

    result: pd.DataFrame = merged[
        ["month", "total_activity", "ai_mentions", "ai_mention_rate"]
    ].sort_values("month")  # type: ignore[assignment]
    return result


def calculate_contributor_growth(contributors_df: pd.DataFrame) -> pd.DataFrame:
    """Calculate cumulative and new contributors per month.

    Args:
        contributors_df: DataFrame from get_contributors_df()

    Returns:
        DataFrame with month, new_contributors, cumulative_contributors, ai_era_joiners
    """
    if contributors_df.empty:
        return pd.DataFrame(
            columns=[  # type: ignore[arg-type]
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
        DataFrame with month, release_count, avg_days_since_last
    """
    from .config import DATE_RANGE

    if releases_df.empty:
        return pd.DataFrame(columns=["month", "release_count", "avg_days_since_last"])  # type: ignore[arg-type]

    df = releases_df.copy()
    df["published_at"] = pd.to_datetime(df["published_at"], utc=True)

    # Filter to project date range (2020-01 onwards)
    df = df[df["month"] >= DATE_RANGE[0]]
    if df.empty:
        return pd.DataFrame(columns=["month", "release_count", "avg_days_since_last"])  # type: ignore[arg-type]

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


# =============================================================================
# Statistical Testing Functions
# =============================================================================


def calculate_cohens_d(group1: np.ndarray, group2: np.ndarray) -> float:
    """Calculate Cohen's d effect size for two groups.

    Args:
        group1: First group of values (pre-period)
        group2: Second group of values (post-period)

    Returns:
        Cohen's d effect size. Positive = group2 > group1.
    """
    n1, n2 = len(group1), len(group2)
    if n1 < 2 or n2 < 2:
        return np.nan

    var1 = np.var(group1, ddof=1)
    var2 = np.var(group2, ddof=1)

    # Pooled standard deviation
    pooled_std = np.sqrt(((n1 - 1) * var1 + (n2 - 1) * var2) / (n1 + n2 - 2))

    if pooled_std == 0:
        return np.nan

    return (np.mean(group2) - np.mean(group1)) / pooled_std


def interpret_cohens_d(d: float) -> str:
    """Interpret Cohen's d effect size.

    Args:
        d: Cohen's d value

    Returns:
        String interpretation
    """
    if np.isnan(d):
        return "N/A"
    abs_d = abs(d)
    if abs_d < 0.2:
        size = "negligible"
    elif abs_d < 0.5:
        size = "small"
    elif abs_d < 0.8:
        size = "medium"
    else:
        size = "large"

    direction = "increase" if d > 0 else "decrease"
    return f"{size} {direction}"


def calculate_rank_biserial(u_stat: float, n1: int, n2: int) -> float:
    """Calculate rank-biserial correlation (effect size for Mann-Whitney U).

    Args:
        u_stat: U statistic from Mann-Whitney test
        n1: Size of first group
        n2: Size of second group

    Returns:
        Rank-biserial correlation (-1 to 1)
    """
    return 1 - (2 * u_stat) / (n1 * n2)


def test_normality(data: np.ndarray, alpha: float = 0.05) -> NormalityTest:
    """Test if data is normally distributed using Shapiro-Wilk test.

    Args:
        data: Array of values
        alpha: Significance level

    Returns:
        NormalityTest with statistic, p_value, is_normal
    """
    if len(data) < 3:
        return NormalityTest(statistic=None, p_value=None, is_normal=None)

    # Check for zero variance (all values identical)
    if np.std(data) == 0:
        return NormalityTest(statistic=None, p_value=None, is_normal=None)

    # Shapiro-Wilk is valid for n <= 5000
    if len(data) > 5000:
        data = np.random.choice(data, 5000, replace=False)

    stat, p_value = stats.shapiro(data)
    return NormalityTest(
        statistic=round(float(stat), 4),
        p_value=round(float(p_value), 4),
        is_normal=p_value > alpha,
    )


def ttest_pre_post(
    df: pd.DataFrame,
    value_col: str,
    breakpoint: str = PRIMARY_BREAKPOINT,
    alpha: float = 0.05,
) -> StatisticalTest:
    """Perform independent t-test comparing pre vs post breakpoint periods.

    Args:
        df: DataFrame with 'month' column and value column
        value_col: Column to test
        breakpoint: YYYY-MM format breakpoint
        alpha: Significance level

    Returns:
        StatisticalTest with t_stat, p_value, effect_size, is_significant
    """
    if "month" not in df.columns or value_col not in df.columns:
        raise ValueError(f"DataFrame must have 'month' and '{value_col}' columns")

    pre_series: pd.Series = df[df["month"] < breakpoint][value_col]  # type: ignore[assignment]
    post_series: pd.Series = df[df["month"] >= breakpoint][value_col]  # type: ignore[assignment]
    pre = pre_series.dropna().values
    post = post_series.dropna().values

    if len(pre) < 2 or len(post) < 2:
        return StatisticalTest(
            test="t-test",
            t_stat=None,
            p_value=None,
            effect_size=None,
            effect_interpretation="N/A",
            is_significant=None,
            pre_n=len(pre),
            post_n=len(post),
        )

    t_stat, p_value = stats.ttest_ind(pre, post)
    cohens_d = calculate_cohens_d(pre, post)  # type: ignore[arg-type]

    return StatisticalTest(
        test="t-test",
        t_stat=round(float(t_stat), 4),  # type: ignore[arg-type]
        p_value=round(float(p_value), 4),  # type: ignore[arg-type]
        effect_size=round(float(cohens_d), 4) if not np.isnan(cohens_d) else None,
        effect_interpretation=interpret_cohens_d(cohens_d),
        is_significant=p_value < alpha,  # type: ignore[operator]
        pre_n=len(pre),
        post_n=len(post),
    )


def mannwhitney_pre_post(
    df: pd.DataFrame,
    value_col: str,
    breakpoint: str = PRIMARY_BREAKPOINT,
    alpha: float = 0.05,
) -> StatisticalTest:
    """Perform Mann-Whitney U test comparing pre vs post breakpoint periods.

    Non-parametric alternative to t-test for non-normal distributions.

    Args:
        df: DataFrame with 'month' column and value column
        value_col: Column to test
        breakpoint: YYYY-MM format breakpoint
        alpha: Significance level

    Returns:
        StatisticalTest with u_stat, p_value, effect_size, is_significant
    """
    if "month" not in df.columns or value_col not in df.columns:
        raise ValueError(f"DataFrame must have 'month' and '{value_col}' columns")

    pre_series: pd.Series = df[df["month"] < breakpoint][value_col]  # type: ignore[assignment]
    post_series: pd.Series = df[df["month"] >= breakpoint][value_col]  # type: ignore[assignment]
    pre = pre_series.dropna().values
    post = post_series.dropna().values

    if len(pre) < 2 or len(post) < 2:
        return StatisticalTest(
            test="Mann-Whitney U",
            u_stat=None,
            p_value=None,
            effect_size=None,
            is_significant=None,
            pre_n=len(pre),
            post_n=len(post),
        )

    u_stat, p_value = stats.mannwhitneyu(pre, post, alternative="two-sided")
    effect_size = calculate_rank_biserial(u_stat, len(pre), len(post))

    return StatisticalTest(
        test="Mann-Whitney U",
        u_stat=round(float(u_stat), 2),
        p_value=round(float(p_value), 4),
        effect_size=round(float(effect_size), 4),
        is_significant=p_value < alpha,  # type: ignore[operator]
        pre_n=len(pre),
        post_n=len(post),
    )


def auto_test_pre_post(
    df: pd.DataFrame,
    value_col: str,
    breakpoint: str = PRIMARY_BREAKPOINT,
    alpha: float = 0.05,
) -> StatisticalTest:
    """Automatically choose appropriate test based on normality.

    Uses t-test if both groups are normal, Mann-Whitney U otherwise.

    Args:
        df: DataFrame with 'month' column and value column
        value_col: Column to test
        breakpoint: YYYY-MM format breakpoint
        alpha: Significance level

    Returns:
        StatisticalTest with test results and normality info
    """
    pre_series: pd.Series = df[df["month"] < breakpoint][value_col]  # type: ignore[assignment]
    post_series: pd.Series = df[df["month"] >= breakpoint][value_col]  # type: ignore[assignment]
    pre = pre_series.dropna().values
    post = post_series.dropna().values

    pre_normal = test_normality(pre, alpha)  # type: ignore[arg-type]
    post_normal = test_normality(post, alpha)  # type: ignore[arg-type]

    both_normal = pre_normal.is_normal and post_normal.is_normal

    if both_normal:
        result = ttest_pre_post(df, value_col, breakpoint, alpha)
    else:
        result = mannwhitney_pre_post(df, value_col, breakpoint, alpha)

    # Add normality info to the result using model_copy
    return result.model_copy(
        update={
            "pre_normal": pre_normal.is_normal,
            "post_normal": post_normal.is_normal,
        }
    )


def calculate_slope_change(
    df: pd.DataFrame,
    value_col: str,
    breakpoint: str = PRIMARY_BREAKPOINT,
) -> SlopeAnalysis:
    """Calculate and compare linear trend slopes before/after breakpoint.

    Args:
        df: DataFrame with 'month' column and value column
        value_col: Column to analyze
        breakpoint: YYYY-MM format breakpoint

    Returns:
        SlopeAnalysis with pre_slope, post_slope, slope_delta, slope_change_pct
    """
    if "month" not in df.columns or value_col not in df.columns:
        raise ValueError(f"DataFrame must have 'month' and '{value_col}' columns")

    df = df.sort_values("month").copy()

    # Convert months to numeric index
    df["month_idx"] = range(len(df))

    pre_df: pd.DataFrame = df[df["month"] < breakpoint]  # type: ignore[assignment]
    post_df: pd.DataFrame = df[df["month"] >= breakpoint]  # type: ignore[assignment]

    def calc_slope(subset_df: pd.DataFrame) -> float | None:
        if len(subset_df) < 2:
            return None
        x = subset_df["month_idx"].values
        y_series: pd.Series = subset_df[value_col]  # type: ignore[assignment]
        y = y_series.dropna().values
        if len(y) < 2:
            return None
        slope, _, _, _, _ = stats.linregress(x[: len(y)], y)
        return float(slope)  # type: ignore[arg-type]

    pre_slope = calc_slope(pre_df)
    post_slope = calc_slope(post_df)

    if pre_slope is not None and post_slope is not None:
        slope_delta = post_slope - pre_slope
        slope_change_pct = (
            (slope_delta / abs(pre_slope) * 100) if pre_slope != 0 else None
        )
    else:
        slope_delta = None
        slope_change_pct = None

    trend_direction = None
    if slope_delta is not None:
        trend_direction = "accelerating" if slope_delta > 0 else "decelerating"

    return SlopeAnalysis(
        pre_slope=round(pre_slope, 4) if pre_slope is not None else None,
        post_slope=round(post_slope, 4) if post_slope is not None else None,
        slope_delta=round(slope_delta, 4) if slope_delta is not None else None,
        slope_change_pct=(
            round(slope_change_pct, 1) if slope_change_pct is not None else None
        ),
        trend_direction=trend_direction,
    )


def run_full_analysis(
    repo_id: int,
    commits_df: pd.DataFrame,
    prs_df: pd.DataFrame,
    issues_df: pd.DataFrame | None = None,
    breakpoint: str = PRIMARY_BREAKPOINT,
    releases_df: pd.DataFrame | None = None,
) -> dict[str, MetricAnalysis | int]:
    """Run complete statistical analysis for a single repository.

    Args:
        repo_id: Repository ID
        commits_df: DataFrame from get_commits_df()
        prs_df: DataFrame from get_prs_df()
        issues_df: Optional DataFrame from get_issues_df()
        breakpoint: YYYY-MM format breakpoint
        releases_df: Optional DataFrame from get_releases_df()

    Returns:
        Dict with repo_id and MetricAnalysis for each metric
    """
    from src.analytics.derived_metrics import calculate_lines_per_commit

    results: dict[str, MetricAnalysis | int] = {"repo_id": repo_id}

    # Add derived metrics to commits_df
    commits_with_derived = commits_df.copy()
    if not commits_df.empty:
        commits_with_derived["lines_per_commit"] = calculate_lines_per_commit(
            commits_df
        ).values

    # Commit metrics
    metrics_to_test = [
        ("commits", commits_with_derived, "commit_count"),
        ("unique_authors", commits_with_derived, "unique_authors"),
        ("lines_added", commits_with_derived, "lines_added"),
        ("lines_deleted", commits_with_derived, "lines_deleted"),
        ("lines_per_commit", commits_with_derived, "lines_per_commit"),
    ]

    # PR metrics
    if not prs_df.empty:
        metrics_to_test.extend(
            [
                ("prs_opened", prs_df, "opened_count"),
                ("prs_merged", prs_df, "merged_count"),
                ("pr_merge_time", prs_df, "avg_time_to_merge_days"),
                ("first_timer_prs", prs_df, "first_time_contributor_prs"),
                ("first_timer_merged", prs_df, "first_time_contributor_merged"),
            ]
        )

    # Issue metrics
    if issues_df is not None and not issues_df.empty:
        metrics_to_test.extend(
            [
                ("issues_opened", issues_df, "opened_count"),
                ("issues_closed", issues_df, "closed_count"),
                ("issue_close_time", issues_df, "avg_time_to_close_days"),
            ]
        )

    # Release metrics
    if releases_df is not None and not releases_df.empty:
        release_freq = calculate_release_frequency(releases_df)
        if not release_freq.empty:
            metrics_to_test.extend(
                [
                    ("releases", release_freq, "release_count"),
                    ("days_since_release", release_freq, "avg_days_since_last"),
                ]
            )

    for metric_name, df, col in metrics_to_test:
        if col not in df.columns:
            continue

        # Pre/post means
        means = calculate_pre_post_means(df, col, breakpoint)

        # Statistical test
        test_result = auto_test_pre_post(df, col, breakpoint)

        # Slope analysis
        slope = calculate_slope_change(df, col, breakpoint)

        results[metric_name] = MetricAnalysis(
            pre_mean=means.pre_mean,
            post_mean=means.post_mean,
            delta=means.delta,
            pct_change=means.pct_change,
            test=test_result.test,
            p_value=test_result.p_value,
            effect_size=test_result.effect_size,
            is_significant=test_result.is_significant,
            pre_slope=slope.pre_slope,
            post_slope=slope.post_slope,
            trend_direction=slope.trend_direction,
        )

    return results


def aggregate_cohort_results(results_list: list[dict]) -> pd.DataFrame:
    """Aggregate statistical results across multiple repositories.

    Args:
        results_list: List of dicts from run_full_analysis()

    Returns:
        DataFrame with one row per repo, columns for each metric's stats
    """
    rows = []
    for result in results_list:
        row = {"repo_id": result["repo_id"]}
        for metric_name, metric_data in result.items():
            if metric_name == "repo_id":
                continue
            # Handle both Pydantic models and plain dicts
            if hasattr(metric_data, "model_dump"):
                # Pydantic model - convert to dict
                data_dict = metric_data.model_dump()
            elif isinstance(metric_data, dict):
                data_dict = metric_data
            else:
                continue
            for stat_name, stat_value in data_dict.items():
                row[f"{metric_name}_{stat_name}"] = stat_value
        rows.append(row)

    return pd.DataFrame(rows)


def summarize_significant_findings(
    cohort_df: pd.DataFrame,
    alpha: float = 0.05,
) -> pd.DataFrame:
    """Extract statistically significant findings from cohort results.

    Args:
        cohort_df: DataFrame from aggregate_cohort_results()
        alpha: Significance level

    Returns:
        DataFrame with significant findings sorted by effect size
    """
    findings = []

    # Find all p_value columns
    p_cols = [c for c in cohort_df.columns if c.endswith("_p_value")]

    for p_col in p_cols:
        metric = p_col.replace("_p_value", "")
        effect_col = f"{metric}_effect_size"
        delta_col = f"{metric}_delta"
        pct_col = f"{metric}_pct_change"

        if effect_col not in cohort_df.columns:
            continue

        # Filter significant results
        sig_mask = cohort_df[p_col] < alpha
        sig_repos = cohort_df[sig_mask]

        for _, row in sig_repos.iterrows():
            findings.append(
                {
                    "repo_id": row["repo_id"],
                    "metric": metric,
                    "p_value": row[p_col],
                    "effect_size": row[effect_col],
                    "delta": row.get(delta_col),
                    "pct_change": row.get(pct_col),
                }
            )

    findings_df = pd.DataFrame(findings)
    if not findings_df.empty:
        findings_df = findings_df.sort_values("effect_size", key=abs, ascending=False)

    return findings_df


def calculate_correlation_matrix(
    commits_df: pd.DataFrame,
    prs_df: pd.DataFrame,
    issues_df: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Calculate correlation matrix between AI mentions and other metrics.

    Args:
        commits_df: DataFrame from get_commits_df()
        prs_df: DataFrame from get_prs_df()
        issues_df: Optional DataFrame from get_issues_df()

    Returns:
        DataFrame with correlation matrix
    """
    # Merge data on month
    ai_df = calculate_ai_mention_rate(commits_df, prs_df)

    merged = ai_df[["month", "ai_mention_rate", "ai_mentions"]].copy()

    # Add commit metrics
    commit_cols = ["commit_count", "unique_authors", "lines_added"]
    for col in commit_cols:
        if col in commits_df.columns:
            merged = merged.merge(commits_df[["month", col]], on="month", how="left")

    # Add PR metrics
    if not prs_df.empty:
        pr_cols = ["merged_count", "avg_time_to_merge_days"]
        for col in pr_cols:
            if col in prs_df.columns:
                merged = merged.merge(prs_df[["month", col]], on="month", how="left")

    # Add issue metrics
    if issues_df is not None and not issues_df.empty:
        issue_cols = ["opened_count", "closed_count", "avg_time_to_close_days"]
        for col in issue_cols:
            if col in issues_df.columns:
                temp: pd.DataFrame = issues_df[["month", col]].copy()  # type: ignore[assignment]
                temp = temp.rename(columns={col: f"issues_{col}"})  # type: ignore[arg-type]
                merged = merged.merge(temp, on="month", how="left")

    # Calculate correlation matrix (exclude month column)
    numeric_cols = merged.select_dtypes(include=[np.number]).columns
    corr_result: pd.DataFrame = merged[numeric_cols].corr()  # type: ignore[assignment]
    return corr_result


def calculate_ai_correlation_summary(
    commits_df: pd.DataFrame,
    prs_df: pd.DataFrame,
    issues_df: pd.DataFrame | None = None,
) -> dict:
    """Calculate correlations specifically between AI mentions and key metrics.

    Args:
        commits_df: DataFrame from get_commits_df()
        prs_df: DataFrame from get_prs_df()
        issues_df: Optional DataFrame from get_issues_df()

    Returns:
        Dict with correlation coefficients and p-values
    """
    corr_matrix = calculate_correlation_matrix(commits_df, prs_df, issues_df)

    if "ai_mention_rate" not in corr_matrix.columns:
        return {}

    ai_corrs: pd.Series = corr_matrix["ai_mention_rate"].drop(  # type: ignore[assignment]
        ["ai_mention_rate", "ai_mentions"], errors="ignore"
    )

    results: dict = {}
    for metric, corr in ai_corrs.items():
        if pd.notna(corr):  # type: ignore[arg-type]
            # Interpret correlation strength
            abs_corr = abs(corr)
            if abs_corr < 0.1:
                strength = "negligible"
            elif abs_corr < 0.3:
                strength = "weak"
            elif abs_corr < 0.5:
                strength = "moderate"
            elif abs_corr < 0.7:
                strength = "strong"
            else:
                strength = "very strong"

            direction = "positive" if corr > 0 else "negative"
            results[metric] = {
                "correlation": round(corr, 4),
                "strength": strength,
                "direction": direction,
                "interpretation": f"{strength} {direction}",
            }

    return results


def detect_seasonality(
    df: pd.DataFrame,
    value_col: str,
    period: int = 12,
) -> SeasonalityResult:
    """Detect seasonality patterns in time series data.

    Args:
        df: DataFrame with 'month' column
        value_col: Column to analyze
        period: Expected period (12 for annual)

    Returns:
        SeasonalityResult with seasonality metrics
    """
    if value_col not in df.columns or len(df) < period * 2:
        return SeasonalityResult(has_seasonality=None, seasonal_strength=None)

    val_series: pd.Series = df[value_col]  # type: ignore[assignment]
    values = val_series.dropna().values

    if len(values) < period * 2:
        return SeasonalityResult(has_seasonality=None, seasonal_strength=None)

    # Calculate autocorrelation at the seasonal lag
    if len(values) > period:
        # Simple autocorrelation calculation
        mean = np.mean(values)  # type: ignore[arg-type]
        var = np.var(values)  # type: ignore[arg-type]
        if var == 0:
            return SeasonalityResult(has_seasonality=False, seasonal_strength=0.0)

        n = len(values)
        autocorr = np.sum((values[:-period] - mean) * (values[period:] - mean)) / (
            (n - period) * var
        )

        # Calculate monthly averages to check for patterns
        df_copy = df.copy()
        df_copy["month_num"] = df_copy["month"].str[-2:].astype(int)
        monthly_avg: pd.Series = df_copy.groupby("month_num")[value_col].mean()  # type: ignore[assignment]
        monthly_std = monthly_avg.std()
        overall_std = df[value_col].std()

        # Seasonal strength: ratio of monthly variation to overall variation
        seasonal_strength = monthly_std / overall_std if overall_std > 0 else 0

        return SeasonalityResult(
            has_seasonality=bool(autocorr > 0.3),
            seasonal_strength=round(float(seasonal_strength), 4),
            autocorrelation=round(float(autocorr), 4),
            peak_month=int(monthly_avg.idxmax()),  # type: ignore[arg-type]
            trough_month=int(monthly_avg.idxmin()),  # type: ignore[arg-type]
        )

    return SeasonalityResult(has_seasonality=None, seasonal_strength=None)


def analyze_seasonality_cohort(
    all_commits: dict,
    repo_names: dict,
) -> pd.DataFrame:
    """Analyze seasonality patterns across all repos.

    Args:
        all_commits: Dict of repo_id -> commits DataFrame
        repo_names: Dict of repo_id -> repo name

    Returns:
        DataFrame with seasonality analysis per repo
    """
    results = []

    for repo_id, commits_df in all_commits.items():
        repo_name = repo_names.get(repo_id, str(repo_id))
        seasonality = detect_seasonality(commits_df, "commit_count")

        results.append(
            {
                "repo": repo_name.split("/")[-1]
                if "/" in str(repo_name)
                else repo_name,
                "has_seasonality": seasonality.has_seasonality,
                "seasonal_strength": seasonality.seasonal_strength,
                "autocorrelation": seasonality.autocorrelation,
                "peak_month": seasonality.peak_month,
                "trough_month": seasonality.trough_month,
            }
        )

    return pd.DataFrame(results)
