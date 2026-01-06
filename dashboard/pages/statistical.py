"""Statistical Analysis page - Full statistical exploration."""

import pandas as pd
import streamlit as st

from dashboard.components.charts import (
    create_bar_chart,
    create_heatmap,
    create_scatter_chart,
    render_chart,
)
from dashboard.components.export import csv_download_button, permalink_display
from dashboard.components.filters import (
    alpha_selector,
    metric_selector,
)
from src.analytics import (
    get_effect_size_matrix,
    get_significant_findings,
    load_cohort_data,
)
from src.analytics.cohort_analytics import get_cohort_effect_sizes
from src.analytics.comparison import rank_repos_by_effect_size
from src.config import PRIMARY_BREAKPOINT


@st.cache_data(ttl=3600)
def load_data():
    """Load cohort data with caching (1 hour TTL for read-only data)."""
    return load_cohort_data()


def render() -> None:
    """Render the statistical analysis page."""
    # Intro explanation
    st.markdown(
        """
        This page helps you understand whether the changes we observe in development
        patterns are **real and meaningful**, or just random variation.
        """
    )

    # Quick reference
    st.info(
        "**Quick guide:** Effect size (Cohen's d) measures *how big* the change is "
        "(|d| ≥ 0.8 = large). p-value tells us *confidence* it's real (p < 0.05 = significant)."
    )

    # Sidebar filters
    with st.sidebar:
        st.subheader("Configuration")
        alpha = alpha_selector()
        metric = metric_selector()

    # Use global breakpoint from timeline
    breakpoint = st.session_state.get("breakpoint", PRIMARY_BREAKPOINT)

    # Load data
    with st.spinner("Loading data..."):
        cohort_data = load_data()

    if not cohort_data:
        st.warning("No data available.")
        return

    # Tabs for different views
    tab1, tab2, tab3 = st.tabs(
        ["Effect Sizes", "Significant Findings", "Distributions"]
    )

    with tab1:
        render_effect_sizes(cohort_data, breakpoint, metric)

    with tab2:
        render_significant_findings(cohort_data, breakpoint, alpha)

    with tab3:
        render_distributions(cohort_data, breakpoint, metric)


def render_effect_sizes(
    cohort_data: dict,
    breakpoint: str,
    metric: str,
) -> None:
    """Render effect size analysis."""
    st.subheader("Effect Size Overview")
    st.markdown(
        """
        This table shows the **average magnitude of change** for each metric across all
        repositories. "Large Positive" means repos where the metric increased significantly
        after the breakpoint; "Large Negative" means it decreased significantly.
        """
    )

    # Cohort-level effect sizes
    effect_summary = get_cohort_effect_sizes(cohort_data, breakpoint)

    if effect_summary:
        summary_data = []
        for m, stats in effect_summary.items():
            summary_data.append(
                {
                    "Metric": m,
                    "Mean Effect": stats["mean_effect"],
                    "Median Effect": stats["median_effect"],
                    "Large Positive": stats["large_positive"],
                    "Large Negative": stats["large_negative"],
                    "Repos": stats["total_repos"],
                }
            )

        summary_df = pd.DataFrame(summary_data)
        st.dataframe(summary_df, use_container_width=True, hide_index=True)

        # Export options
        col1, col2 = st.columns([1, 3])
        with col1:
            csv_download_button(
                summary_df,
                filename="effect_size_summary",
                label="Export Summary",
                key="effect_summary_csv",
            )
        with col2:
            permalink_display(label="Share this view", key="effect_summary_link")

    # Effect size matrix heatmap
    st.subheader("Effect Size Heatmap")
    st.markdown(
        """
        The heatmap below shows effect sizes for each repository (rows) and metric (columns).
        **Blue = increase** after breakpoint, **Red = decrease**. Darker colors mean larger changes.
        """
    )

    effect_matrix = get_effect_size_matrix(cohort_data, breakpoint)
    if not effect_matrix.empty:
        metrics = [
            c for c in effect_matrix.columns if c not in ["repo_id", "repo_name"]
        ]
        if metrics:
            heatmap_data = []
            for _, row in effect_matrix.iterrows():
                repo_short = str(row["repo_name"]).split("/")[-1]
                for m in metrics:
                    val = row.get(m)
                    if val is not None:
                        heatmap_data.append(
                            {"repo": repo_short, "metric": m, "effect_size": val}
                        )

            if heatmap_data:
                heatmap_df = pd.DataFrame(heatmap_data)
                fig = create_heatmap(
                    heatmap_df,
                    x_col="metric",
                    y_col="repo",
                    value_col="effect_size",
                    title="Effect Sizes (Cohen's d)",
                )
                render_chart(fig, chart_id="stat_effect_heatmap")

    # Ranking by selected metric
    st.subheader(f"Rankings by {metric.replace('_', ' ').title()}")
    ranking = rank_repos_by_effect_size(cohort_data, metric, breakpoint=breakpoint)

    if not ranking.empty:
        ranking_display = ranking[
            ["rank", "repo_name", "cluster", "effect_size", "p_value", "pct_change"]
        ].copy()
        ranking_display.columns = [
            "Rank",
            "Repository",
            "Cluster",
            "Effect Size",
            "p-value",
            "% Change",
        ]

        # Add significance indicator
        p_col: pd.Series = ranking_display["p-value"]  # type: ignore[assignment]
        ranking_display["Significant"] = p_col.apply(
            lambda x: "✅" if x < 0.05 else "❌"
        )

        st.dataframe(ranking_display, use_container_width=True, hide_index=True)

        # Export
        csv_download_button(
            ranking_display,
            filename=f"rankings_{metric}",
            label="Export Rankings",
            key="rankings_csv",
        )


