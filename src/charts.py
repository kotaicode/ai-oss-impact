"""Plotly visualization functions."""

from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from .config import PRIMARY_BREAKPOINT, PROJECT_ROOT

# Chart styling
THEME = "plotly_white"
COLORS = px.colors.qualitative.Set2
BREAKPOINT_COLOR = "rgba(255, 0, 0, 0.5)"
BREAKPOINT_LABEL = f"AI Era ({PRIMARY_BREAKPOINT})"

# Default output directory
OUTPUT_DIR = PROJECT_ROOT / "output" / "charts"


def _add_breakpoint_line(fig: go.Figure, breakpoint: str = PRIMARY_BREAKPOINT) -> None:
    """Add vertical line at breakpoint date."""
    fig.add_vline(
        x=breakpoint,
        line_dash="dash",
        line_color=BREAKPOINT_COLOR,
    )
    # Add annotation separately to avoid string x-value issues with add_vline
    fig.add_annotation(
        x=breakpoint,
        y=1,
        yref="paper",
        text=BREAKPOINT_LABEL,
        showarrow=False,
        yanchor="bottom",
    )


def create_time_series(
    df: pd.DataFrame,
    x_col: str,
    y_col: str,
    title: str,
    y_label: str | None = None,
    show_breakpoint: bool = True,
    color: str | None = None,
) -> go.Figure:
    """Create time series line chart with optional breakpoint marker.

    Args:
        df: DataFrame with data
        x_col: Column for x-axis (usually 'month')
        y_col: Column for y-axis
        title: Chart title
        y_label: Y-axis label (defaults to y_col)
        show_breakpoint: Whether to show vertical line at PRIMARY_BREAKPOINT
        color: Line color (optional)

    Returns:
        Plotly Figure object
    """
    fig = px.line(
        df,
        x=x_col,
        y=y_col,
        title=title,
        template=THEME,
    )

    if color:
        fig.update_traces(line_color=color)

    fig.update_layout(
        xaxis_title="Month",
        yaxis_title=y_label or y_col,
        hovermode="x unified",
    )

    if show_breakpoint:
        _add_breakpoint_line(fig)

    return fig


def create_before_after_bar(
    pre_value: float | None,
    post_value: float | None,
    metric_name: str,
    title: str | None = None,
) -> go.Figure:
    """Create side-by-side bar chart comparing pre/post breakpoint values.

    Args:
        pre_value: Value before breakpoint (can be None if no data)
        post_value: Value after breakpoint (can be None if no data)
        metric_name: Name of the metric
        title: Chart title (defaults to metric_name comparison)

    Returns:
        Plotly Figure object
    """
    # Handle None values
    pre_val = pre_value if pre_value is not None else 0
    post_val = post_value if post_value is not None else 0
    pre_text = f"{pre_value:.1f}" if pre_value is not None else "N/A"
    post_text = f"{post_value:.1f}" if post_value is not None else "N/A"

    fig = go.Figure(
        data=[
            go.Bar(
                name="Pre-AI Era",
                x=["Pre-AI Era", "Post-AI Era"],
                y=[pre_val, post_val],
                marker_color=[COLORS[0], COLORS[1]],
                text=[pre_text, post_text],
                textposition="auto",
            )
        ]
    )

    fig.update_layout(
        title=title or f"{metric_name}: Before vs After AI Era",
        yaxis_title=metric_name,
        template=THEME,
        showlegend=False,
    )

    return fig


def create_contributor_growth_chart(
    contributors_df: pd.DataFrame,
    repo_name: str,
) -> go.Figure:
    """Create cumulative contributor growth chart with AI-era marker.

    Args:
        contributors_df: DataFrame from calculate_contributor_growth()
        repo_name: Repository name for title

    Returns:
        Plotly Figure object
    """
    fig = make_subplots(specs=[[{"secondary_y": True}]])

    # Cumulative line
    fig.add_trace(
        go.Scatter(
            x=contributors_df["month"],
            y=contributors_df["cumulative_contributors"],
            mode="lines",
            name="Cumulative Contributors",
            line={"color": COLORS[0], "width": 2},
        ),
        secondary_y=False,
    )

    # New contributors bar
    fig.add_trace(
        go.Bar(
            x=contributors_df["month"],
            y=contributors_df["new_contributors"],
            name="New Contributors",
            marker_color=COLORS[1],
            opacity=0.7,
        ),
        secondary_y=True,
    )

    fig.update_layout(
        title=f"Contributor Growth: {repo_name}",
        template=THEME,
        hovermode="x unified",
        legend={"yanchor": "top", "y": 0.99, "xanchor": "left", "x": 0.01},
    )

    fig.update_xaxes(title_text="Month")
    fig.update_yaxes(title_text="Cumulative Contributors", secondary_y=False)
    fig.update_yaxes(title_text="New Contributors/Month", secondary_y=True)

    _add_breakpoint_line(fig)

    return fig


