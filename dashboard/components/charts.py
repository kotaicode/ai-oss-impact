"""Chart components for the dashboard."""

from datetime import datetime

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from dashboard.components.chart_metadata import get_chart_meta
from src.config import PNG_EXPORT_CONFIG, PRIMARY_BREAKPOINT


def render_chart(
    fig: go.Figure,
    stretch: bool = True,
    chart_id: str | None = None,
    caption: str | None = None,
    explanation: str | None = None,
    show_download: bool = True,
) -> None:
    """Render a Plotly figure in Streamlit with caption and download.

    Args:
        fig: Plotly figure to render
        stretch: Use full container width if True, content width if False
        chart_id: ID to lookup metadata from registry
        caption: Override caption (takes precedence over chart_id lookup)
        explanation: Override explanation (takes precedence over chart_id lookup)
        show_download: Show PNG download button
    """
    # Get metadata from registry or use provided values
    meta = get_chart_meta(chart_id) if chart_id else None
    display_caption = caption or (meta.caption if meta else None)
    display_explanation = explanation or (meta.explanation if meta else None)

    # Render the chart
    st.plotly_chart(fig, width="stretch" if stretch else "content")

    # Show caption and explanation below chart
    if display_caption:
        st.caption(display_caption)

    if display_explanation:
        st.markdown(
            f"<small style='color: gray;'>{display_explanation}</small>",
            unsafe_allow_html=True,
        )

    # Lazy PNG generation - only generate when user requests it
    if show_download:
        unique_key = f"png_{chart_id or id(fig)}"

        col1, col2 = st.columns([1, 1])

        with col1:
            if st.button("🖼️ Generate PNG", key=f"btn_{unique_key}"):
                with st.spinner("Generating PNG..."):
                    png_bytes = generate_png_with_annotations(
                        fig,
                        caption=display_caption,
                        explanation=display_explanation,
                    )
                    if png_bytes is not None:
                        st.session_state[unique_key] = png_bytes
                    else:
                        st.warning("PNG generation unavailable (Chrome not installed)")

        with col2:
            if unique_key in st.session_state:
                # Generate filename from chart title or ID
                title = fig.layout.title.text if fig.layout.title else "chart"  # type: ignore[union-attr]
                safe_title = "".join(c if c.isalnum() else "_" for c in str(title)[:30])
                filename = f"{safe_title}_{datetime.now().strftime('%Y%m%d')}.png"

                st.download_button(
                    label="📥 Download PNG",
                    data=st.session_state[unique_key],
                    file_name=filename,
                    mime="image/png",
                    key=f"download_{unique_key}",
                )


def generate_png_with_annotations(
    fig: go.Figure,
    caption: str | None = None,
    explanation: str | None = None,
) -> bytes | None:
    """Generate PNG with embedded caption, explanation, and copyright watermark.

    Args:
        fig: Plotly figure
        caption: Caption text
        explanation: Explanation text

    Returns:
        PNG bytes, or None if export is unavailable (e.g., Chrome not installed)
    """
    config = PNG_EXPORT_CONFIG

    # Clone figure to avoid modifying original
    export_fig = go.Figure(fig)

    # Set font family for PNG export (Martel with fallbacks)
    export_fig.update_layout(
        font_family="Martel, Georgia, serif",
        title_font_family="Martel, Georgia, serif",
    )

    # Calculate extra height needed for text
    text_height = 0
    annotations_to_add = []

    if caption:
        text_height += 40
        annotations_to_add.append(
            {
                "text": caption,
                "xref": "paper",
                "yref": "paper",
                "x": 0.5,
                "y": -0.10,
                "xanchor": "center",
                "yanchor": "top",
                "font": {
                    "size": 11,
                    "color": "gray",
                    "family": "Martel, Georgia, serif",
                },
                "showarrow": False,
            }
        )

    if explanation:
        text_height += 50
        # Wrap long explanations
        wrapped = "<br>".join(
            explanation[i : i + 100] for i in range(0, len(explanation), 100)
        )
        annotations_to_add.append(
            {
                "text": f"<i>{wrapped}</i>",
                "xref": "paper",
                "yref": "paper",
                "x": 0.5,
                "y": -0.16,
                "xanchor": "center",
                "yanchor": "top",
                "font": {
                    "size": 9,
                    "color": "darkgray",
                    "family": "Martel, Georgia, serif",
                },
                "showarrow": False,
            }
        )

    # Add copyright watermark
    watermark_pos = config.get("watermark_position", "bottom-right")
    watermark_x = 0.98 if "right" in watermark_pos else 0.02
    watermark_y = 0.02 if "bottom" in watermark_pos else 0.98
    watermark_anchor = "right" if "right" in watermark_pos else "left"

    annotations_to_add.append(
        {
            "text": config["copyright"],
            "xref": "paper",
            "yref": "paper",
            "x": watermark_x,
            "y": watermark_y,
            "xanchor": watermark_anchor,
            "yanchor": "bottom",
            "font": {
                "size": 9,
                "color": f"rgba(128,128,128,{config.get('watermark_opacity', 0.6)})",
                "family": "Martel, Georgia, serif",
            },
            "showarrow": False,
        }
    )

    # Add annotations to figure
    existing = list(export_fig.layout.annotations or [])  # type: ignore[union-attr]
    export_fig.update_layout(annotations=existing + annotations_to_add)

    # Adjust margins for text
    current_margin = export_fig.layout.margin or {}  # type: ignore[union-attr]
    new_bottom = (current_margin.b or 80) + text_height  # type: ignore[union-attr]
    export_fig.update_layout(margin={"b": new_bottom, "l": 80, "r": 80, "t": 80})

    # Export to PNG bytes
    try:
        png_bytes = export_fig.to_image(
            format="png",
            width=config.get("width", 1200),
            height=config.get("height", 800) + text_height,
            scale=config.get("scale", 2),
        )
        return png_bytes
    except RuntimeError:
        # Kaleido requires Chrome - gracefully degrade when not available
        return None


