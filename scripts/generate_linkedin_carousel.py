#!/usr/bin/env python
"""Generate LinkedIn carousel slides for AI OSS Impact Study.

Usage:
    uv run python scripts/generate_linkedin_carousel.py
    uv run python scripts/generate_linkedin_carousel.py --output-dir content/linkedin/carousel
    uv run python scripts/generate_linkedin_carousel.py --breakpoint 2023-03

Requires: kaleido (for PNG export)
"""

import argparse
import json
import sys
from pathlib import Path

import plotly.graph_objects as go
from PIL import Image

# Add project root to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.config import BREAKPOINT_PRESETS, CLUSTER_MAP, PRIMARY_BREAKPOINT

# Slide dimensions (LinkedIn portrait carousel)
WIDTH = 1080
HEIGHT = 1350

# Brand colors
GRADIENT_START = "#667eea"
GRADIENT_END = "#764ba2"
ACCENT_COLOR = "#667eea"

# Typography
FONT_FAMILY = "Martel, Georgia, serif"
TITLE_SIZE = 72
SUBTITLE_SIZE = 48
BODY_SIZE = 40
HEADER_SIZE = 36
FOOTER_SIZE = 24

# Footer text
FOOTER_TEXT = "AI OSS Impact Study | KotaiCode"


def get_breakpoint_name(breakpoint: str) -> str:
    """Get human-readable name for a breakpoint."""
    for preset in BREAKPOINT_PRESETS.values():
        if preset["date"] == breakpoint:
            return preset["name"]
    return breakpoint


def generate_findings_for_breakpoint(breakpoint: str) -> dict:
    """Generate findings summary for a specific breakpoint.

    This regenerates the analysis with the specified breakpoint date.
    """
    import numpy as np

    from src import metrics, storage

    print(f"Generating findings for breakpoint: {breakpoint}...", file=sys.stderr)

    storage.init_db()
    repos_df = storage.get_all_repos_df()
    completed = repos_df[repos_df["collection_status"] == "completed"]

    if len(completed) == 0:
        print("No completed repos found.", file=sys.stderr)
        return {}

    repo_names = dict(zip(completed["id"], completed["full_name"], strict=False))

    # Load all data
    all_commits = {}
    all_prs = {}
    all_issues = {}

    for repo_id in repo_names:
        all_commits[repo_id] = storage.get_commits_df(repo_id)
        all_prs[repo_id] = storage.get_prs_df(repo_id)
        all_issues[repo_id] = storage.get_issues_df(repo_id)

    # Run analysis with specified breakpoint
    all_results = []
    for repo_id in repo_names:
        result = metrics.run_full_analysis(
            repo_id=repo_id,
            commits_df=all_commits[repo_id],
            prs_df=all_prs[repo_id],
            issues_df=all_issues.get(repo_id),
            breakpoint=breakpoint,
        )
        all_results.append(result)

    cohort_df = metrics.aggregate_cohort_results(all_results)
    significant = metrics.summarize_significant_findings(cohort_df, alpha=0.05)

    # Effect size summary
    effect_cols = [c for c in cohort_df.columns if c.endswith("_effect_size")]
    effect_summary = []
    for col in effect_cols:
        metric = col.replace("_effect_size", "")
        values = cohort_df[col].dropna()
        if len(values) > 0:
            effect_summary.append(
                {
                    "metric": metric,
                    "mean_effect": float(values.mean()),
                    "median_effect": float(values.median()),
                    "large_effects": int((values.abs() >= 0.8).sum()),
                    "interpretation": metrics.interpret_cohens_d(float(values.mean())),
                }
            )

    # AI mention analysis
    ai_data = []
    for repo_id, repo_name in repo_names.items():
        ai_df = metrics.calculate_ai_mention_rate(
            all_commits[repo_id], all_prs[repo_id]
        )
        pre_ai = ai_df[ai_df["month"] < breakpoint]["ai_mention_rate"]
        post_ai = ai_df[ai_df["month"] >= breakpoint]["ai_mention_rate"]

        ai_data.append(
            {
                "repo": repo_name.split("/")[1],
                "pre_ai_rate": float(pre_ai.mean()) if len(pre_ai) > 0 else 0,
                "post_ai_rate": float(post_ai.mean()) if len(post_ai) > 0 else 0,
                "total_ai_mentions": int(ai_df["ai_mentions"].sum()),
            }
        )

    # Build summary
    import pandas as pd

    summary = {
        "breakpoint": breakpoint,
        "cohort": {
            "total_repos": len(repo_names),
            "clusters": len(set(CLUSTER_MAP.values())),
        },
        "statistical_analysis": {
            "significant_findings": len(significant) if not significant.empty else 0,
            "alpha": 0.05,
            "top_findings": [],
        },
        "effect_sizes": effect_summary,
        "ai_mentions": {
            "total_mentions": sum(d["total_ai_mentions"] for d in ai_data),
            "avg_post_rate": float(np.mean([d["post_ai_rate"] for d in ai_data])),
            "repos_with_increase": sum(
                1 for d in ai_data if d["post_ai_rate"] > d["pre_ai_rate"]
            ),
        },
    }

    # Top findings
    if not significant.empty:
        significant["repo"] = significant["repo_id"].map(repo_names)
        significant["abs_effect"] = significant["effect_size"].abs()
        top_5 = significant.nlargest(5, "abs_effect")

        for _, row in top_5.iterrows():
            repo_val = row["repo"]
            repo_short = (
                str(repo_val).split("/")[1] if pd.notna(repo_val) else "unknown"
            )
            summary["statistical_analysis"]["top_findings"].append(
                {
                    "repo": repo_short,
                    "metric": row["metric"],
                    "effect_size": float(row["effect_size"]),
                    "p_value": float(row["p_value"]),
                    "pct_change": float(row["pct_change"]),
                    "interpretation": metrics.interpret_cohens_d(
                        float(row["effect_size"])
                    ),
                }
            )

    print(
        f"Generated findings: {summary['statistical_analysis']['significant_findings']} significant",
        file=sys.stderr,
    )
    return summary


