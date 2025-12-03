"""KPI card components for the dashboard."""

import streamlit as st


def render_kpi_card(
    label: str,
    value: str | int | float,
    delta: str | int | float | None = None,
    delta_color: str = "normal",
    help_text: str | None = None,
) -> None:
    """Render a single KPI metric card.

    Args:
        label: Metric label
        value: Main value to display
        delta: Optional delta value
        delta_color: Delta color mode ("normal", "inverse", "off")
        help_text: Optional tooltip text
    """
    st.metric(
        label=label,
        value=value,
        delta=delta,
        delta_color=delta_color,  # type: ignore[arg-type]
        help=help_text,
    )


def render_kpi_row(kpis: list[dict], columns: int = 4) -> None:
    """Render a row of KPI cards.

    Args:
        kpis: List of KPI dicts with keys: label, value, delta (optional)
        columns: Number of columns
    """
    cols = st.columns(columns)
    for i, kpi in enumerate(kpis):
        with cols[i % columns]:
            render_kpi_card(
                label=kpi.get("label", ""),
                value=kpi.get("value", "N/A"),
                delta=kpi.get("delta"),
                delta_color=kpi.get("delta_color", "normal"),
                help_text=kpi.get("help"),
            )


def render_kpi_cards(
    total_repos: int,
    total_commits: int,
    total_prs: int,
    total_contributors: int,
    total_releases: int | None = None,
    significant_findings: int | None = None,
) -> None:
    """Render standard cohort KPI cards.

    Args:
        total_repos: Number of repositories
        total_commits: Total commits across cohort
        total_prs: Total PRs across cohort
        total_contributors: Total unique contributors
        total_releases: Total releases across cohort
        significant_findings: Number of significant findings
    """
    kpis = [
        {"label": "Repositories", "value": f"{total_repos:,}"},
        {"label": "Total Commits", "value": f"{total_commits:,}"},
        {"label": "Total PRs", "value": f"{total_prs:,}"},
        {"label": "Contributors", "value": f"{total_contributors:,}"},
    ]

    if total_releases is not None:
        kpis.append({"label": "Total Releases", "value": f"{total_releases:,}"})

    if significant_findings is not None:
        kpis.append(
            {"label": "Significant Findings", "value": f"{significant_findings:,}"}
        )

    render_kpi_row(kpis, columns=len(kpis))


def render_pre_post_comparison(
    pre_value: float | None,
    post_value: float | None,
    metric_name: str,
    format_str: str = "{:.1f}",
) -> None:
    """Render pre/post comparison cards.

    Args:
        pre_value: Pre-breakpoint value
        post_value: Post-breakpoint value
        metric_name: Name of the metric
        format_str: Format string for values
    """
    col1, col2, col3 = st.columns(3)

    with col1:
        st.metric(
            label=f"Pre-AI Era {metric_name}",
            value=format_str.format(pre_value) if pre_value is not None else "N/A",
        )

    with col2:
        st.metric(
            label=f"Post-AI Era {metric_name}",
            value=format_str.format(post_value) if post_value is not None else "N/A",
        )

    with col3:
        if pre_value is not None and post_value is not None and pre_value != 0:
            delta = post_value - pre_value
            pct_change = (delta / pre_value) * 100
            st.metric(
                label="Change",
                value=f"{pct_change:+.1f}%",
                delta=f"{delta:+.1f}",
            )
        else:
            st.metric(label="Change", value="N/A")


def render_effect_size_badge(effect_size: float | None) -> str:
    """Return HTML badge for effect size.

    Args:
        effect_size: Cohen's d or similar effect size

    Returns:
        HTML string with colored badge
    """
    if effect_size is None:
        return "N/A"

    abs_effect = abs(effect_size)
    if abs_effect < 0.2:
        color = "#888888"
        label = "negligible"
    elif abs_effect < 0.5:
        color = "#2196F3"
        label = "small"
    elif abs_effect < 0.8:
        color = "#FF9800"
        label = "medium"
    else:
        color = "#F44336"
        label = "large"

    direction = "+" if effect_size > 0 else ""
    return f'<span style="background-color:{color};color:white;padding:2px 8px;border-radius:4px;">{direction}{effect_size:.2f} ({label})</span>'
