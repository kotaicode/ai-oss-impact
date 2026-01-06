"""Repo Explorer page - Single repository deep-dive or multi-repo comparison."""

import pandas as pd
import streamlit as st

from dashboard.components.charts import (
    create_comparison_chart,
    create_time_series_chart,
    render_chart,
)
from dashboard.components.export import csv_download_button, permalink_display
from dashboard.components.filters import (
    cluster_multiselect,
    metric_selector,
    repo_multiselect,
)
from dashboard.components.kpi_cards import render_pre_post_comparison
from src.analytics import (
    get_comparison_data,
    get_metric_time_series,
    get_pre_post_delta,
    get_repo_summary,
    load_repo_data,
)
from src.analytics.repo_analytics import (
    analyze_repo,
    get_ai_mention_rate,
    get_contributor_growth,
)
from src.config import PRIMARY_BREAKPOINT


def render() -> None:
    """Render the repo explorer page."""
    st.markdown(
        """
        Dive deep into individual repositories or compare multiple repos side-by-side.
        Select a **metric** to see how it changed over time, with the breakpoint
        marked on the chart.
        """
    )

    # Sidebar filters
    with st.sidebar:
        st.subheader("Filters")
        clusters = cluster_multiselect()
        repo_ids = repo_multiselect(cluster_filter_value=clusters)
        metric = metric_selector()

    # Use global breakpoint from timeline
    breakpoint = st.session_state.get("breakpoint", PRIMARY_BREAKPOINT)

    if not repo_ids:
        st.info("Select one or more repositories from the sidebar to explore.")
        return

    # Route to appropriate view
    if len(repo_ids) == 1:
        render_single_repo(repo_ids[0], breakpoint, metric)
    else:
        render_comparison(repo_ids, breakpoint, metric)


def render_single_repo(repo_id: int, breakpoint: str, metric: str) -> None:
    """Render detailed single-repo view."""
    with st.spinner("Loading repository data..."):
        repo_data = load_repo_data(repo_id)

    if repo_data is None:
        st.error("Could not load repository data.")
        return

    # Repository header
    st.subheader(f"📦 {repo_data.full_name}")
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric("Cluster", repo_data.cluster)
    with col2:
        st.metric("Language", repo_data.language or "N/A")
    with col3:
        st.metric("Stars", f"{repo_data.stars:,}")
    with col4:
        summary = get_repo_summary(repo_data, breakpoint)
        st.metric("Contributors", f"{summary.total_contributors:,}")

    st.markdown("---")

    # Pre/Post comparison
    st.subheader("Pre/Post AI Era Comparison")
    delta = get_pre_post_delta(repo_data, metric, breakpoint)
    render_pre_post_comparison(
        pre_value=delta.pre_mean,
        post_value=delta.post_mean,
        metric_name=metric.replace("_", " ").title(),
    )

    # Time series chart
    st.subheader(f"{metric.replace('_', ' ').title()} Over Time")
    ts = get_metric_time_series(repo_data, metric)
    if not ts.empty:
        fig = create_time_series_chart(
            ts,
            y_col="value",
            title=f"{metric.replace('_', ' ').title()} - {repo_data.full_name}",
            y_label=metric.replace("_", " ").title(),
            show_breakpoint=True,
            breakpoint=breakpoint,
        )
        render_chart(fig, chart_id="repo_metric_timeseries")
    else:
        st.info(f"No data available for {metric}")

    # Statistical analysis
    st.subheader("Statistical Analysis")
    st.caption(
        "Comparing the selected metric before vs after the breakpoint. "
        "A significant result (✅) means the change is unlikely to be random."
    )
    analysis = analyze_repo(repo_data, breakpoint)

    if metric in analysis:
        metric_analysis = analysis[metric]
        col1, col2, col3 = st.columns(3)
        with col1:
            st.metric(
                "Test Used",
                metric_analysis.test or "N/A",
            )
        with col2:
            p_val = metric_analysis.p_value
            significant = "✅ Yes" if p_val and p_val < 0.05 else "❌ No"
            st.metric(
                "Significant (α=0.05)",
                significant,
                delta=f"p={p_val:.4f}" if p_val else None,
            )
        with col3:
            effect = metric_analysis.effect_size
            st.metric(
                "Effect Size",
                f"{effect:.3f}" if effect else "N/A",
            )

    # Permalink for this repo view
    permalink_display(label="Share this repo view", key="single_repo_link")

    # Additional insights
    st.markdown("---")
    col1, col2 = st.columns(2)

    with col1:
        st.subheader("AI Mentions")
        ai_df = get_ai_mention_rate(repo_data)
        if not ai_df.empty:
            fig = create_time_series_chart(
                ai_df,
                y_col="ai_mention_rate",
                title="AI Mention Rate (%)",
                y_label="AI Mention Rate (%)",
                show_breakpoint=True,
                breakpoint=breakpoint,
            )
            render_chart(fig, chart_id="repo_ai_mentions")
        else:
            st.info("No AI mention data available")

    with col2:
        st.subheader("Contributor Growth")
        growth_df = get_contributor_growth(repo_data)
        if not growth_df.empty:
            fig = create_time_series_chart(
                growth_df,
                y_col="cumulative_contributors",
                title="Cumulative Contributors",
                y_label="Contributors",
                show_breakpoint=True,
                breakpoint=breakpoint,
            )
            render_chart(fig, chart_id="repo_contributor_growth")
        else:
            st.info("No contributor data available")


