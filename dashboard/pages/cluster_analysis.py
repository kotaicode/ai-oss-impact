"""Cluster Analysis page - Within and across cluster comparisons."""

import pandas as pd
import streamlit as st

from dashboard.components.charts import (
    create_bar_chart,
    create_multi_line_chart,
    render_chart,
)
from dashboard.components.filters import (
    cluster_filter,
    metric_selector,
)
from src.analytics import (
    aggregate_metric_by_cluster,
    get_cluster_summaries,
    load_cohort_data,
)
from src.analytics.comparison import (
    compare_clusters,
    get_time_series_comparison,
    rank_repos_by_metric,
)
from src.config import PRIMARY_BREAKPOINT


@st.cache_data(ttl=3600)
def load_data():
    """Load all cohort data with caching (1 hour TTL for read-only data)."""
    return load_cohort_data()


def render() -> None:
    """Render the cluster analysis page."""
    from dashboard.url_state import sync_to_url

    st.markdown(
        """
        Repositories are grouped into **clusters** by technology (e.g., *js-frontend*,
        *python-data*, *devops-infra*). Compare repos within a cluster, or see how
        different clusters compare to each other.
        """
    )

    # Get default view mode from session state (may have been set from URL)
    default_view = st.session_state.get("view_mode", "Within Cluster")
    view_options = ["Within Cluster", "Across Clusters"]
    default_index = (
        view_options.index(default_view) if default_view in view_options else 0
    )

    def on_view_change() -> None:
        """Sync view mode to URL."""
        sync_to_url()

    # View mode selection
    view_mode = st.radio(
        "View Mode",
        view_options,
        index=default_index,
        horizontal=True,
        key="view_mode",
        on_change=on_view_change,
    )

    # Sidebar filters
    with st.sidebar:
        st.subheader("Filters")
        metric = metric_selector()

    # Use global breakpoint from timeline
    breakpoint = st.session_state.get("breakpoint", PRIMARY_BREAKPOINT)

    # Load data
    with st.spinner("Loading data..."):
        cohort_data = load_data()

    if not cohort_data:
        st.warning("No data available.")
        return

    if view_mode == "Within Cluster":
        render_within_cluster(cohort_data, breakpoint, metric)
    else:
        render_across_clusters(cohort_data, breakpoint, metric)


def render_within_cluster(
    cohort_data: dict,
    breakpoint: str,
    metric: str,
) -> None:
    """Render within-cluster comparison view."""
    st.caption(
        "Compare repositories that share similar technology stacks. "
        "Are some repos in the cluster changing more than others?"
    )

    # Cluster selector
    cluster = cluster_filter(include_all=False, key="within_cluster")

    if cluster is None:
        st.info("Select a cluster from the sidebar.")
        return

    # Filter repos by cluster
    cluster_repos = {k: v for k, v in cohort_data.items() if v.cluster == cluster}

    if not cluster_repos:
        st.warning(f"No repos found in cluster: {cluster}")
        return

    # Cluster summary
    summaries = get_cluster_summaries(cohort_data)
    cluster_summary = summaries.get(cluster, {})

    st.subheader(f"Cluster: {cluster}")
    col1, col2, col3 = st.columns(3)
    with col1:
        st.metric("Repositories", cluster_summary.get("repo_count", 0))
    with col2:
        st.metric("Total Commits", f"{cluster_summary.get('total_commits', 0):,}")
    with col3:
        st.metric(
            "Total Contributors", f"{cluster_summary.get('total_contributors', 0):,}"
        )

    st.markdown("---")

    # Time series comparison
    st.subheader(f"{metric.replace('_', ' ').title()} Comparison")
    repos_list = list(cluster_repos.values())
    comparison_df = get_time_series_comparison(repos_list, metric)

    if not comparison_df.empty:
        fig = create_multi_line_chart(
            comparison_df,
            x_col="month",
            title=f"{metric.replace('_', ' ').title()} by Repository",
            y_label=metric.replace("_", " ").title(),
            show_breakpoint=True,
            breakpoint=breakpoint,
        )
        render_chart(fig, chart_id="cluster_within_timeseries")

    # Ranking within cluster
    st.subheader("Repository Ranking")
    ranking = rank_repos_by_metric(
        cluster_repos, metric, period="post", breakpoint=breakpoint
    )

    if not ranking.empty:
        ranking_display = ranking[["rank", "repo_name", "value"]].copy()
        ranking_display.columns = [
            "Rank",
            "Repository",
            f"{metric.replace('_', ' ').title()} (Post-AI Era)",
        ]
        st.dataframe(ranking_display, use_container_width=True, hide_index=True)