def create_single_repo_dashboard(
    commits_df: pd.DataFrame,
    prs_df: pd.DataFrame,
    issues_df: pd.DataFrame | None,
    repo_name: str,
) -> go.Figure:
    """Create multi-panel dashboard for single repository.

    Args:
        commits_df: DataFrame from get_commits_df()
        prs_df: DataFrame from get_prs_df()
        issues_df: DataFrame from get_issues_df() (optional)
        repo_name: Repository name for title

    Returns:
        Plotly Figure object with subplots
    """
    rows = 3 if issues_df is not None and not issues_df.empty else 2

    fig = make_subplots(
        rows=rows,
        cols=2,
        subplot_titles=(
            "Commit Count",
            "Unique Authors",
            "PRs Opened",
            "PRs Merged",
            *(("Issues Opened", "Avg Issue Close Time") if rows == 3 else ()),
        ),
        vertical_spacing=0.12,
    )

    # Row 1: Commits
    fig.add_trace(
        go.Scatter(
            x=commits_df["month"],
            y=commits_df["commit_count"],
            mode="lines",
            name="Commits",
            line={"color": COLORS[0]},
        ),
        row=1,
        col=1,
    )
    fig.add_trace(
        go.Scatter(
            x=commits_df["month"],
            y=commits_df["unique_authors"],
            mode="lines",
            name="Authors",
            line={"color": COLORS[1]},
        ),
        row=1,
        col=2,
    )

    # Row 2: PRs
    fig.add_trace(
        go.Scatter(
            x=prs_df["month"],
            y=prs_df["opened_count"],
            mode="lines",
            name="Opened",
            line={"color": COLORS[2]},
        ),
        row=2,
        col=1,
    )
    fig.add_trace(
        go.Scatter(
            x=prs_df["month"],
            y=prs_df["merged_count"],
            mode="lines",
            name="Merged",
            line={"color": COLORS[3]},
        ),
        row=2,
        col=2,
    )

    # Row 3: Issues (if available)
    if rows == 3 and issues_df is not None:
        fig.add_trace(
            go.Scatter(
                x=issues_df["month"],
                y=issues_df["opened_count"],
                mode="lines",
                name="Issues",
                line={"color": COLORS[4]},
            ),
            row=3,
            col=1,
        )
        fig.add_trace(
            go.Scatter(
                x=issues_df["month"],
                y=issues_df["avg_time_to_close_days"],
                mode="lines",
                name="Close Time",
                line={"color": COLORS[5]},
            ),
            row=3,
            col=2,
        )

    fig.update_layout(
        title=f"Repository Dashboard: {repo_name}",
        template=THEME,
        height=300 * rows,
        showlegend=False,
    )

    # Add breakpoint lines to all subplots
    for row in range(1, rows + 1):
        for col in range(1, 3):
            fig.add_vline(
                x=PRIMARY_BREAKPOINT,
                line_dash="dash",
                line_color=BREAKPOINT_COLOR,
                row=row,  # type: ignore[arg-type]
                col=col,  # type: ignore[arg-type]
            )

    return fig


def create_multi_repo_comparison(
    dfs: dict[str, pd.DataFrame],
    metric_col: str,
    title: str,
    y_label: str | None = None,
) -> go.Figure:
    """Create chart comparing multiple repos on same metric.

    Args:
        dfs: Dict mapping repo_name -> DataFrame with 'month' and metric_col
        metric_col: Column name to compare
        title: Chart title
        y_label: Y-axis label (defaults to metric_col)

    Returns:
        Plotly Figure object
    """
    fig = go.Figure()

    for i, (repo_name, df) in enumerate(dfs.items()):
        fig.add_trace(
            go.Scatter(
                x=df["month"],
                y=df[metric_col],
                mode="lines",
                name=repo_name,
                line={"color": COLORS[i % len(COLORS)]},
            )
        )

    fig.update_layout(
        title=title,
        xaxis_title="Month",
        yaxis_title=y_label or metric_col,
        template=THEME,
        hovermode="x unified",
        legend={"yanchor": "top", "y": 0.99, "xanchor": "left", "x": 0.01},
    )

    _add_breakpoint_line(fig)

    return fig


