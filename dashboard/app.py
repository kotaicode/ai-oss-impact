"""AI OSS Impact Dashboard - Main Entry Point.

Run with: uv run streamlit run dashboard/app.py
"""

import streamlit as st

# Page config must be first Streamlit command
st.set_page_config(
    page_title="AI OSS Impact Study",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Load Martel font
st.markdown(
    '<link href="https://fonts.googleapis.com/css2?family=Martel:wght@400;600;700&display=swap" rel="stylesheet">',
    unsafe_allow_html=True,
)

# Custom styling
st.markdown(
    """
    <style>
    /* Hide auto-generated page links */
    [data-testid="stSidebarNav"] {display: none;}

    /* Martel font for all text (excluding expander internals) */
    html, body, [class*="css"], .stApp, .stMarkdown, p, span, div {
        font-family: 'Martel', serif !important;
    }

    h1, h2, h3, h4, h5, h6,
    .stTitle, [data-testid="stHeading"] {
        font-family: 'Martel', serif !important;
        font-weight: 700 !important;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


def render_page_header(title: str) -> None:
    """Render page header with title and breakpoint dropdown."""
    from dashboard.components.timeline import render_breakpoint_dropdown

    title_col, dropdown_col = st.columns([3, 1])

    with title_col:
        st.header(title)

    with dropdown_col:
        render_breakpoint_dropdown()

    # Small subtitle with current breakpoint
    breakpoint_name = st.session_state.get("breakpoint_name", "AI-assisted coding")
    breakpoint_date = st.session_state.get("breakpoint", "2022-10")
    st.caption(f"Comparing before/after **{breakpoint_name}** ({breakpoint_date})")


def main() -> None:
    """Main dashboard entry point."""
    # Main title in sidebar
    st.sidebar.title("AI OSS Impact Study")

    pages = {
        "Overview": "pages.1_overview",
        "Repo Explorer": "pages.2_repo_explorer",
        "Cluster Analysis": "pages.3_cluster_analysis",
        "Statistical Analysis": "pages.4_statistical",
        "AI Adoption": "pages.5_ai_adoption",
        "Data Model": "pages.6_data_model",
    }

    # Use radio buttons for navigation
    selection = st.sidebar.radio(
        "Go to",
        list(pages.keys()),
        label_visibility="collapsed",
    )

    # Render page header and content
    if selection == "Overview":
        render_page_header("Overview")
        from dashboard.pages import overview

        overview.render()
    elif selection == "Repo Explorer":
        render_page_header("Repo Explorer")
        from dashboard.pages import repo_explorer

        repo_explorer.render()
    elif selection == "Cluster Analysis":
        render_page_header("Cluster Analysis")
        from dashboard.pages import cluster_analysis

        cluster_analysis.render()
    elif selection == "Statistical Analysis":
        render_page_header("Statistical Analysis")
        from dashboard.pages import statistical

        statistical.render()
    elif selection == "AI Adoption":
        render_page_header("AI Adoption")
        from dashboard.pages import ai_adoption

        ai_adoption.render()
    elif selection == "Data Model":
        render_page_header("Data Model")
        from dashboard.pages import data_model

        data_model.render()

    # Footer with dynamic breakpoint info
    st.sidebar.markdown("---")
    breakpoint_name = st.session_state.get("breakpoint_name", "Copilot GA + ChatGPT")
    breakpoint_date = st.session_state.get("breakpoint", "2022-10")
    st.sidebar.markdown(
        f"""
        **Data Range**: 2020-01 to 2025-10

        **Current Breakpoint**: {breakpoint_name}
        ({breakpoint_date})

        **Repos Analyzed**: 21 across 9 clusters
        """
    )


if __name__ == "__main__":
    main()
