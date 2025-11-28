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
                row=row,
                col=col,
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
