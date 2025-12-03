"""Timeline/breakpoint selection components."""

import streamlit as st

from src.config import BREAKPOINT_PRESETS, PRIMARY_BREAKPOINT


def get_breakpoint_info(date: str) -> dict | None:
    """Get breakpoint info for a date.

    Args:
        date: YYYY-MM format date

    Returns:
        Preset dict with name, date, description or None if not found
    """
    for preset in BREAKPOINT_PRESETS.values():
        if preset["date"] == date:
            return preset
    return None


def render_breakpoint_dropdown() -> str:
    """Render breakpoint dropdown selector.

    A compact dropdown for selecting AI milestone breakpoints.
    Selection persists across pages via st.session_state and URL.

    Returns:
        Selected breakpoint date (YYYY-MM)
    """
    from dashboard.url_state import sync_to_url

    # Initialize session state if needed
    if "breakpoint" not in st.session_state:
        st.session_state.breakpoint = PRIMARY_BREAKPOINT

    # Build sorted options from BREAKPOINT_PRESETS (chronological order)
    options = sorted(BREAKPOINT_PRESETS.items(), key=lambda x: x[1]["date"])
    labels = [f"{p['name']} ({p['date']})" for _, p in options]
    dates = [p["date"] for _, p in options]

    # Create mappings
    date_to_label = dict(zip(dates, labels, strict=True))
    label_to_date = dict(zip(labels, dates, strict=True))

    # Find current label (default to first if not found)
    current_label = date_to_label.get(st.session_state.breakpoint, labels[0])
    current_index = labels.index(current_label) if current_label in labels else 0

    def on_change() -> None:
        """Update session state and sync to URL on breakpoint change."""
        selected = st.session_state.breakpoint_dropdown
        st.session_state.breakpoint = label_to_date[selected]
        info = get_breakpoint_info(st.session_state.breakpoint)
        if info:
            st.session_state.breakpoint_name = info["name"]
            st.session_state.breakpoint_description = info["description"]
        sync_to_url()

    # Render dropdown
    selected_label = st.selectbox(
        "Choose your breakpoint",
        options=labels,
        index=current_index,
        key="breakpoint_dropdown",
        on_change=on_change,
    )

    # Update session state (for initial render without on_change)
    st.session_state.breakpoint = label_to_date[selected_label]

    # Store breakpoint name for use elsewhere
    info = get_breakpoint_info(st.session_state.breakpoint)
    if info:
        st.session_state.breakpoint_name = info["name"]
        st.session_state.breakpoint_description = info["description"]

    return str(st.session_state.breakpoint)


# Keep old function for backwards compatibility if needed
def render_breakpoint_timeline() -> str:
    """Render breakpoint timeline slider (deprecated, use render_breakpoint_dropdown)."""
    return render_breakpoint_dropdown()