def add_breakpoint_line(
    fig: go.Figure,
    breakpoint: str = PRIMARY_BREAKPOINT,
    label: str | None = None,
) -> go.Figure:
    """Add vertical breakpoint line to a figure.

    Args:
        fig: Plotly figure
        breakpoint: YYYY-MM format breakpoint
        label: Annotation label (defaults to session state breakpoint_name)

    Returns:
        Modified figure
    """
    # Get label from session state if not provided
    if label is None:
        label = st.session_state.get("breakpoint_name", "AI Era Start")

    # Add vline without annotation (avoids Plotly arithmetic issue with string x-values)
    fig.add_vline(
        x=breakpoint,
        line_dash="dash",
        line_color="red",
        opacity=0.7,
    )
    # Add annotation separately
    fig.add_annotation(
        x=breakpoint,
        y=1,
        yref="paper",
        text=label,
        showarrow=False,
        font={"color": "red", "size": 10},
        yanchor="bottom",
    )
    return fig


def create_time_series_chart(
    df: pd.DataFrame,
    x_col: str = "month",
    y_col: str = "value",
    title: str = "",
    y_label: str = "",
    show_breakpoint: bool = True,
    breakpoint: str = PRIMARY_BREAKPOINT,
    color: str | None = None,
) -> go.Figure:
    """Create a time series line chart.

    Args:
        df: DataFrame with data
        x_col: X-axis column
        y_col: Y-axis column
        title: Chart title
        y_label: Y-axis label
        show_breakpoint: Show breakpoint line
        breakpoint: YYYY-MM format breakpoint
        color: Line color

    Returns:
        Plotly figure
    """
    fig = px.line(
        df,
        x=x_col,
        y=y_col,
        title=title,
        labels={y_col: y_label, x_col: "Month"},
    )

    if color:
        fig.update_traces(line_color=color)

    if show_breakpoint:
        add_breakpoint_line(fig, breakpoint)

    fig.update_layout(
        template="plotly_white",
        hovermode="x unified",
    )

    return fig


def create_multi_line_chart(
    df: pd.DataFrame,
    x_col: str = "month",
    y_cols: list[str] | None = None,
    title: str = "",
    y_label: str = "",
    show_breakpoint: bool = True,
    breakpoint: str = PRIMARY_BREAKPOINT,
) -> go.Figure:
    """Create a multi-line time series chart.

    Args:
        df: DataFrame with month column and multiple value columns
        x_col: X-axis column
        y_cols: Columns to plot (None for all numeric except x_col)
        title: Chart title
        y_label: Y-axis label
        show_breakpoint: Show breakpoint line
        breakpoint: YYYY-MM format breakpoint

    Returns:
        Plotly figure
    """
    if y_cols is None:
        y_cols = [c for c in df.select_dtypes(include="number").columns if c != x_col]

    fig = go.Figure()

    colors = px.colors.qualitative.Set2
    for i, col in enumerate(y_cols):
        fig.add_trace(
            go.Scatter(
                x=df[x_col],
                y=df[col],
                name=col,
                mode="lines",
                line={"color": colors[i % len(colors)]},
            )
        )

    if show_breakpoint:
        add_breakpoint_line(fig, breakpoint)

    fig.update_layout(
        title=title,
        xaxis_title="Month",
        yaxis_title=y_label,
        template="plotly_white",
        hovermode="x unified",
        legend={
            "orientation": "h",
            "yanchor": "bottom",
            "y": 1.02,
            "xanchor": "right",
            "x": 1,
        },
    )

    return fig