def _get_issue_close_time_changes(
    breakpoint: str = PRIMARY_BREAKPOINT, top_n: int = 4
) -> list[tuple[str, float]]:
    """Get top N repos by issue close time percentage change.

    Queries database directly to get accurate ordering by pct_change.
    """
    from src import storage

    storage.init_db()
    repos_df = storage.get_all_repos_df()
    completed = repos_df[repos_df["collection_status"] == "completed"]

    results = []
    for _, row in completed.iterrows():
        issues_df = storage.get_issues_df(row["id"])
        if issues_df is None or issues_df.empty:
            continue

        pre = issues_df[issues_df["month"] < breakpoint][
            "avg_time_to_close_days"
        ].dropna()
        post = issues_df[issues_df["month"] >= breakpoint][
            "avg_time_to_close_days"
        ].dropna()

        if len(pre) > 0 and len(post) > 0:
            pct_change = ((post.mean() - pre.mean()) / pre.mean()) * 100
            # Only include decreases (negative changes)
            if pct_change < 0:
                results.append(
                    (row["full_name"].split("/")[1].title(), abs(pct_change))
                )

    # Sort by percentage (descending)
    results.sort(key=lambda x: x[1], reverse=True)
    return results[:top_n]


def create_base_figure() -> go.Figure:
    """Create base figure with common settings."""
    fig = go.Figure()
    fig.update_layout(
        width=WIDTH,
        height=HEIGHT,
        margin={"l": 60, "r": 60, "t": 60, "b": 80},
        font={"family": FONT_FAMILY},
        xaxis={"visible": False, "range": [0, 1]},
        yaxis={"visible": False, "range": [0, 1]},
        plot_bgcolor="rgba(0,0,0,0)",
    )
    return fig