def create_cluster_comparison(
    cluster_metrics: dict[str, dict],
    metric_name: str,
    title: str | None = None,
) -> go.Figure:
    """Create grouped bar chart comparing clusters before/after.

    Args:
        cluster_metrics: Dict mapping cluster -> {pre_mean, post_mean}
        metric_name: Name of the metric
        title: Chart title

    Returns:
        Plotly Figure object
    """
    clusters = list(cluster_metrics.keys())
    pre_values = [cluster_metrics[c].get("pre_mean", 0) or 0 for c in clusters]
    post_values = [cluster_metrics[c].get("post_mean", 0) or 0 for c in clusters]

    fig = go.Figure(
        data=[
            go.Bar(name="Pre-AI Era", x=clusters, y=pre_values, marker_color=COLORS[0]),
            go.Bar(
                name="Post-AI Era", x=clusters, y=post_values, marker_color=COLORS[1]
            ),
        ]
    )

    fig.update_layout(
        title=title or f"{metric_name} by Cluster: Before vs After AI Era",
        xaxis_title="Cluster",
        yaxis_title=metric_name,
        template=THEME,
        barmode="group",
    )

    return fig


def create_ai_mention_chart(
    ai_df: pd.DataFrame,
    repo_name: str,
) -> go.Figure:
    """Create chart showing AI mention rate over time.

    Args:
        ai_df: DataFrame from calculate_ai_mention_rate()
        repo_name: Repository name for title

    Returns:
        Plotly Figure object
    """
    fig = make_subplots(specs=[[{"secondary_y": True}]])

    # AI mention rate line
    fig.add_trace(
        go.Scatter(
            x=ai_df["month"],
            y=ai_df["ai_mention_rate"],
            mode="lines",
            name="AI Mention Rate (%)",
            line={"color": COLORS[0], "width": 2},
        ),
        secondary_y=False,
    )

    # Total activity bar
    fig.add_trace(
        go.Bar(
            x=ai_df["month"],
            y=ai_df["total_activity"],
            name="Total Activity",
            marker_color=COLORS[1],
            opacity=0.3,
        ),
        secondary_y=True,
    )

    fig.update_layout(
        title=f"AI Keyword Mentions: {repo_name}",
        template=THEME,
        hovermode="x unified",
        legend={"yanchor": "top", "y": 0.99, "xanchor": "left", "x": 0.01},
    )

    fig.update_xaxes(title_text="Month")
    fig.update_yaxes(title_text="AI Mention Rate (%)", secondary_y=False)
    fig.update_yaxes(title_text="Total Activity (Commits + PRs)", secondary_y=True)

    _add_breakpoint_line(fig)

    return fig


def export_chart(
    fig: go.Figure,
    filename: str,
    output_dir: Path | None = None,
) -> Path:
    """Save chart as standalone HTML file.

    Args:
        fig: Plotly Figure object
        filename: Output filename (without extension)
        output_dir: Output directory (defaults to output/charts/)

    Returns:
        Path to saved file
    """
    output_dir = output_dir or OUTPUT_DIR
    output_dir.mkdir(parents=True, exist_ok=True)

    filepath = output_dir / f"{filename}.html"
    fig.write_html(filepath, include_plotlyjs=True, full_html=True)

    return filepath


# =============================================================================
# Statistical Analysis Charts
# =============================================================================