def render_across_clusters(
    cohort_data: dict,
    breakpoint: str,
    metric: str,
) -> None:
    """Render across-clusters comparison view."""
    st.caption(
        "How do different technology categories compare? "
        "See which clusters show the strongest changes for the selected metric."
    )

    st.subheader("Cluster Performance Comparison")

    # Aggregate by cluster
    cluster_agg = aggregate_metric_by_cluster(
        cohort_data,
        metric,
        aggregation="mean",
        breakpoint=breakpoint,
    )

    if cluster_agg.empty:
        st.warning("No aggregation data available.")
        return

    # Pre/Post comparison by cluster
    st.markdown(f"**{metric.replace('_', ' ').title()}** - Mean values by cluster")

    col1, col2 = st.columns(2)

    with col1:
        # Bar chart of post values
        fig = create_bar_chart(
            cluster_agg.sort_values("post_value", ascending=False),
            x_col="cluster",
            y_col="post_value",
            title="Post-AI Era Values by Cluster",
        )
        render_chart(fig, chart_id="cluster_post_values")

    with col2:
        # Bar chart of % change
        change_df = cluster_agg[cluster_agg["pct_change"].notna()].copy()
        if not change_df.empty:
            pct_series: pd.Series = change_df["pct_change"]  # type: ignore[assignment]
            change_df["pct_change_abs"] = pct_series.abs()
            change_df = change_df.sort_values("pct_change", ascending=False)  # type: ignore[call-overload]

            fig = create_bar_chart(
                change_df,
                x_col="cluster",
                y_col="pct_change",
                title="% Change (Pre → Post AI Era)",
            )
            render_chart(fig, chart_id="cluster_pct_change")

    # Cluster comparison selector
    st.markdown("---")
    st.subheader("Head-to-Head Cluster Comparison")

    from dashboard.url_state import sync_to_url

    available_clusters = list(get_cluster_summaries(cohort_data).keys())

    # Get defaults from session state (may have been set from URL)
    default_a = st.session_state.get("cluster_a")
    default_b = st.session_state.get("cluster_b")
    index_a = (
        available_clusters.index(default_a) if default_a in available_clusters else 0
    )

    col1, col2 = st.columns(2)
    with col1:
        cluster_a = st.selectbox(
            "Cluster A",
            available_clusters,
            index=index_a,
            key="cluster_a",
            on_change=sync_to_url,
        )
    with col2:
        filtered_clusters = [c for c in available_clusters if c != cluster_a]
        index_b = (
            filtered_clusters.index(default_b) if default_b in filtered_clusters else 0
        )
        cluster_b = st.selectbox(
            "Cluster B",
            filtered_clusters,
            index=index_b,
            key="cluster_b",
            on_change=sync_to_url,
        )

    if cluster_a and cluster_b:
        comparison = compare_clusters(
            cohort_data, cluster_a, cluster_b, metric, breakpoint
        )

        col1, col2, col3 = st.columns(3)
        with col1:
            a_stats = comparison["a_stats"]
            st.metric(
                f"{cluster_a}",
                f"{a_stats['mean_post']:.1f}" if a_stats["mean_post"] else "N/A",
                delta=f"{a_stats['mean_pct_change']:.1f}%"
                if a_stats["mean_pct_change"]
                else None,
            )
        with col2:
            b_stats = comparison["b_stats"]
            st.metric(
                f"{cluster_b}",
                f"{b_stats['mean_post']:.1f}" if b_stats["mean_post"] else "N/A",
                delta=f"{b_stats['mean_pct_change']:.1f}%"
                if b_stats["mean_pct_change"]
                else None,
            )
        with col3:
            diff = comparison.get("diff")
            st.metric(
                "Difference (B - A)",
                f"{diff:.1f}" if diff is not None else "N/A",
            )

    # Data table
    st.markdown("---")
    st.subheader("Full Cluster Data")
    display_df = cluster_agg.copy()
    display_df.columns = [
        "Cluster",
        "Pre-AI Mean",
        "Post-AI Mean",
        "Delta",
        "% Change",
        "Repos",
    ]
    st.dataframe(display_df, use_container_width=True, hide_index=True)
