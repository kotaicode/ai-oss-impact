#!/usr/bin/env python
"""Generate Open Graph image for social media previews.

Usage:
    uv run python scripts/generate_og_image.py
"""

from pathlib import Path

import plotly.graph_objects as go

# OG image dimensions (LinkedIn recommended)
WIDTH = 1200
HEIGHT = 630

# Brand colors
GRADIENT_START = "#667eea"
GRADIENT_END = "#764ba2"

FONT_FAMILY = "Martel, Georgia, serif"


def create_og_image() -> go.Figure:
    """Create Open Graph image for social media."""
    fig = go.Figure()
    fig.update_layout(
        width=WIDTH,
        height=HEIGHT,
        margin={"l": 0, "r": 0, "t": 0, "b": 0},
        font={"family": FONT_FAMILY},
        xaxis={"visible": False, "range": [0, 1]},
        yaxis={"visible": False, "range": [0, 1]},
        plot_bgcolor="rgba(0,0,0,0)",
    )

    # Gradient background
    n_steps = 20
    for i in range(n_steps):
        ratio = i / (n_steps - 1)
        r1, g1, b1 = int("66", 16), int("7e", 16), int("ea", 16)
        r2, g2, b2 = int("76", 16), int("4b", 16), int("a2", 16)
        r = int(r1 + (r2 - r1) * ratio)
        g = int(g1 + (g2 - g1) * ratio)
        b = int(b1 + (b2 - b1) * ratio)
        color = f"rgb({r},{g},{b})"

        x0 = i / n_steps
        x1 = (i + 1) / n_steps

        fig.add_shape(
            type="rect",
            x0=x0,
            x1=x1,
            y0=0,
            y1=1,
            xref="paper",
            yref="paper",
            fillcolor=color,
            line={"width": 0},
            layer="below",
        )

    # Main title
    fig.add_annotation(
        x=0.5,
        y=0.6,
        xref="paper",
        yref="paper",
        text="AI OSS Impact Study",
        showarrow=False,
        font={"size": 64, "color": "white", "family": FONT_FAMILY},
        xanchor="center",
        yanchor="middle",
    )

    # Subtitle
    fig.add_annotation(
        x=0.5,
        y=0.38,
        xref="paper",
        yref="paper",
        text="How AI tools changed open source development",
        showarrow=False,
        font={"size": 32, "color": "rgba(255,255,255,0.9)", "family": FONT_FAMILY},
        xanchor="center",
        yanchor="middle",
    )

    # Stats line
    fig.add_annotation(
        x=0.5,
        y=0.18,
        xref="paper",
        yref="paper",
        text="21 repositories  •  6 years of data  •  147 significant findings",
        showarrow=False,
        font={"size": 24, "color": "rgba(255,255,255,0.8)", "family": FONT_FAMILY},
        xanchor="center",
        yanchor="middle",
    )

    # Decorative brackets
    fig.add_annotation(
        x=0.08,
        y=0.5,
        xref="paper",
        yref="paper",
        text="{",
        showarrow=False,
        font={"size": 150, "color": "rgba(255,255,255,0.15)", "family": "monospace"},
        xanchor="center",
    )
    fig.add_annotation(
        x=0.92,
        y=0.5,
        xref="paper",
        yref="paper",
        text="}",
        showarrow=False,
        font={"size": 150, "color": "rgba(255,255,255,0.15)", "family": "monospace"},
        xanchor="center",
    )

    return fig


def main():
    output_dir = Path("dashboard/static")
    output_dir.mkdir(parents=True, exist_ok=True)

    fig = create_og_image()
    output_path = output_dir / "og-image.png"
    fig.write_image(str(output_path), scale=2)
    print(f"Generated: {output_path}")


if __name__ == "__main__":
    main()