def render_comparison(repo_ids: list[int], breakpoint: str, metric: str) -> None:
    """Render multi-repo comparison view."""
    st.subheader(f"Comparing {len(repo_ids)} Repositories")

    # Load all repo data for summary table
    with st.spinner("Loading repository data..."):
        repos_data = []
        for repo_id in repo_ids:
            repo_data = load_repo_data(repo_id)
            if repo_data:
                repos_data.append(repo_data)

    if not repos_data:
        st.error("Could not load repository data.")
        return

    # Summary table
    summary_rows = []
    for repo_data in repos_data:
        delta = get_pre_post_delta(repo_data, metric, breakpoint)
        analysis = analyze_repo(repo_data, breakpoint)

        effect_size = None
        p_value = None
        if metric in analysis:
            effect_size = analysis[metric].effect_size
            p_value = analysis[metric].p_value

        summary_rows.append(
            {
                "Repository": repo_data.full_name.split("/")[-1],
                "Cluster": repo_data.cluster,
                "Stars": repo_data.stars,
                "Pre Mean": round(delta.pre_mean, 2) if delta.pre_mean else None,
                "Post Mean": round(delta.post_mean, 2) if delta.post_mean else None,
                "% Change": round(delta.pct_change, 1) if delta.pct_change else None,
                "Effect Size": round(effect_size, 3) if effect_size else None,
                "p-value": round(p_value, 4) if p_value else None,
                "Significant": "✅" if p_value and p_value < 0.05 else "❌",
            }
        )

    summary_df = pd.DataFrame(summary_rows)
    st.dataframe(summary_df, use_container_width=True, hide_index=True)

    # Export options
    col1, col2 = st.columns([1, 3])
    with col1:
        csv_download_button(
            summary_df,
            filename=f"repo_comparison_{metric}",
            label="Export Comparison",
            key="comparison_csv",
        )
    with col2:
        permalink_display(label="Share this view", key="comparison_link")

    st.markdown("---")

    # Comparison chart
    st.subheader(f"{metric.replace('_', ' ').title()} Comparison")
    comparison_data = get_comparison_data(repo_ids, metric)

    if comparison_data:
        fig = create_comparison_chart(
            comparison_data,
            y_col="value",
            title=f"{metric.replace('_', ' ').title()} - All Selected Repos",
            y_label=metric.replace("_", " ").title(),
            show_breakpoint=True,
            breakpoint=breakpoint,
        )
        render_chart(fig, chart_id="comparison_timeseries")
    else:
        st.info(f"No data available for {metric}")

    # AI Mentions comparison
    st.markdown("---")
    st.subheader("AI Mentions Comparison")

    ai_data = []
    for repo_data in repos_data:
        ai_df = get_ai_mention_rate(repo_data)
        if not ai_df.empty:
            ai_data.append((repo_data.full_name, ai_df))

    if ai_data:
        fig = create_comparison_chart(
            ai_data,
            y_col="ai_mention_rate",
            title="AI Mention Rate (%) - All Selected Repos",
            y_label="AI Mention Rate (%)",
            show_breakpoint=True,
            breakpoint=breakpoint,
        )
        render_chart(fig, chart_id="comparison_ai_mentions")
    else:
        st.info("No AI mention data available")
