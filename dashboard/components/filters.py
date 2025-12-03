"""Sidebar filter components for the dashboard."""

from typing import Literal, overload

import streamlit as st

from src.analytics import get_available_clusters, get_available_repos
from src.config import BREAKPOINT_PRESETS, DATE_RANGE, PRIMARY_BREAKPOINT


def _sync_to_url() -> None:
    """Sync session state to URL (deferred import to avoid circular deps)."""
    from dashboard.url_state import sync_to_url

    sync_to_url()


def date_range_selector(
    key_prefix: str = "date",
    default_start: str | None = None,
    default_end: str | None = None,
) -> tuple[str, str]:
    """Render date range selector.

    Args:
        key_prefix: Prefix for session state keys
        default_start: Default start month (YYYY-MM)
        default_end: Default end month (YYYY-MM)

    Returns:
        Tuple of (start_month, end_month)
    """
    start = default_start or DATE_RANGE[0]
    end = default_end or DATE_RANGE[1]

    col1, col2 = st.columns(2)
    with col1:
        start_month = st.text_input(
            "Start Month",
            value=start,
            key=f"{key_prefix}_start",
            help="Format: YYYY-MM",
        )
    with col2:
        end_month = st.text_input(
            "End Month",
            value=end,
            key=f"{key_prefix}_end",
            help="Format: YYYY-MM",
        )

    return start_month, end_month


@overload
def breakpoint_selector(
    allow_multiple: Literal[False] = ...,
    allow_custom: bool = ...,
    key: str = ...,
) -> str: ...


@overload
def breakpoint_selector(
    allow_multiple: Literal[True],
    allow_custom: bool = ...,
    key: str = ...,
) -> list[str]: ...


def breakpoint_selector(
    allow_multiple: bool = False,
    allow_custom: bool = True,
    key: str = "breakpoint",
) -> str | list[str]:
    """Render breakpoint selector with presets.

    Args:
        allow_multiple: Allow selecting multiple breakpoints
        allow_custom: Allow adding custom breakpoint
        key: Session state key

    Returns:
        Selected breakpoint(s) as YYYY-MM string(s)
    """
    # Build options from presets
    options = {preset["name"]: preset["date"] for preset in BREAKPOINT_PRESETS.values()}

    if allow_multiple:
        selected_names = st.multiselect(
            "Breakpoints",
            options=list(options.keys()),
            default=["Copilot GA + ChatGPT"],
            key=key,
            help="Select one or more breakpoints for comparison",
        )
        result = [options[name] for name in selected_names]

        if allow_custom:
            custom = st.text_input(
                "Add custom breakpoint",
                placeholder="YYYY-MM",
                key=f"{key}_custom",
            )
            if custom and len(custom) == 7:
                result.append(custom)

        return result if result else [PRIMARY_BREAKPOINT]
    else:
        selected_name = st.selectbox(
            "Breakpoint",
            options=list(options.keys()),
            index=0,
            key=key,
            help="Select the primary breakpoint for analysis",
        )
        return options[selected_name]


def cluster_filter(
    include_all: bool = True,
    key: str = "cluster",
) -> str | None:
    """Render cluster filter dropdown.

    Args:
        include_all: Include "All Clusters" option
        key: Session state key

    Returns:
        Selected cluster name or None for "All"
    """
    clusters = get_available_clusters()

    if include_all:
        options = ["All Clusters"] + clusters
    else:
        options = clusters

    # Get initial index from session state (may have been set from URL)
    default_value = st.session_state.get(key)
    default_index = 0
    if default_value and default_value in options:
        default_index = options.index(default_value)

    selected = st.selectbox(
        "Cluster",
        options=options,
        index=default_index,
        key=key,
        on_change=_sync_to_url,
    )

    return None if selected == "All Clusters" else selected


def cluster_multiselect(
    include_all: bool = True,
    key: str = "clusters",
) -> list[str] | None:
    """Render multi-select cluster filter.

    Args:
        include_all: Include "All Clusters" option
        key: Session state key

    Returns:
        List of selected clusters, or None for "All Clusters"
    """
    clusters = get_available_clusters()

    if include_all:
        # Use checkbox for "All Clusters"
        all_selected = st.checkbox(
            "All Clusters",
            value=True,
            key=f"{key}_all",
            on_change=_sync_to_url,
        )
        if all_selected:
            return None

    # Get default from session state (may have been set from URL)
    default_value = st.session_state.get(key)
    if default_value and isinstance(default_value, list):
        # Filter to only valid clusters
        default_value = [c for c in default_value if c in clusters]
    else:
        default_value = clusters[:1] if clusters else []

    selected = st.multiselect(
        "Clusters",
        options=clusters,
        default=default_value,
        key=key,
        on_change=_sync_to_url,
    )

    return selected if selected else None


