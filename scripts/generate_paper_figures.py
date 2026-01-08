#!/usr/bin/env python
"""Generate publication-ready figures for paper.tex.

Usage:
    uv run python scripts/generate_paper_figures.py
    uv run python scripts/generate_paper_figures.py --breakpoint 2023-03
    uv run python scripts/generate_paper_figures.py --output-dir content/arxiv/figures

Requires: kaleido (for PNG export)
    uv add kaleido
"""

import argparse
import sys
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go

from src.analytics import load_cohort_data
from src.analytics.cohort_analytics import get_effect_size_matrix
from src.analytics.repo_analytics import get_ai_mention_rate
from src.config import PRIMARY_BREAKPOINT

# Publication-ready settings
FONT_FAMILY = "Times New Roman, serif"
FONT_SIZE = 14
TITLE_SIZE = 16
WIDTH = 1200
HEIGHT = 800


def create_effect_size_heatmap(
    cohort_data: dict,
    breakpoint: str,
) -> go.Figure:
    """Create publication-ready effect size heatmap.

    Args:
        cohort_data: Dict mapping repo_id -> RepoData
        breakpoint: YYYY-MM format breakpoint date

    Returns:
        Plotly Figure object
    """
    effect_matrix = get_effect_size_matrix(cohort_data, breakpoint)

    if effect_matrix.empty:
        return go.Figure()

    # Get metrics (exclude repo_id, repo_name)
    metrics = [c for c in effect_matrix.columns if c not in ["repo_id", "repo_name"]]

    # Build heatmap data
    z_values = []
    y_labels = []

    for _, row in effect_matrix.iterrows():
        repo_name = str(row["repo_name"]).split("/")[-1]
        y_labels.append(repo_name)

        row_values = []
        for metric in metrics:
            val = row.get(metric)
            row_values.append(val if pd.notna(val) else 0)
        z_values.append(row_values)

    # Format metric names for display
    x_labels = [m.replace("_", " ").title() for m in metrics]

    fig = go.Figure(
        data=go.Heatmap(
            z=z_values,
            x=x_labels,
            y=y_labels,
            colorscale="RdBu",
            zmid=0,
            zmin=-2,
            zmax=2,
            text=[[f"{v:.2f}" if v != 0 else "" for v in row] for row in z_values],
            texttemplate="%{text}",
            textfont={"size": 10},
            hovertemplate="Repo: %{y}<br>Metric: %{x}<br>Effect Size: %{z:.3f}<extra></extra>",
            colorbar={
                "title": {"text": "Cohen's d", "side": "right"},
                "tickvals": [-2, -0.8, 0, 0.8, 2],
                "ticktext": ["-2 (Large-)", "-0.8", "0", "+0.8", "+2 (Large+)"],
            },
        )
    )

    fig.update_layout(
        title={
            "text": f"Effect Sizes by Repository and Metric (Breakpoint: {breakpoint})",
            "font": {"size": TITLE_SIZE, "family": FONT_FAMILY},
        },
        xaxis_title="Metric",
        yaxis_title="Repository",
        font={"family": FONT_FAMILY, "size": FONT_SIZE},
        width=WIDTH,
        height=max(600, len(y_labels) * 35),
        margin={"l": 120, "r": 100, "t": 60, "b": 100},
        xaxis={"tickangle": 45},
    )

    return fig