def add_gradient_background(fig: go.Figure) -> None:
    """Add gradient background using overlapping shapes."""
    # Plotly doesn't support true gradients, so we simulate with multiple rects
    n_steps = 20
    for i in range(n_steps):
        # Interpolate color
        ratio = i / (n_steps - 1)
        r1, g1, b1 = int("66", 16), int("7e", 16), int("ea", 16)
        r2, g2, b2 = int("76", 16), int("4b", 16), int("a2", 16)
        r = int(r1 + (r2 - r1) * ratio)
        g = int(g1 + (g2 - g1) * ratio)
        b = int(b1 + (b2 - b1) * ratio)
        color = f"rgb({r},{g},{b})"

        y0 = 1 - (i + 1) / n_steps
        y1 = 1 - i / n_steps

        fig.add_shape(
            type="rect",
            x0=0,
            x1=1,
            y0=y0,
            y1=y1,
            xref="paper",
            yref="paper",
            fillcolor=color,
            line={"width": 0},
            layer="below",
        )


def add_footer(fig: go.Figure, text: str = FOOTER_TEXT, color: str = "white") -> None:
    """Add footer branding to slide."""
    fig.add_annotation(
        x=0.5,
        y=0.03,
        xref="paper",
        yref="paper",
        text=text,
        showarrow=False,
        font={"size": FOOTER_SIZE, "color": color, "family": FONT_FAMILY},
        xanchor="center",
    )


def create_slide_1_hook() -> go.Figure:
    """Slide 1: Hook - gradient background with compelling opener."""
    fig = create_base_figure()
    add_gradient_background(fig)

    # Main text
    lines = [
        "We analyzed 21 major",
        "open source repos",
        "before and after",
        "AI coding tools.",
        "",
        "Here's what we found.",
    ]
    text = "<br>".join(lines)

    fig.add_annotation(
        x=0.5,
        y=0.55,
        xref="paper",
        yref="paper",
        text=text,
        showarrow=False,
        font={"size": TITLE_SIZE, "color": "white", "family": FONT_FAMILY},
        xanchor="center",
        yanchor="middle",
        align="center",
    )

    # Add decorative code brackets
    fig.add_annotation(
        x=0.12,
        y=0.5,
        xref="paper",
        yref="paper",
        text="{",
        showarrow=False,
        font={"size": 200, "color": "rgba(255,255,255,0.15)", "family": "monospace"},
        xanchor="center",
    )
    fig.add_annotation(
        x=0.88,
        y=0.5,
        xref="paper",
        yref="paper",
        text="}",
        showarrow=False,
        font={"size": 200, "color": "rgba(255,255,255,0.15)", "family": "monospace"},
        xanchor="center",
    )

    add_footer(fig, color="rgba(255,255,255,0.8)")

    return fig


def create_slide_2_scope(data: dict, breakpoint: str) -> go.Figure:
    """Slide 2: The Scope - white background with key numbers."""
    fig = create_base_figure()
    fig.update_layout(paper_bgcolor="white")

    # Header
    fig.add_annotation(
        x=0.5,
        y=0.88,
        xref="paper",
        yref="paper",
        text="THE DATA",
        showarrow=False,
        font={"size": HEADER_SIZE, "color": ACCENT_COLOR, "family": FONT_FAMILY},
        xanchor="center",
    )

    # Key metrics
    total_repos = data.get("cohort", {}).get("total_repos", 21)
    clusters = data.get("cohort", {}).get("clusters", 9)
    findings = data.get("statistical_analysis", {}).get("significant_findings", 151)
    breakpoint_name = get_breakpoint_name(breakpoint)

    metrics_text = (
        f"<b>{total_repos}</b> repositories<br><br>"
        f"<b>{clusters}</b> technology clusters<br><br>"
        "<b>6</b> years of data<br><br>"
        f"<b>{findings}</b> significant findings"
    )

    fig.add_annotation(
        x=0.5,
        y=0.62,
        xref="paper",
        yref="paper",
        text=metrics_text,
        showarrow=False,
        font={"size": SUBTITLE_SIZE, "color": "#333", "family": FONT_FAMILY},
        xanchor="center",
        yanchor="middle",
        align="center",
    )

    # Breakpoint info
    fig.add_annotation(
        x=0.5,
        y=0.36,
        xref="paper",
        yref="paper",
        text=f"Breakpoint: <b>{breakpoint_name}</b>",
        showarrow=False,
        font={"size": BODY_SIZE, "color": ACCENT_COLOR, "family": FONT_FAMILY},
        xanchor="center",
        align="center",
    )

    # Repo examples
    repos_text = (
        "<b>Repos include:</b><br>"
        "React  •  Django  •  PyTorch<br>"
        "Rust  •  TypeScript  •  Terraform<br>"
        "NumPy  •  FastAPI  •  and more"
    )

    fig.add_annotation(
        x=0.5,
        y=0.14,
        xref="paper",
        yref="paper",
        text=repos_text,
        showarrow=False,
        font={"size": BODY_SIZE, "color": "#666", "family": FONT_FAMILY},
        xanchor="center",
        align="center",
    )

    add_footer(fig, color="#999")

    return fig