def create_pre_post_comparison_with_ci(
    repos_data: dict[str, dict],
    metric_name: str,
    title: str | None = None,
) -> go.Figure:
    """Create bar chart with error bars comparing pre/post values across repos.

    Args:
        repos_data: Dict mapping repo_name -> {pre_mean, post_mean, pre_std, post_std}
        metric_name: Name of the metric
        title: Chart title

    Returns:
        Plotly Figure object
    """
    repos = list(repos_data.keys())
    pre_means = [repos_data[r].get("pre_mean", 0) or 0 for r in repos]
    post_means = [repos_data[r].get("post_mean", 0) or 0 for r in repos]
    pre_stds = [repos_data[r].get("pre_std", 0) or 0 for r in repos]
    post_stds = [repos_data[r].get("post_std", 0) or 0 for r in repos]

    fig = go.Figure()

    fig.add_trace(
        go.Bar(
            name="Pre-AI Era",
            x=repos,
            y=pre_means,
            error_y={"type": "data", "array": pre_stds, "visible": True},
            marker_color=COLORS[0],
        )
    )

    fig.add_trace(
        go.Bar(
            name="Post-AI Era",
            x=repos,
            y=post_means,
            error_y={"type": "data", "array": post_stds, "visible": True},
            marker_color=COLORS[1],
        )
    )

    fig.update_layout(
        title=title or f"{metric_name}: Pre vs Post AI Era by Repository",
        xaxis_title="Repository",
        yaxis_title=metric_name,
        template=THEME,
        barmode="group",
        xaxis_tickangle=-45,
    )

    return fig


def create_trend_comparison_chart(
    df: pd.DataFrame,
    value_col: str,
    breakpoint: str = PRIMARY_BREAKPOINT,
    title: str | None = None,
) -> go.Figure:
    """Create chart showing data points with regression lines before/after breakpoint.

    Args:
        df: DataFrame with 'month' column and value column
        value_col: Column to plot
        breakpoint: YYYY-MM format breakpoint
        title: Chart title

    Returns:
        Plotly Figure object
    """
    from scipy import stats

    df = df.sort_values("month").copy()
    df["month_idx"] = range(len(df))

    pre_df = df[df["month"] < breakpoint]
    post_df = df[df["month"] >= breakpoint]

    fig = go.Figure()

    # Actual data points
    fig.add_trace(
        go.Scatter(
            x=df["month"],
            y=df[value_col],
            mode="markers",
            name="Actual",
            marker={"color": COLORS[2], "size": 6},
        )
    )

    # Pre-period regression line
    if len(pre_df) >= 2:
        pre_x = pre_df["month_idx"].values  # type: ignore[union-attr]
        pre_y_series: pd.Series = pre_df[value_col]  # type: ignore[assignment]
        pre_y = pre_y_series.dropna().values
        if len(pre_y) >= 2:
            slope, intercept, _, _, _ = stats.linregress(pre_x[: len(pre_y)], pre_y)
            pre_fit = float(slope) * pre_x + float(intercept)  # type: ignore[operator, arg-type]
            fig.add_trace(
                go.Scatter(
                    x=pre_df["month"],
                    y=pre_fit,
                    mode="lines",
                    name=f"Pre-trend (slope={slope:.2f})",
                    line={"color": COLORS[0], "width": 2},
                )
            )

    # Post-period regression line
    if len(post_df) >= 2:
        post_x = post_df["month_idx"].values  # type: ignore[union-attr]
        post_y_series: pd.Series = post_df[value_col]  # type: ignore[assignment]
        post_y = post_y_series.dropna().values
        if len(post_y) >= 2:
            slope, intercept, _, _, _ = stats.linregress(post_x[: len(post_y)], post_y)
            post_fit = float(slope) * post_x + float(intercept)  # type: ignore[operator, arg-type]
            fig.add_trace(
                go.Scatter(
                    x=post_df["month"],
                    y=post_fit,
                    mode="lines",
                    name=f"Post-trend (slope={slope:.2f})",
                    line={"color": COLORS[1], "width": 2},
                )
            )

    fig.update_layout(
        title=title or f"Trend Comparison: {value_col}",
        xaxis_title="Month",
        yaxis_title=value_col,
        template=THEME,
        hovermode="x unified",
    )

    _add_breakpoint_line(fig, breakpoint)

    return fig


