"""Timeline component for breakpoint selection."""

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


def render_breakpoint_timeline() -> str:
    """Render breakpoint timeline slider at top of page.

    The slider shows predefined AI milestones sorted by date.
    Selection persists across pages via st.session_state.

    Returns:
        Selected breakpoint date (YYYY-MM)
    """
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

    # Show available breakpoints as reference
    st.caption(
        "**Available breakpoints:** " + " → ".join([p["name"] for _, p in options])
    )

    # Render slider
    selected_label = st.select_slider(
        "Select AI Milestone Breakpoint",
        options=labels,
        value=current_label,
        key="timeline_slider",
        help="Drag to select breakpoint. Data before this date is 'pre-AI era'.",
    )

    # Update session state
    st.session_state.breakpoint = label_to_date[selected_label]

    # Store breakpoint name for use elsewhere
    info = get_breakpoint_info(st.session_state.breakpoint)
    if info:
        st.session_state.breakpoint_name = info["name"]
        st.session_state.breakpoint_description = info["description"]
        st.caption(f"📍 **{info['name']}** ({info['date']}): {info['description']}")

    return str(st.session_state.breakpoint)