def create_slide_3_issue_resolution(data: dict, breakpoint: str) -> go.Figure:
    """Slide 3: Finding #1 - Issue resolution times dropped."""
    fig = create_base_figure()
    fig.update_layout(paper_bgcolor="white")

    # Header
    fig.add_annotation(
        x=0.5,
        y=0.92,
        xref="paper",
        yref="paper",
        text="FINDING #1",
        showarrow=False,
        font={"size": HEADER_SIZE, "color": ACCENT_COLOR, "family": FONT_FAMILY},
        xanchor="center",
    )

    # Main message
    fig.add_annotation(
        x=0.5,
        y=0.82,
        xref="paper",
        yref="paper",
        text="Issue close time dropped",
        showarrow=False,
        font={"size": SUBTITLE_SIZE, "color": "#333", "family": FONT_FAMILY},
        xanchor="center",
        align="center",
    )

    # Get issue_close_time data directly from database for accurate ordering
    bar_data = _get_issue_close_time_changes(breakpoint=breakpoint)

    # Draw horizontal bars (visual) - 4 bars
    bar_colors = ["#667eea", "#7268ea", "#7c6eea", "#9668d9"]
    bar_y_positions = [0.62, 0.50, 0.38, 0.26]
    max_val = max(v for _, v in bar_data)

    for (name, val), y_pos, color in zip(
        bar_data, bar_y_positions, bar_colors, strict=False
    ):
        bar_width = (val / max_val) * 0.6  # Scale to max 60% width

        # Bar background (light)
        fig.add_shape(
            type="rect",
            x0=0.18,
            x1=0.18 + 0.6,
            y0=y_pos - 0.035,
            y1=y_pos + 0.035,
            xref="paper",
            yref="paper",
            fillcolor="#f0f0f0",
            line={"width": 0},
        )

        # Actual bar
        fig.add_shape(
            type="rect",
            x0=0.18,
            x1=0.18 + bar_width,
            y0=y_pos - 0.035,
            y1=y_pos + 0.035,
            xref="paper",
            yref="paper",
            fillcolor=color,
            line={"width": 0},
        )

        # Label
        fig.add_annotation(
            x=0.15,
            y=y_pos,
            xref="paper",
            yref="paper",
            text=f"<b>{name}</b>",
            showarrow=False,
            font={"size": 32, "color": "#333", "family": FONT_FAMILY},
            xanchor="right",
        )

        # Value
        fig.add_annotation(
            x=0.82,
            y=y_pos,
            xref="paper",
            yref="paper",
            text=f"<b>-{val:.1f}%</b>",
            showarrow=False,
            font={"size": 32, "color": color, "family": FONT_FAMILY},
            xanchor="left",
        )

    # Conclusion
    fig.add_annotation(
        x=0.5,
        y=0.13,
        xref="paper",
        yref="paper",
        text="Issues are getting resolved faster.",
        showarrow=False,
        font={"size": BODY_SIZE, "color": "#666", "family": FONT_FAMILY},
        xanchor="center",
        align="center",
    )

    # Ordering note
    fig.add_annotation(
        x=0.5,
        y=0.07,
        xref="paper",
        yref="paper",
        text="(ranked by % change)",
        showarrow=False,
        font={"size": 20, "color": "#999", "family": FONT_FAMILY},
        xanchor="center",
    )

    add_footer(fig, color="#999")

    return fig