def repo_selector(
    cluster_filter_value: str | None = None,
    key: str = "repo",
) -> int | None:
    """Render single repo selector.

    Args:
        cluster_filter_value: Only show repos from this cluster
        key: Session state key

    Returns:
        Selected repo_id or None
    """
    repos_df = get_available_repos()

    if cluster_filter_value:
        repos_df = repos_df[repos_df["cluster"] == cluster_filter_value]

    if repos_df.empty:
        st.warning("No repos available")
        return None

    # Create display options
    options = repos_df["full_name"].tolist()
    id_map = dict(zip(repos_df["full_name"], repos_df["id"], strict=True))

    selected = st.selectbox(
        "Repository",
        options=options,
        key=key,
    )

    return id_map.get(selected)


def repo_multiselect(
    cluster_filter_value: str | list[str] | None = None,
    max_selections: int | None = None,
    key: str = "repos",
) -> list[int]:
    """Render multi-repo selector.

    Args:
        cluster_filter_value: Only show repos from these cluster(s)
        max_selections: Maximum number of selections
        key: Session state key

    Returns:
        List of selected repo_ids
    """
    repos_df = get_available_repos()

    if cluster_filter_value:
        if isinstance(cluster_filter_value, str):
            repos_df = repos_df[repos_df["cluster"] == cluster_filter_value]
        else:
            repos_df = repos_df[repos_df["cluster"].isin(cluster_filter_value)]

    if repos_df.empty:
        st.warning("No repos available")
        return []

    # Create display options
    options = repos_df["full_name"].tolist()
    id_map = dict(zip(repos_df["full_name"], repos_df["id"], strict=True))
    name_map = {v: k for k, v in id_map.items()}

    # Get default from session state (may have been set from URL as IDs)
    default_ids = st.session_state.get(key)
    if default_ids and isinstance(default_ids, list):
        # Convert IDs to names, filter to valid ones
        default_names = [name_map.get(rid) for rid in default_ids if rid in name_map]
        default_names = [n for n in default_names if n]
    else:
        default_names = options[:3] if len(options) >= 3 else options

    selected = st.multiselect(
        "Repositories",
        options=options,
        default=default_names,
        key=key,
        max_selections=max_selections,
        on_change=_sync_to_url,
    )

    return [id_map[name] for name in selected]


def metric_selector(
    available_metrics: list[str] | None = None,
    key: str = "metric",
) -> str:
    """Render metric selector.

    Args:
        available_metrics: List of available metrics (None for defaults)
        key: Session state key

    Returns:
        Selected metric name
    """
    default_metrics = [
        "commits",
        "unique_authors",
        "lines_added",
        "lines_per_commit",
        "prs_opened",
        "prs_merged",
        "pr_merge_time",
        "issues_opened",
        "issues_closed",
        "issue_close_time",
        "releases",
        "days_since_release",
    ]

    metrics = available_metrics or default_metrics

    # Create display labels
    labels = {
        "commits": "Commits",
        "unique_authors": "Unique Authors",
        "lines_added": "Lines Added",
        "lines_deleted": "Lines Deleted",
        "lines_per_commit": "Lines per Commit",
        "prs_opened": "PRs Opened",
        "prs_merged": "PRs Merged",
        "pr_merge_time": "PR Merge Time (days)",
        "first_timer_prs": "First-timer PRs",
        "first_timer_merged": "First-timer PRs Merged",
        "issues_opened": "Issues Opened",
        "issues_closed": "Issues Closed",
        "issue_close_time": "Issue Close Time (days)",
        "releases": "Releases",
        "days_since_release": "Days Between Releases",
    }

    display_options = [labels.get(m, m) for m in metrics]
    label_to_metric = dict(zip(display_options, metrics, strict=True))
    metric_to_label = {v: k for k, v in label_to_metric.items()}

    # Get default from session state (may have been set from URL as metric key)
    default_metric = st.session_state.get(key)
    default_index = 0
    if default_metric and default_metric in metric_to_label:
        default_label = metric_to_label[default_metric]
        if default_label in display_options:
            default_index = display_options.index(default_label)

    selected_label = st.selectbox(
        "Metric",
        options=display_options,
        index=default_index,
        key=key,
        on_change=_sync_to_url,
    )

    return label_to_metric[selected_label]


def alpha_selector(key: str = "alpha") -> float:
    """Render significance level selector.

    Args:
        key: Session state key

    Returns:
        Selected alpha level
    """
    options = {
        "0.01 (99% confidence)": 0.01,
        "0.05 (95% confidence)": 0.05,
        "0.10 (90% confidence)": 0.10,
    }
    value_to_label = {v: k for k, v in options.items()}
    option_list = list(options.keys())

    # Get default from session state (may have been set from URL as float)
    default_alpha = st.session_state.get(key)
    default_index = 1  # Default to 0.05
    if default_alpha and default_alpha in value_to_label:
        default_label = value_to_label[default_alpha]
        if default_label in option_list:
            default_index = option_list.index(default_label)

    selected = st.selectbox(
        "Significance Level",
        options=option_list,
        index=default_index,
        key=key,
        on_change=_sync_to_url,
    )

    return options[selected]