def create_effect_size_heatmap(
    results_df: pd.DataFrame,
    repo_names: dict[int, str] | None = None,
) -> go.Figure:
    """Create heatmap of effect sizes across repos and metrics.

    Args:
        results_df: DataFrame from aggregate_cohort_results()
        repo_names: Optional dict mapping repo_id -> repo_name

    Returns:
        Plotly Figure object
    """
    # Find effect size columns
    effect_cols = [c for c in results_df.columns if c.endswith("_effect_size")]
    metrics = [c.replace("_effect_size", "") for c in effect_cols]

    # Build matrix
    z_values = []
    y_labels = []

    for _, row in results_df.iterrows():
        repo_id = int(row["repo_id"])  # type: ignore[arg-type]
        label = (
            repo_names.get(repo_id, f"Repo {repo_id}")
            if repo_names
            else f"Repo {repo_id}"
        )
        y_labels.append(label)

        row_values = []
        for col in effect_cols:
            val = row.get(col)
            row_values.append(val if pd.notna(val) else 0)  # type: ignore[arg-type]
        z_values.append(row_values)

    fig = go.Figure(
        data=go.Heatmap(
            z=z_values,
            x=metrics,
            y=y_labels,
            colorscale="RdBu",
            zmid=0,
            text=[[f"{v:.2f}" if v != 0 else "" for v in row] for row in z_values],
            texttemplate="%{text}",
            hovertemplate="Repo: %{y}<br>Metric: %{x}<br>Effect Size: %{z:.3f}<extra></extra>",
        )
    )

    fig.update_layout(
        title="Effect Size Heatmap (Cohen's d / Rank-Biserial)",
        xaxis_title="Metric",
        yaxis_title="Repository",
        template=THEME,
        height=max(400, len(y_labels) * 30),
    )

    return fig


def create_statistical_summary_table(
    summary_data: list[dict],
) -> go.Figure:
    """Create formatted table of statistical results.

    Args:
        summary_data: List of dicts with metric, p_value, effect_size, delta, pct_change

    Returns:
        Plotly Figure object (table)
    """
    if not summary_data:
        return go.Figure()

    df = pd.DataFrame(summary_data)

    # Format p-values with significance markers
    def format_p(p):
        if pd.isna(p):
            return "N/A"
        if p < 0.001:
            return f"{p:.4f} ***"
        if p < 0.01:
            return f"{p:.4f} **"
        if p < 0.05:
            return f"{p:.4f} *"
        return f"{p:.4f}"

    df["p_value_fmt"] = df["p_value"].apply(format_p)
    df["effect_size_fmt"] = df["effect_size"].apply(
        lambda x: f"{x:.3f}" if pd.notna(x) else "N/A"
    )
    df["delta_fmt"] = df["delta"].apply(lambda x: f"{x:+.2f}" if pd.notna(x) else "N/A")
    df["pct_change_fmt"] = df["pct_change"].apply(
        lambda x: f"{x:+.1f}%" if pd.notna(x) else "N/A"
    )

    fig = go.Figure(
        data=[
            go.Table(
                header={
                    "values": ["Metric", "p-value", "Effect Size", "Delta", "% Change"],
                    "fill_color": "paleturquoise",
                    "align": "left",
                },
                cells={
                    "values": [
                        df["metric"],
                        df["p_value_fmt"],
                        df["effect_size_fmt"],
                        df["delta_fmt"],
                        df["pct_change_fmt"],
                    ],
                    "fill_color": "lavender",
                    "align": "left",
                },
            )
        ]
    )

    fig.update_layout(
        title="Statistical Summary (* p<0.05, ** p<0.01, *** p<0.001)",
        template=THEME,
    )

    return fig


def create_cohort_overview_chart(
    cohort_data: dict[str, dict],
    metric: str,
    title: str | None = None,
) -> go.Figure:
    """Create horizontal bar chart showing pre/post change for all repos.

    Args:
        cohort_data: Dict mapping repo_name -> {pct_change, is_significant}
        metric: Metric name
        title: Chart title

    Returns:
        Plotly Figure object
    """
    repos = list(cohort_data.keys())
    changes = [cohort_data[r].get("pct_change", 0) or 0 for r in repos]
    sig = [cohort_data[r].get("is_significant", False) for r in repos]

    # Sort by change
    sorted_data = sorted(zip(repos, changes, sig, strict=False), key=lambda x: x[1])
    repos, changes, sig = (
        zip(*sorted_data, strict=False) if sorted_data else ([], [], [])
    )

    colors = [COLORS[1] if s else COLORS[0] for s in sig]

    fig = go.Figure(
        data=[
            go.Bar(
                y=repos,
                x=changes,
                orientation="h",
                marker_color=colors,
                text=[f"{c:+.1f}%" for c in changes],
                textposition="outside",
            )
        ]
    )

    fig.add_vline(x=0, line_dash="solid", line_color="black", line_width=1)

    fig.update_layout(
        title=title or f"{metric}: Percentage Change by Repository",
        xaxis_title="% Change (Post vs Pre AI Era)",
        yaxis_title="Repository",
        template=THEME,
        height=max(400, len(repos) * 25),
        showlegend=False,
    )

    # Add legend manually
    fig.add_trace(
        go.Scatter(
            x=[None],
            y=[None],
            mode="markers",
            marker={"color": COLORS[1]},
            name="Significant (p<0.05)",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=[None],
            y=[None],
            mode="markers",
            marker={"color": COLORS[0]},
            name="Not Significant",
        )
    )
    fig.update_layout(showlegend=True)

    return fig