def render_significant_findings(
    cohort_data: dict,
    breakpoint: str,
    alpha: float,
) -> None:
    """Render significant findings."""
    st.subheader(f"Significant Findings (α = {alpha})")
    st.markdown(
        f"""
        These are the changes we're confident are **real, not random**.
        With α = {alpha}, we're saying: "Show me changes that have less than
        a {int(alpha * 100)}% probability of being due to chance."
        """
    )

    findings = get_significant_findings(cohort_data, alpha=alpha, breakpoint=breakpoint)

    if findings.empty:
        st.info(f"No significant findings at α = {alpha}")
        return

    # Summary stats
    col1, col2, col3 = st.columns(3)
    with col1:
        st.metric("Total Significant", len(findings))
    with col2:
        positive = (findings["effect_size"] > 0).sum()
        st.metric("Positive Effects", positive)
    with col3:
        negative = (findings["effect_size"] < 0).sum()
        st.metric("Negative Effects", negative)

    # Bar chart of findings by metric
    metric_counts = findings.groupby("metric").size().reset_index(name="count")  # type: ignore[call-overload]
    fig = create_bar_chart(
        metric_counts.sort_values("count", ascending=False),
        x_col="metric",
        y_col="count",
        title="Significant Findings by Metric",
    )
    render_chart(fig, chart_id="stat_findings_by_metric")

    # Full table
    st.subheader("All Significant Findings")
    display_df = findings.copy()
    if "repo_name" in display_df.columns:
        display_df["repo_short"] = display_df["repo_name"].apply(
            lambda x: x.split("/")[-1] if "/" in str(x) else str(x)
        )
        display_df = display_df[
            ["repo_short", "metric", "effect_size", "p_value", "pct_change"]
        ]
        display_df.columns = [
            "Repository",
            "Metric",
            "Effect Size",
            "p-value",
            "% Change",
        ]
    st.dataframe(display_df, use_container_width=True, hide_index=True)

    # Export options
    col1, col2 = st.columns([1, 3])
    with col1:
        csv_download_button(
            display_df,
            filename=f"significant_findings_alpha{alpha}",
            label="Export Findings",
            key="findings_csv",
        )
    with col2:
        permalink_display(label="Share this view", key="findings_link")


def render_distributions(
    cohort_data: dict,
    breakpoint: str,
    metric: str,
) -> None:
    """Render distribution analysis."""
    st.subheader("Effect Size Distribution")
    st.markdown(
        """
        This view shows how effect sizes are distributed across all repositories
        for the selected metric. It helps identify **outliers** — repos that changed
        much more (or less) than others.
        """
    )

    effect_matrix = get_effect_size_matrix(cohort_data, breakpoint)

    if effect_matrix.empty or metric not in effect_matrix.columns:
        st.info(f"No data for {metric}")
        return

    effect_values = effect_matrix[metric].dropna()

    if len(effect_values) == 0:
        st.info(f"No effect size data for {metric}")
        return

    # Basic stats
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric("Mean", f"{effect_values.mean():.3f}")
    with col2:
        st.metric("Median", f"{effect_values.median():.3f}")
    with col3:
        st.metric("Std Dev", f"{effect_values.std():.3f}")
    with col4:
        st.metric("Range", f"[{effect_values.min():.2f}, {effect_values.max():.2f}]")

    # Scatter plot of effect sizes
    scatter_data: pd.DataFrame = effect_matrix[["repo_name", metric]].dropna().copy()  # type: ignore[assignment]
    repo_col: pd.Series = scatter_data["repo_name"]  # type: ignore[assignment]
    scatter_data["repo_short"] = repo_col.apply(lambda x: x.split("/")[-1])

    fig = create_scatter_chart(
        scatter_data,  # type: ignore[arg-type]
        x_col="repo_short",
        y_col=metric,
        title=f"Effect Size Distribution - {metric.replace('_', ' ').title()}",
        hover_name="repo_name",
    )
    fig.add_hline(y=0, line_dash="dash", line_color="gray")
    fig.add_hline(y=0.8, line_dash="dot", line_color="green", annotation_text="Large +")
    fig.add_hline(y=-0.8, line_dash="dot", line_color="red", annotation_text="Large -")
    render_chart(fig, chart_id="stat_effect_distribution")