def create_slide_4_ai_mentions(data: dict, breakpoint: str) -> go.Figure:
    """Slide 4: Finding #2 - AI mentions exploded."""
    fig = create_base_figure()
    fig.update_layout(paper_bgcolor="white")

    # Header
    fig.add_annotation(
        x=0.5,
        y=0.92,
        xref="paper",
        yref="paper",
        text="FINDING #2",
        showarrow=False,
        font={"size": HEADER_SIZE, "color": ACCENT_COLOR, "family": FONT_FAMILY},
        xanchor="center",
    )

    # Main message
    fig.add_annotation(
        x=0.5,
        y=0.82,
        xref="paper",
        yref="paper",
        text="AI mentions exploded",
        showarrow=False,
        font={"size": SUBTITLE_SIZE, "color": "#333", "family": FONT_FAMILY},
        xanchor="center",
        align="center",
    )

    # Draw upward trend arrow/chart
    x_points = [0.15, 0.3, 0.45, 0.6, 0.75, 0.85]
    y_points = [0.42, 0.44, 0.46, 0.52, 0.62, 0.72]

    # Draw filled area under curve
    for i in range(len(x_points) - 1):
        fig.add_shape(
            type="path",
            path=f"M {x_points[i]} 0.40 L {x_points[i]} {y_points[i]} "
            f"L {x_points[i + 1]} {y_points[i + 1]} L {x_points[i + 1]} 0.40 Z",
            xref="paper",
            yref="paper",
            fillcolor="rgba(102, 126, 234, 0.2)",
            line={"width": 0},
        )

    # Draw the line
    for i in range(len(x_points) - 1):
        fig.add_shape(
            type="line",
            x0=x_points[i],
            y0=y_points[i],
            x1=x_points[i + 1],
            y1=y_points[i + 1],
            xref="paper",
            yref="paper",
            line={"color": ACCENT_COLOR, "width": 4},
        )

    # Oct 2022 marker line
    fig.add_shape(
        type="line",
        x0=0.45,
        y0=0.38,
        x1=0.45,
        y1=0.74,
        xref="paper",
        yref="paper",
        line={"color": "#ff6b6b", "width": 2, "dash": "dash"},
    )
    # Format breakpoint for display (YYYY-MM -> Mon YYYY)
    from datetime import datetime

    bp_date = datetime.strptime(breakpoint, "%Y-%m")
    bp_label = bp_date.strftime("%b %Y")

    fig.add_annotation(
        x=0.45,
        y=0.36,
        xref="paper",
        yref="paper",
        text=bp_label,
        showarrow=False,
        font={"size": 24, "color": "#ff6b6b", "family": FONT_FAMILY},
        xanchor="center",
    )

    # Stats
    ai_data = data.get("ai_mentions", {})
    total_mentions = ai_data.get("total_mentions", 3433)
    repos_increase = ai_data.get("repos_with_increase", 19)
    total_repos = data.get("cohort", {}).get("total_repos", 21)

    stats_text = (
        f"<b>{repos_increase}/{total_repos}</b> repos show increase<br><br>"
        f"<b>{total_mentions:,}</b> total AI mentions"
    )

    fig.add_annotation(
        x=0.5,
        y=0.18,
        xref="paper",
        yref="paper",
        text=stats_text,
        showarrow=False,
        font={"size": BODY_SIZE, "color": "#333", "family": FONT_FAMILY},
        xanchor="center",
        align="center",
    )

    add_footer(fig, color="#999")

    return fig