def create_ai_mentions_trend(
    cohort_data: dict,
    breakpoint: str,
) -> go.Figure:
    """Create publication-ready AI mentions trend chart.

    Args:
        cohort_data: Dict mapping repo_id -> RepoData
        breakpoint: YYYY-MM format breakpoint date

    Returns:
        Plotly Figure object
    """
    # Gather time series data from all repos
    all_data = []
    for repo_data in cohort_data.values():
        ai_df = get_ai_mention_rate(repo_data)
        if ai_df.empty:
            continue

        repo_short = repo_data.full_name.split("/")[-1]
        ai_df = ai_df.copy()
        ai_df["repo"] = repo_short
        all_data.append(ai_df[["month", "ai_mention_rate", "repo"]])

    if not all_data:
        return go.Figure()

    combined_df = pd.concat(all_data, ignore_index=True)

    # Calculate cohort average
    avg_df = combined_df.groupby("month")["ai_mention_rate"].mean().reset_index()
    avg_df.columns = ["month", "avg_rate"]

    # Create figure
    fig = go.Figure()

    # Add individual repo lines (light, in background)
    repos = combined_df["repo"].unique()
    for repo in repos:
        repo_df = combined_df[combined_df["repo"] == repo]
        fig.add_trace(
            go.Scatter(
                x=repo_df["month"],
                y=repo_df["ai_mention_rate"],
                mode="lines",
                name=repo,
                line={"width": 1},
                opacity=0.3,
                showlegend=False,
            )
        )

    # Add cohort average (bold, prominent)
    fig.add_trace(
        go.Scatter(
            x=avg_df["month"],
            y=avg_df["avg_rate"],
            mode="lines",
            name="Cohort Average",
            line={"width": 3, "color": "black"},
        )
    )

    # Add breakpoint line
    fig.add_shape(
        type="line",
        x0=breakpoint,
        x1=breakpoint,
        y0=0,
        y1=1,
        yref="paper",
        line={"color": "red", "width": 2, "dash": "dash"},
    )
    fig.add_annotation(
        x=breakpoint,
        y=1.02,
        yref="paper",
        text=f"Breakpoint ({breakpoint})",
        showarrow=False,
        font={"size": 12, "color": "red"},
    )

    fig.update_layout(
        title={
            "text": "AI Tool Mentions in Commits and PRs Over Time",
            "font": {"size": TITLE_SIZE, "family": FONT_FAMILY},
        },
        xaxis_title="Month",
        yaxis_title="AI Mention Rate (%)",
        font={"family": FONT_FAMILY, "size": FONT_SIZE},
        width=WIDTH,
        height=HEIGHT,
        margin={"l": 80, "r": 40, "t": 60, "b": 60},
        legend={
            "yanchor": "top",
            "y": 0.99,
            "xanchor": "left",
            "x": 0.01,
        },
        hovermode="x unified",
    )

    return fig


def export_figure(fig: go.Figure, output_path: Path, fmt: str = "png") -> None:
    """Export figure to file.

    Args:
        fig: Plotly Figure object
        output_path: Output file path
        fmt: Format (png, pdf, svg)
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)

    if fmt == "png":
        fig.write_image(str(output_path), scale=2)  # 2x for high DPI
    elif fmt == "pdf":
        fig.write_image(str(output_path))
    elif fmt == "svg":
        fig.write_image(str(output_path))
    elif fmt == "html":
        fig.write_html(str(output_path), include_plotlyjs=True)
    else:
        raise ValueError(f"Unknown format: {fmt}")


def main():
    parser = argparse.ArgumentParser(
        description="Generate publication-ready figures for paper.tex"
    )
    parser.add_argument(
        "--breakpoint",
        default=PRIMARY_BREAKPOINT,
        help=f"Breakpoint date in YYYY-MM format (default: {PRIMARY_BREAKPOINT})",
    )
    parser.add_argument(
        "--output-dir",
        default="content/arxiv/figures",
        help="Output directory for figures (default: content/arxiv/figures)",
    )
    parser.add_argument(
        "--format",
        choices=["png", "pdf", "svg"],
        default="png",
        help="Output format (default: png)",
    )
    args = parser.parse_args()

    output_dir = Path(args.output_dir)
    fmt = args.format

    print(f"Loading cohort data (breakpoint: {args.breakpoint})...", file=sys.stderr)
    cohort_data = load_cohort_data()

    if not cohort_data:
        print("ERROR: No cohort data available", file=sys.stderr)
        sys.exit(1)

    print(f"Loaded {len(cohort_data)} repositories", file=sys.stderr)

    # Generate effect size heatmap
    print("Generating effect size heatmap...", file=sys.stderr)
    heatmap_fig = create_effect_size_heatmap(cohort_data, args.breakpoint)
    heatmap_path = output_dir / f"effect_size_heatmap.{fmt}"
    export_figure(heatmap_fig, heatmap_path, fmt)
    print(f"  Saved: {heatmap_path}", file=sys.stderr)

    # Generate AI mentions trend
    print("Generating AI mentions trend...", file=sys.stderr)
    trend_fig = create_ai_mentions_trend(cohort_data, args.breakpoint)
    trend_path = output_dir / f"ai_mentions_trend.{fmt}"
    export_figure(trend_fig, trend_path, fmt)
    print(f"  Saved: {trend_path}", file=sys.stderr)

    print(f"\nGenerated {2} figures in {output_dir}/", file=sys.stderr)


if __name__ == "__main__":
    main()
