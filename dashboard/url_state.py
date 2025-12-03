"""URL state management for dashboard persistence.

Enables shareable, bookmarkable URLs that preserve dashboard state.
"""

import streamlit as st

from src.config import PRIMARY_BREAKPOINT

# Page name mapping (URL param -> display name)
PAGE_MAP = {
    "overview": "Overview",
    "repo_explorer": "Repo Explorer",
    "cluster": "Cluster Analysis",
    "statistical": "Statistical Analysis",
    "ai_adoption": "AI Adoption",
    "data_model": "Data Model",
}
REVERSE_PAGE_MAP = {v: k for k, v in PAGE_MAP.items()}

# Defaults when params are missing
DEFAULTS = {
    "p": "overview",
    "bp": PRIMARY_BREAKPOINT,
    "a": "0.05",
    "m": "commits",
    "vm": "within",
}


def init_from_url() -> None:
    """Initialize session state from URL parameters on first load."""
    if st.session_state.get("_url_initialized"):
        return

    params = st.query_params

    # Page navigation
    page_key = params.get("p", DEFAULTS["p"])
    st.session_state.current_page = PAGE_MAP.get(page_key, "Overview")

    # Global breakpoint
    bp = params.get("bp")
    if bp:
        st.session_state.breakpoint = bp
        # Also set breakpoint_name if we can find it
        from src.config import BREAKPOINT_PRESETS

        for preset in BREAKPOINT_PRESETS.values():
            if preset["date"] == bp:
                st.session_state.breakpoint_name = preset["name"]
                break

    # Clusters (multi)
    if "cs" in params:
        cs_value = params["cs"]
        if cs_value:
            st.session_state.clusters = cs_value.split(",")

    # Repos (multi, as IDs)
    if "r" in params:
        r_value = params["r"]
        if r_value:
            st.session_state.repos = [int(x) for x in r_value.split(",") if x.isdigit()]

    # Single cluster
    if "c" in params:
        st.session_state.cluster = params["c"]

    # Metric
    if "m" in params:
        st.session_state.metric = params["m"]

    # Alpha
    if "a" in params:
        try:
            st.session_state.alpha = float(params["a"])
        except ValueError:
            pass

    # View mode (cluster analysis)
    if "vm" in params:
        vm = params["vm"]
        st.session_state.view_mode = (
            "Within Cluster" if vm == "within" else "Across Clusters"
        )

    # Cluster comparison
    if "ca" in params:
        st.session_state.cluster_a = params["ca"]
    if "cb" in params:
        st.session_state.cluster_b = params["cb"]

    st.session_state._url_initialized = True


def sync_to_url() -> None:
    """Sync current session state to URL parameters."""
    params: dict[str, str] = {}

    # Page (always include)
    current_page = st.session_state.get("current_page", "Overview")
    params["p"] = REVERSE_PAGE_MAP.get(current_page, "overview")

    # Breakpoint (only if non-default)
    bp = st.session_state.get("breakpoint")
    if bp and bp != DEFAULTS["bp"]:
        params["bp"] = bp

    # Clusters (multi)
    clusters = st.session_state.get("clusters")
    if clusters and isinstance(clusters, list) and len(clusters) > 0:
        params["cs"] = ",".join(clusters)

    # Repos (multi)
    repos = st.session_state.get("repos")
    if repos and isinstance(repos, list) and len(repos) > 0:
        params["r"] = ",".join(str(r) for r in repos)

    # Single cluster
    cluster = st.session_state.get("cluster")
    if cluster:
        params["c"] = cluster

    # Metric (only if non-default)
    metric = st.session_state.get("metric")
    if metric and metric != DEFAULTS["m"]:
        params["m"] = metric

    # Alpha (only if non-default)
    alpha = st.session_state.get("alpha")
    if alpha and str(alpha) != DEFAULTS["a"]:
        params["a"] = str(alpha)

    # View mode
    vm = st.session_state.get("view_mode")
    if vm:
        params["vm"] = "within" if "Within" in vm else "across"

    # Cluster comparison
    if st.session_state.get("cluster_a"):
        params["ca"] = st.session_state.cluster_a
    if st.session_state.get("cluster_b"):
        params["cb"] = st.session_state.cluster_b

    # Update URL
    st.query_params.from_dict(params)
