"""AI Adoption page - AI mention tracking and analysis."""

import pandas as pd
import streamlit as st

from dashboard.components.charts import (
    create_bar_chart,
    create_heatmap,
    create_multi_line_chart,
    render_chart,
)
from dashboard.components.export import csv_download_button, permalink_display
from src.analytics import load_cohort_data
from src.analytics.cohort_analytics import get_ai_adoption_summary
from src.analytics.repo_analytics import get_ai_mention_rate, get_correlation_with_ai
from src.config import PRIMARY_BREAKPOINT


@st.cache_data(ttl=3600)
def load_data():
    """Load cohort data with caching (1 hour TTL for read-only data)."""
    return load_cohort_data()


def render() -> None:
    """Render the AI adoption page."""
    st.markdown(
        """
        Track how often AI tools are mentioned in commits and PRs across repositories.
        **AI mentions** include keywords like *copilot*, *chatgpt*, *gpt-4*, *claude*,
        *cursor*, and similar terms found in commit messages and PR descriptions.
        """
    )

    # Use global breakpoint from timeline
    breakpoint = st.session_state.get("breakpoint", PRIMARY_BREAKPOINT)

    # Load data
    with st.spinner("Loading data..."):
        cohort_data = load_data()

    if not cohort_data:
        st.warning("No data available.")
        return

    # AI adoption summary
    adoption_df = get_ai_adoption_summary(cohort_data, breakpoint)

    # Top-level KPIs
    st.subheader("AI Adoption Overview")
    st.caption(
        "Comparing AI mention rates before vs after the breakpoint. "
        "Rate = percentage of commits/PRs mentioning AI tools."
    )
    col1, col2, col3, col4 = st.columns(4)

    with col1:
        total_mentions = adoption_df["total_ai_mentions"].sum()
        st.metric("Total AI Mentions", f"{int(total_mentions):,}")

    with col2:
        increasing = (adoption_df["ai_rate_change"] > 0).sum()
        st.metric("Repos with Increase", f"{increasing}/{len(adoption_df)}")

    with col3:
        avg_change = adoption_df["ai_rate_change"].mean()
        st.metric("Avg Rate Change", f"{avg_change:+.3f}%")

    with col4:
        max_change_row = adoption_df.loc[adoption_df["ai_rate_change"].idxmax()]
        max_repo = max_change_row["repo_name"].split("/")[-1]
        st.metric(
            "Top Adopter", max_repo, delta=f"{max_change_row['ai_rate_change']:.2f}%"
        )

    st.markdown("---")

    # Tabs for different views
    tab1, tab2, tab3 = st.tabs(["Rankings", "Time Series", "Correlations"])

    with tab1:
        render_rankings(adoption_df)

    with tab2:
        render_time_series(cohort_data, breakpoint)

    with tab3:
        render_correlations(cohort_data)


def render_rankings(adoption_df: pd.DataFrame) -> None:
    """Render AI adoption rankings."""
    st.caption(
        "Which repositories mention AI tools most often? "
        "And which ones saw the biggest increase after the breakpoint?"
    )
    col1, col2 = st.columns(2)

    with col1:
        st.subheader("Top by Total Mentions")
        top_mentions = adoption_df.nlargest(10, "total_ai_mentions").copy()
        top_mentions["repo_short"] = top_mentions["repo_name"].apply(
            lambda x: x.split("/")[-1]
        )
        fig = create_bar_chart(
            top_mentions,
            x_col="repo_short",
            y_col="total_ai_mentions",
            title="Total AI Mentions by Repository",
        )
        render_chart(fig, chart_id="ai_total_mentions")

    with col2:
        st.subheader("Top by Rate Increase")
        top_increase = adoption_df.nlargest(10, "ai_rate_change").copy()
        top_increase["repo_short"] = top_increase["repo_name"].apply(
            lambda x: x.split("/")[-1]
        )
        fig = create_bar_chart(
            top_increase,
            x_col="repo_short",
            y_col="ai_rate_change",
            title="AI Rate Change (Post - Pre)",
        )
        render_chart(fig, chart_id="ai_rate_increase")

    # Full table
    st.subheader("All Repositories")
    display_df = adoption_df.copy()
    display_df["repo_short"] = display_df["repo_name"].apply(lambda x: x.split("/")[-1])
    display_df = display_df[
        [
            "repo_short",
            "cluster",
            "pre_ai_rate",
            "post_ai_rate",
            "ai_rate_change",
            "total_ai_mentions",
        ]
    ].sort_values("ai_rate_change", ascending=False)  # type: ignore[call-overload]
    display_df.columns = [
        "Repository",
        "Cluster",
        "Pre-AI Rate (%)",
        "Post-AI Rate (%)",
        "Rate Change (%)",
        "Total Mentions",
    ]
    st.dataframe(display_df, use_container_width=True, hide_index=True)

    # Export options
    col1, col2 = st.columns([1, 3])
    with col1:
        csv_download_button(
            display_df,
            filename="ai_adoption_rankings",
            label="Export Rankings",
            key="ai_rankings_csv",
        )
    with col2:
        permalink_display(label="Share this view", key="ai_rankings_link")


