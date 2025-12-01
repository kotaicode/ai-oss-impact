"""Chart components for the dashboard."""

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from src.config import PRIMARY_BREAKPOINT


def render_chart(fig: go.Figure, stretch: bool = True) -> None:
    """Render a Plotly figure in Streamlit.

    Args:
        fig: Plotly figure to render
        stretch: Use full container width if True, content width if False
    """
    st.plotly_chart(fig, width="stretch" if stretch else "content")


def add_breakpoint_line(
    fig: go.Figure,
    breakpoint: str = PRIMARY_BREAKPOINT,
    label: str = "AI Era Start",
) -> go.Figure:
    """Add vertical breakpoint line to a figure.

    Args:
        fig: Plotly figure
        breakpoint: YYYY-MM format breakpoint
        label: Annotation label

    Returns:
        Modified figure
    """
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

    fig.update_layout(
        title=title,
        template="plotly_white",
    )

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