def create_slide_5_surprise(breakpoint: str) -> go.Figure:
    """Slide 5: The Surprise - commit velocity stayed flat."""
    fig = create_base_figure()
    fig.update_layout(paper_bgcolor="#f5f5f5")  # Light gray

    # Header
    fig.add_annotation(
        x=0.5,
        y=0.92,
        xref="paper",
        yref="paper",
        text="THE SURPRISE",
        showarrow=False,
        font={"size": HEADER_SIZE, "color": ACCENT_COLOR, "family": FONT_FAMILY},
        xanchor="center",
    )

    # Main message
    fig.add_annotation(
        x=0.5,
        y=0.82,
        xref="paper",
        yref="paper",
        text="Commit velocity stayed flat",
        showarrow=False,
        font={"size": SUBTITLE_SIZE, "color": "#333", "family": FONT_FAMILY},
        xanchor="center",
        align="center",
    )

    # Draw flat line with slight noise to show "no trend"
    x_points = [0.12, 0.25, 0.38, 0.50, 0.62, 0.75, 0.88]
    y_points = [0.54, 0.56, 0.53, 0.55, 0.54, 0.56, 0.55]  # Nearly flat

    # Draw filled area
    for i in range(len(x_points) - 1):
        fig.add_shape(
            type="path",
            path=f"M {x_points[i]} 0.48 L {x_points[i]} {y_points[i]} "
            f"L {x_points[i + 1]} {y_points[i + 1]} L {x_points[i + 1]} 0.48 Z",
            xref="paper",
            yref="paper",
            fillcolor="rgba(150, 150, 150, 0.2)",
            line={"width": 0},
        )

    # Draw the line
    for i in range(len(x_points) - 1):
        fig.add_shape(
            type="line",
            x0=x_points[i],
            y0=y_points[i],
            x1=x_points[i + 1],
            y1=y_points[i + 1],
            xref="paper",
            yref="paper",
            line={"color": "#888", "width": 4},
        )

    # Breakpoint marker
    from datetime import datetime

    bp_date = datetime.strptime(breakpoint, "%Y-%m")
    bp_label = bp_date.strftime("%b %Y")

    fig.add_shape(
        type="line",
        x0=0.50,
        y0=0.46,
        x1=0.50,
        y1=0.60,
        xref="paper",
        yref="paper",
        line={"color": "#ff6b6b", "width": 2, "dash": "dash"},
    )
    fig.add_annotation(
        x=0.50,
        y=0.62,
        xref="paper",
        yref="paper",
        text=bp_label,
        showarrow=False,
        font={"size": 24, "color": "#ff6b6b", "family": FONT_FAMILY},
        xanchor="center",
    )

    # "~0%" annotation on the flat line
    fig.add_annotation(
        x=0.88,
        y=0.58,
        xref="paper",
        yref="paper",
        text="~0%",
        showarrow=False,
        font={"size": 36, "color": "#888", "family": FONT_FAMILY},
        xanchor="left",
    )

    # Explanation
    explanation = (
        "Despite AI productivity narratives,<br>"
        "commit counts showed negligible change.<br><br>"
        "The benefits may show up<br>"
        "in different ways."
    )

    fig.add_annotation(
        x=0.5,
        y=0.22,
        xref="paper",
        yref="paper",
        text=explanation,
        showarrow=False,
        font={"size": BODY_SIZE, "color": "#555", "family": FONT_FAMILY},
        xanchor="center",
        align="center",
    )

    add_footer(fig, color="#999")

    return fig


def create_slide_6_cta() -> go.Figure:
    """Slide 6: CTA - gradient background with links and caveat."""
    fig = create_base_figure()
    add_gradient_background(fig)

    # Caveat
    fig.add_annotation(
        x=0.5,
        y=0.78,
        xref="paper",
        yref="paper",
        text="Correlation ≠ Causation",
        showarrow=False,
        font={"size": TITLE_SIZE, "color": "white", "family": FONT_FAMILY},
        xanchor="center",
    )

    # CTA
    cta_text = (
        "Explore the data yourself:<br>"
        "<b>ai-oss-impact-study.kotaicode.solutions</b><br><br>"
        "Open source code:<br>"
        "<b>github.com/kotaicode/ai-oss-impact</b>"
    )

    fig.add_annotation(
        x=0.5,
        y=0.45,
        xref="paper",
        yref="paper",
        text=cta_text,
        showarrow=False,
        font={"size": BODY_SIZE, "color": "white", "family": FONT_FAMILY},
        xanchor="center",
        align="center",
    )

    add_footer(fig, color="rgba(255,255,255,0.8)")

    return fig