def create_correlation_heatmap(
    corr_matrix: "pd.DataFrame",
    title: str = "Correlation Matrix: AI Mentions vs Metrics",
) -> go.Figure:
    """Create heatmap showing correlations between AI mentions and other metrics.

    Args:
        corr_matrix: Correlation matrix DataFrame
        title: Chart title

    Returns:
        Plotly Figure object
    """
    # Filter to show AI mention correlations more prominently
    labels = corr_matrix.columns.tolist()

    fig = go.Figure(
        data=go.Heatmap(
            z=corr_matrix.values,
            x=labels,
            y=labels,
            colorscale="RdBu_r",
            zmid=0,
            zmin=-1,
            zmax=1,
            text=corr_matrix.round(2).values,
            texttemplate="%{text}",
            textfont={"size": 10},
            hovertemplate="<b>%{x}</b> vs <b>%{y}</b><br>Correlation: %{z:.3f}<extra></extra>",
        )
    )

    fig.update_layout(
        title=title,
        template=THEME,
        height=500,
        width=700,
        xaxis={"tickangle": 45},
    )

    return fig


def create_seasonality_chart(
    df: "pd.DataFrame",
    value_col: str,
    title: str = "Monthly Seasonality Pattern",
) -> go.Figure:
    """Create chart showing monthly seasonal patterns.

    Args:
        df: DataFrame with 'month' column
        value_col: Column to analyze
        title: Chart title

    Returns:
        Plotly Figure object
    """
    df_copy = df.copy()
    df_copy["month_num"] = df_copy["month"].str[-2:].astype(int)

    monthly_stats = df_copy.groupby("month_num")[value_col].agg(["mean", "std"])
    months = [
        "Jan",
        "Feb",
        "Mar",
        "Apr",
        "May",
        "Jun",
        "Jul",
        "Aug",
        "Sep",
        "Oct",
        "Nov",
        "Dec",
    ]

    fig = go.Figure()

    # Bar for means
    fig.add_trace(
        go.Bar(
            x=months,
            y=monthly_stats["mean"],
            error_y={"type": "data", "array": monthly_stats["std"], "visible": True},
            marker_color=COLORS[0],
            name="Monthly Average",
        )
    )

    # Overall mean line
    overall_mean = df[value_col].mean()
    fig.add_hline(
        y=overall_mean,
        line_dash="dash",
        line_color="red",
        annotation_text=f"Overall Mean: {overall_mean:.1f}",
    )

    fig.update_layout(
        title=title,
        xaxis_title="Month",
        yaxis_title=value_col.replace("_", " ").title(),
        template=THEME,
    )

    return fig


def create_cohort_seasonality_summary(
    seasonality_df: "pd.DataFrame",
    title: str = "Seasonality Analysis Summary",
) -> go.Figure:
    """Create summary chart of seasonality across repos.

    Args:
        seasonality_df: DataFrame from analyze_seasonality_cohort()
        title: Chart title

    Returns:
        Plotly Figure object
    """
    # Sort by seasonal strength
    df = seasonality_df.dropna(subset=["seasonal_strength"]).copy()
    df = df.sort_values("seasonal_strength", ascending=True)

    colors = [COLORS[1] if s else COLORS[0] for s in df["has_seasonality"]]

    fig = go.Figure(
        data=[
            go.Bar(
                y=df["repo"],
                x=df["seasonal_strength"],
                orientation="h",
                marker_color=colors,
                text=df["seasonal_strength"].round(3),
                textposition="outside",
            )
        ]
    )

    fig.update_layout(
        title=title,
        xaxis_title="Seasonal Strength (higher = more seasonal)",
        yaxis_title="Repository",
        template=THEME,
        height=max(400, len(df) * 25),
    )

    return fig
