"""Repo Explorer page - Single repository deep-dive."""

import streamlit as st

from dashboard.components.charts import (
    create_time_series_chart,
    render_chart,
)
from dashboard.components.filters import (
    breakpoint_selector,
    cluster_filter,
    metric_selector,
    repo_selector,
)
from dashboard.components.kpi_cards import render_pre_post_comparison
from src.analytics import (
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


def render() -> None:
    """Render the repo explorer page."""
    st.header("Repository Explorer")

    # Sidebar filters
    with st.sidebar:
        st.subheader("Filters")
        cluster = cluster_filter()
        repo_id = repo_selector(cluster_filter_value=cluster)
        breakpoint = breakpoint_selector()
        metric = metric_selector()

    if repo_id is None:
        st.info("Select a repository from the sidebar to explore.")
        return

    # Load data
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
        pre_value=delta["pre_mean"],
        post_value=delta["post_mean"],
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
    analysis = analyze_repo(repo_data, breakpoint)

    if metric in analysis:
        metric_analysis = analysis[metric]
        col1, col2, col3 = st.columns(3)
        with col1:
            st.metric(
                "Test Used",
                metric_analysis.get("test", "N/A"),
            )
        with col2:
            p_val = metric_analysis.get("p_value")
            significant = "✅ Yes" if p_val and p_val < 0.05 else "❌ No"
            st.metric(
                "Significant (α=0.05)",
                significant,
                delta=f"p={p_val:.4f}" if p_val else None,
            )
        with col3:
            effect = metric_analysis.get("effect_size")
            st.metric(
                "Effect Size",
                f"{effect:.3f}" if effect else "N/A",
            )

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