def render_time_series(cohort_data: dict, breakpoint: str) -> None:
    """Render AI mention time series."""
    st.subheader("AI Mention Rate Over Time")
    st.caption(
        "How has AI tool usage evolved month by month? "
        "The vertical line marks the breakpoint."
    )

    # Select repos to display
    repo_options = [r.full_name for r in cohort_data.values()]
    selected_repos = st.multiselect(
        "Select repositories",
        options=repo_options,
        default=repo_options[:5],
        max_selections=10,
        key="ai_time_series_repos",
    )

    if not selected_repos:
        st.info("Select repositories to compare.")
        return

    # Gather time series data
    all_data = []
    for repo_data in cohort_data.values():
        if repo_data.full_name not in selected_repos:
            continue

        ai_df = get_ai_mention_rate(repo_data)
        if ai_df.empty:
            continue

        ai_df["repo"] = repo_data.full_name.split("/")[-1]
        all_data.append(ai_df[["month", "ai_mention_rate", "repo"]])

    if not all_data:
        st.warning("No AI mention data for selected repos.")
        return

    combined_df = pd.concat(all_data, ignore_index=True)

    # Pivot for multi-line chart
    pivot_df = combined_df.pivot(
        index="month", columns="repo", values="ai_mention_rate"
    ).reset_index()

    fig = create_multi_line_chart(
        pivot_df,
        x_col="month",
        title="AI Mention Rate (%) Over Time",
        y_label="AI Mention Rate (%)",
        show_breakpoint=True,
        breakpoint=breakpoint,
    )
    render_chart(fig, chart_id="ai_timeseries")


def render_correlations(cohort_data: dict) -> None:
    """Render AI mention correlations."""
    st.subheader("Correlation with AI Mentions")

    st.markdown(
        """
        Do repos that mention AI more also show changes in other metrics?
        **Correlation** measures if two things move together:
        - **+1.0**: Perfect positive — when one goes up, the other always goes up
        - **0**: No relationship
        - **-1.0**: Perfect negative — when one goes up, the other goes down

        Values above **0.3** or below **-0.3** suggest a meaningful relationship.
        """
    )

    # Collect correlations from all repos
    all_corrs = []
    for repo_data in cohort_data.values():
        corr = get_correlation_with_ai(repo_data)
        if corr:
            for metric, data in corr.items():
                all_corrs.append(
                    {
                        "repo": repo_data.full_name.split("/")[-1],
                        "metric": metric,
                        "correlation": data["correlation"],
                        "strength": data["strength"],
                    }
                )

    if not all_corrs:
        st.info("No correlation data available.")
        return

    corr_df = pd.DataFrame(all_corrs)

    # Average correlation by metric
    avg_corr = (
        corr_df.groupby("metric")["correlation"]
        .agg(["mean", "std", "count"])
        .reset_index()
    )
    avg_corr.columns = ["Metric", "Mean Correlation", "Std Dev", "Repos"]
    avg_corr = avg_corr.sort_values("Mean Correlation", ascending=False)

    col1, col2 = st.columns(2)

    with col1:
        st.markdown("**Average Correlations**")
        st.dataframe(avg_corr.round(4), use_container_width=True, hide_index=True)
        csv_download_button(
            avg_corr.round(4),
            filename="ai_correlations_summary",
            label="Export Correlations",
            key="ai_corr_csv",
        )

    with col2:
        fig = create_bar_chart(
            avg_corr,
            x_col="Metric",
            y_col="Mean Correlation",
            title="Mean Correlation with AI Mention Rate",
            horizontal=True,
        )
        render_chart(fig, chart_id="ai_correlation_bar")

    # Heatmap of correlations by repo and metric
    if len(corr_df) > 10:
        st.subheader("Correlation Heatmap")
        fig = create_heatmap(
            corr_df,
            x_col="metric",
            y_col="repo",
            value_col="correlation",
            title="AI Mention Correlations by Repository",
        )
        render_chart(fig, chart_id="ai_correlation_heatmap")