def create_comparison_chart(
    data: list[tuple[str, pd.DataFrame]],
    y_col: str = "value",
    x_col: str = "month",
    title: str = "",
    y_label: str = "",
    show_breakpoint: bool = True,
    breakpoint: str = PRIMARY_BREAKPOINT,
) -> go.Figure:
    """Create overlay chart comparing multiple repos.

    Args:
        data: List of (repo_name, DataFrame) tuples
        y_col: Y-axis column in each DataFrame
        x_col: X-axis column (usually 'month')
        title: Chart title
        y_label: Y-axis label
        show_breakpoint: Show breakpoint line
        breakpoint: YYYY-MM format breakpoint

    Returns:
        Plotly figure with overlaid lines
    """
    fig = go.Figure()

    colors = px.colors.qualitative.Set2
    for i, (repo_name, df) in enumerate(data):
        if df.empty:
            continue
        # Use short repo name for legend
        short_name = repo_name.split("/")[-1] if "/" in repo_name else repo_name
        fig.add_trace(
            go.Scatter(
                x=df[x_col],
                y=df[y_col],
                name=short_name,
                mode="lines",
                line={"color": colors[i % len(colors)]},
                hovertemplate=f"{short_name}<br>%{{x}}: %{{y:.2f}}<extra></extra>",
            )
        )

    if show_breakpoint:
        add_breakpoint_line(fig, breakpoint)

    fig.update_layout(
        title=title,
        xaxis_title="Month",
        yaxis_title=y_label,
        template="plotly_white",
        hovermode="x unified",
        legend={
            "orientation": "h",
            "yanchor": "bottom",
            "y": 1.02,
            "xanchor": "right",
            "x": 1,
        },
    )

    return fig


def create_bar_chart(
    df: pd.DataFrame,
    x_col: str,
    y_col: str,
    title: str = "",
    color_col: str | None = None,
    horizontal: bool = False,
) -> go.Figure:
    """Create a bar chart.

    Args:
        df: DataFrame with data
        x_col: X-axis column
        y_col: Y-axis column
        title: Chart title
        color_col: Column for color grouping
        horizontal: Use horizontal bars

    Returns:
        Plotly figure
    """
    if horizontal:
        fig = px.bar(
            df,
            x=y_col,
            y=x_col,
            color=color_col,
            title=title,
            orientation="h",
        )
    else:
        fig = px.bar(
            df,
            x=x_col,
            y=y_col,
            color=color_col,
            title=title,
        )

    fig.update_layout(template="plotly_white")
    return fig


def create_heatmap(
    df: pd.DataFrame,
    x_col: str,
    y_col: str,
    value_col: str,
    title: str = "",
    color_scale: str = "RdBu_r",
    center_zero: bool = True,
    height: int | None = None,
) -> go.Figure:
    """Create a heatmap.

    Args:
        df: DataFrame with data (pivoted or long format)
        x_col: X-axis column
        y_col: Y-axis column
        value_col: Value column
        title: Chart title
        color_scale: Plotly color scale
        center_zero: Center color scale at zero
        height: Chart height in pixels (optional)

    Returns:
        Plotly figure
    """
    # Pivot if needed
    if x_col in df.columns and y_col in df.columns:
        pivot_df = df.pivot(index=y_col, columns=x_col, values=value_col)
    else:
        pivot_df = df

    zmid = 0 if center_zero else None

    fig = go.Figure(
        data=go.Heatmap(
            z=pivot_df.values,
            x=pivot_df.columns.tolist(),
            y=pivot_df.index.tolist(),
            colorscale=color_scale,
            zmid=zmid,
            hoverongaps=False,
        )
    )

    layout_opts: dict = {
        "title": title,
        "template": "plotly_white",
    }
    if height:
        layout_opts["height"] = height

    fig.update_layout(**layout_opts)

    return fig


def create_scatter_chart(
    df: pd.DataFrame,
    x_col: str,
    y_col: str,
    title: str = "",
    color_col: str | None = None,
    size_col: str | None = None,
    hover_name: str | None = None,
    trendline: str | None = None,
) -> go.Figure:
    """Create a scatter chart.

    Args:
        df: DataFrame with data
        x_col: X-axis column
        y_col: Y-axis column
        title: Chart title
        color_col: Column for color
        size_col: Column for point size
        hover_name: Column for hover labels
        trendline: Add trendline ("ols" for linear)

    Returns:
        Plotly figure
    """
    fig = px.scatter(
        df,
        x=x_col,
        y=y_col,
        color=color_col,
        size=size_col,
        hover_name=hover_name,
        trendline=trendline,
        title=title,
    )

    fig.update_layout(template="plotly_white")
    return fig


def create_box_plot(
    df: pd.DataFrame,
    x_col: str,
    y_col: str,
    title: str = "",
    color_col: str | None = None,
) -> go.Figure:
    """Create a box plot.

    Args:
        df: DataFrame with data
        x_col: Category column
        y_col: Value column
        title: Chart title
        color_col: Column for color

    Returns:
        Plotly figure
    """
    fig = px.box(
        df,
        x=x_col,
        y=y_col,
        color=color_col,
        title=title,
    )

    fig.update_layout(template="plotly_white")
    return fig


def create_pie_chart(
    df: pd.DataFrame,
    names_col: str,
    values_col: str,
    title: str = "",
) -> go.Figure:
    """Create a pie chart.

    Args:
        df: DataFrame with data
        names_col: Labels column
        values_col: Values column
        title: Chart title

    Returns:
        Plotly figure
    """
    fig = px.pie(
        df,
        names=names_col,
        values=values_col,
        title=title,
    )

    fig.update_layout(template="plotly_white")
    return fig