def export_slide(fig: go.Figure, output_path: Path) -> None:
    """Export slide to PNG."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.write_image(str(output_path), scale=2)  # 2x for high DPI


def create_pdf_from_pngs(png_paths: list[Path], output_path: Path) -> None:
    """Combine PNG slides into a single PDF for LinkedIn carousel upload.

    Args:
        png_paths: List of paths to PNG files (in order)
        output_path: Output PDF path
    """
    if not png_paths:
        return

    images = []
    for png_path in png_paths:
        img = Image.open(png_path)
        # Convert RGBA to RGB (PDF doesn't support alpha channel)
        if img.mode == "RGBA":
            background = Image.new("RGB", img.size, (255, 255, 255))
            background.paste(img, mask=img.split()[3])
            img = background
        images.append(img)

    # Save first image and append the rest
    images[0].save(
        output_path,
        "PDF",
        save_all=True,
        append_images=images[1:],
        resolution=150.0,
    )

    # Close images
    for img in images:
        img.close()


def main():
    parser = argparse.ArgumentParser(
        description="Generate LinkedIn carousel slides for AI OSS Impact Study"
    )
    parser.add_argument(
        "--output-dir",
        default="content/linkedin/carousel",
        help="Output directory for slides (default: content/linkedin/carousel)",
    )
    parser.add_argument(
        "--data-file",
        default="output/findings_summary.json",
        help="Path to findings_summary.json (default: output/findings_summary.json)",
    )
    parser.add_argument(
        "--breakpoint",
        "-b",
        default=None,
        help=(
            "Breakpoint date (YYYY-MM) for analysis. "
            "If different from data file, regenerates findings. "
            f"Default: {PRIMARY_BREAKPOINT}"
        ),
    )
    parser.add_argument(
        "--no-pdf",
        action="store_true",
        help="Skip PDF generation (only create PNG slides)",
    )
    args = parser.parse_args()

    output_dir = Path(args.output_dir)
    data_file = Path(args.data_file)
    breakpoint = args.breakpoint

    # Load or generate data
    if breakpoint:
        # User specified a breakpoint - generate fresh findings
        data = generate_findings_for_breakpoint(breakpoint)
        if not data:
            print("ERROR: Failed to generate findings.", file=sys.stderr)
            sys.exit(1)
    else:
        # Use existing data file
        print(f"Loading data from {data_file}...", file=sys.stderr)
        if not data_file.exists():
            print(f"ERROR: Data file not found: {data_file}", file=sys.stderr)
            print("Run: uv run python scripts/generate_summary.py", file=sys.stderr)
            sys.exit(1)

        with open(data_file) as f:
            data = json.load(f)
        breakpoint = data.get("breakpoint", PRIMARY_BREAKPOINT)

    print(
        f"Generating 6 carousel slides (breakpoint: {breakpoint})...", file=sys.stderr
    )

    # Generate slides
    slides = [
        ("slide_1_hook.png", create_slide_1_hook()),
        ("slide_2_scope.png", create_slide_2_scope(data, breakpoint)),
        (
            "slide_3_issue_resolution.png",
            create_slide_3_issue_resolution(data, breakpoint),
        ),
        ("slide_4_ai_mentions.png", create_slide_4_ai_mentions(data, breakpoint)),
        ("slide_5_surprise.png", create_slide_5_surprise(breakpoint)),
        ("slide_6_cta.png", create_slide_6_cta()),
    ]

    # Export slides
    png_paths = []
    for filename, fig in slides:
        output_path = output_dir / filename
        export_slide(fig, output_path)
        png_paths.append(output_path)
        print(f"  Saved: {output_path}", file=sys.stderr)

    print(f"\nGenerated {len(slides)} slides in {output_dir}/", file=sys.stderr)

    # Generate PDF for LinkedIn upload
    if not args.no_pdf:
        pdf_path = output_dir / "carousel.pdf"
        print(f"Creating PDF: {pdf_path}...", file=sys.stderr)
        create_pdf_from_pngs(png_paths, pdf_path)
        print(f"  Saved: {pdf_path}", file=sys.stderr)
        print("\nUpload carousel.pdf to LinkedIn as a Document post.", file=sys.stderr)


if __name__ == "__main__":
    main()
