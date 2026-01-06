"""Export utilities for CSV download and permalink generation."""

import os
import urllib.parse
from datetime import datetime

import pandas as pd
import streamlit as st

# Production URL for deployed dashboard
DEPLOYED_URL = "https://ai-oss-impact-study.kotaicode.solutions/"
LOCAL_URL = "http://localhost:8501/"


def _get_base_url() -> str:
    """Detect the appropriate base URL for permalinks.

    Checks in order:
    1. DASHBOARD_URL environment variable (explicit override)
    2. Streamlit context headers for Host detection
    3. Falls back to deployed URL if host looks like production, else localhost
    """
    # Allow explicit override via env var
    env_url = os.environ.get("DASHBOARD_URL")
    if env_url:
        return env_url.rstrip("/") + "/"

    # Try to detect from Streamlit context
    try:
        headers = st.context.headers
        host = headers.get("Host", "")

        if "localhost" in host or "127.0.0.1" in host:
            # Extract port if present
            if ":" in host:
                port = host.split(":")[-1]
                return f"http://localhost:{port}/"
            return LOCAL_URL

        # Production or other deployment
        if host:
            # Use HTTPS for non-localhost
            return f"https://{host}/"
    except Exception:
        # Streamlit context not available (older versions or edge cases)
        pass

    # Default to deployed URL (safer for sharing)
    return DEPLOYED_URL


def csv_download_button(
    df: pd.DataFrame,
    filename: str,
    label: str = "Download CSV",
    key: str | None = None,
) -> None:
    """Add a CSV download button for a DataFrame.

    Args:
        df: DataFrame to export
        filename: Name for the downloaded file (without .csv extension)
        label: Button label text
        key: Unique key for the button (required if multiple buttons on same page)
    """
    csv_data = df.to_csv(index=False)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    full_filename = f"{filename}_{timestamp}.csv"

    st.download_button(
        label=f"📥 {label}",
        data=csv_data,
        file_name=full_filename,
        mime="text/csv",
        key=key,
    )


def get_current_permalink(base_url: str | None = None) -> str:
    """Generate permalink for current dashboard state.

    Args:
        base_url: Base URL for the dashboard. If None, auto-detects from environment.

    Returns:
        Full URL with current query parameters
    """
    if base_url is None:
        base_url = _get_base_url()

    params = st.query_params.to_dict()
    if params:
        query_string = urllib.parse.urlencode(params)
        return f"{base_url}?{query_string}"
    return base_url


def permalink_display(
    label: str = "Share this view",
    base_url: str | None = None,
    key: str | None = None,
) -> None:
    """Display current permalink with copy functionality.

    Uses st.code which includes a copy button in Streamlit 1.28+.

    Args:
        label: Label to display above the permalink
        base_url: Base URL for the dashboard
        key: Unique key for the expander
    """
    url = get_current_permalink(base_url)

    with st.expander(f"🔗 {label}", expanded=False):
        st.code(url, language=None)
        st.caption("Click the copy icon to copy this URL")


def export_section(
    df: pd.DataFrame,
    filename: str,
    csv_label: str = "Download CSV",
    show_permalink: bool = True,
    key_prefix: str = "",
) -> None:
    """Render a complete export section with CSV download and permalink.

    Args:
        df: DataFrame to export
        filename: Base filename for CSV
        csv_label: Label for CSV download button
        show_permalink: Whether to show permalink
        key_prefix: Prefix for unique keys
    """
    col1, col2 = st.columns([1, 1])

    with col1:
        csv_download_button(
            df=df,
            filename=filename,
            label=csv_label,
            key=f"{key_prefix}_csv" if key_prefix else None,
        )

    with col2:
        if show_permalink:
            permalink_display(
                label="Share this view",
                key=f"{key_prefix}_permalink" if key_prefix else None,
            )
