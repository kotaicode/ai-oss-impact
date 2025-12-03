"""Overview page - Cohort-level dashboard."""

import streamlit as st

from dashboard.components.charts import create_bar_chart, create_heatmap, render_chart
from dashboard.components.filters import cluster_filter
from dashboard.components.kpi_cards import render_kpi_cards
from src.analytics import (
    get_cohort_summary,
    get_effect_size_matrix,
    get_significant_findings,
    load_cohort_data,
)
from src.config import PRIMARY_BREAKPOINT


@st.cache_data(ttl=3600)
def load_data(cluster: str | None = None):
    """Load cohort data with caching (1 hour TTL for read-only data)."""
    return load_cohort_data(cluster_filter=cluster)


def render() -> None:
    """Render the overview page."""
    st.markdown(
        """
        A high-level summary of development pattern changes across all analyzed
        repositories. Use the **Effect Size Matrix** to quickly spot which repos
        and metrics show the biggest changes.
        """
    )

    # Sidebar filters
    with st.sidebar:
        st.subheader("Filters")
        cluster = cluster_filter()

    # Use global breakpoint from timeline
    breakpoint = st.session_state.get("breakpoint", PRIMARY_BREAKPOINT)

    # Load data
    with st.spinner("Loading data..."):
        cohort_data = load_data(cluster)

    if not cohort_data:
        st.warning("No data available. Please run data collection first.")
        return

    # Summary stats
    summary = get_cohort_summary(cohort_data)

    # KPI Cards
    st.subheader("Key Metrics")
    render_kpi_cards(
        total_repos=summary["total_repos"],
        total_commits=summary["total_commits"],
        total_prs=summary["total_prs"],
        total_contributors=summary["total_contributors"],
        total_releases=summary["total_releases"],
    )

    # Two columns for main content
    col1, col2 = st.columns([2, 1])

    with col1:
        # Effect size heatmap
        st.subheader("Effect Size Matrix")
        st.markdown(
            """
            Each cell shows *how much* a metric changed after the breakpoint.
            **Blue = increased**, **Red = decreased**. Values > 0.8 or < -0.8
            indicate large, meaningful changes.
            """
        )

        effect_matrix = get_effect_size_matrix(cohort_data, breakpoint)
        if not effect_matrix.empty:
            # Prepare data for heatmap
            metrics = [
                c for c in effect_matrix.columns if c not in ["repo_id", "repo_name"]
            ]
            if metrics:
                # Create pivot-like structure
                import pandas as pd

                heatmap_data = []
                for _, row in effect_matrix.iterrows():
                    repo_short = str(row["repo_name"]).split("/")[-1]
                    for metric in metrics:
                        val = row.get(metric)
                        if val is not None:
                            heatmap_data.append(
                                {
                                    "repo": repo_short,
                                    "metric": metric,
                                    "effect_size": val,
                                }
                            )

                if heatmap_data:
                    heatmap_df = pd.DataFrame(heatmap_data)
                    # Dynamic height: 30px per repo, min 400, max 800
                    num_repos = len(effect_matrix)
                    chart_height = max(400, min(800, num_repos * 35))
                    fig = create_heatmap(
                        heatmap_df,
                        x_col="metric",
                        y_col="repo",
                        value_col="effect_size",
                        title="Effect Sizes by Repository and Metric",
                        height=chart_height,
                    )
                    render_chart(fig, chart_id="overview_effect_heatmap")

    with col2:
        # Significant findings
        st.subheader("Top Findings")
        st.caption(
            "Statistically significant changes (p < 0.05) — "
            "these are unlikely to be random."
        )

        findings = get_significant_findings(
            cohort_data, alpha=0.05, breakpoint=breakpoint
        )
        if not findings.empty:
            top_5 = findings.head(5)
            for _, row in top_5.iterrows():
                repo_short = (
                    str(row["repo_name"]).split("/")[-1]
                    if "repo_name" in row
                    else str(row.get("repo_id", ""))
                )
                metric = row["metric"]
                effect = row["effect_size"]
                pct = row.get("pct_change", "N/A")

                direction = "📈" if effect > 0 else "📉"
                st.markdown(
                    f"**{direction} {repo_short}** - {metric}\n\n"
                    f"Effect: {effect:.2f} | Change: {pct}%"
                )
                st.markdown("---")
        else:
            st.info("No significant findings at α=0.05")

    # Cluster breakdown
    st.subheader("Cluster Distribution")

    clusters = summary.get("clusters", {})
    if clusters:
        import pandas as pd

        cluster_df = pd.DataFrame(
            [{"cluster": k, "repos": v} for k, v in clusters.items()]
        ).sort_values("repos", ascending=False)

        fig = create_bar_chart(
            cluster_df,
            x_col="cluster",
            y_col="repos",
            title="Repositories by Cluster",
        )
        render_chart(fig, chart_id="overview_cluster_distribution")
