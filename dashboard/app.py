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

# SEO Meta Tags
st.markdown(
    """
    <meta name="description" content="Interactive dashboard analyzing AI's impact on open source development patterns across 21 major repositories. Compare commit velocity, PR cycles, and contributor activity before and after AI coding tools.">
    <meta name="keywords" content="AI, open source, GitHub, Copilot, ChatGPT, development metrics, software engineering">
    <meta name="author" content="AI OSS Impact Study">

    <!-- Open Graph -->
    <meta property="og:title" content="AI OSS Impact Study - Interactive Dashboard">
    <meta property="og:description" content="Analyzing how AI coding tools changed open source development patterns">
    <meta property="og:type" content="website">

    <!-- Twitter Card -->
    <meta name="twitter:card" content="summary">
    <meta name="twitter:title" content="AI OSS Impact Study">
    <meta name="twitter:description" content="Interactive analysis of AI's impact on open source development">

    <!-- Theme Color -->
    <meta name="theme-color" content="#667eea">

    <!-- Preconnect for fonts -->
    <link rel="preconnect" href="https://fonts.googleapis.com">
    <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
    """,
    unsafe_allow_html=True,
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

    /* Martel font for text elements (excluding icons) */
    html, body, [class*="css"], .stApp, .stMarkdown, p {
        font-family: 'Martel', serif !important;
    }

    /* Apply to text containers but not icon spans */
    .stMarkdown span, .stMarkdown div,
    [data-testid="stText"], [data-testid="stCaption"],
    .stSelectbox, .stMultiSelect, .stRadio, .stCheckbox {
        font-family: 'Martel', serif !important;
    }

    h1, h2, h3, h4, h5, h6,
    .stTitle, [data-testid="stHeading"] {
        font-family: 'Martel', serif !important;
        font-weight: 700 !important;
    }

    /* Hide Streamlit branding */
    footer {visibility: hidden;}
    #MainMenu {visibility: hidden;}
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
    from dashboard.url_state import init_from_url, sync_to_url

    # Initialize session state from URL on first load
    init_from_url()

    # Main title in sidebar
    st.sidebar.title("AI OSS Impact Study")

    # Sidebar description
    st.sidebar.markdown(
        """
        <p style="font-size: 0.9em; color: #666; margin-top: -10px;">
        Comparing development patterns across 21 open source projects to measure
        AI's impact on commit velocity, PR cycles, and contributor activity.
        </p>
        <p style="font-size: 0.85em; color: #888;">
        📚 See <strong>Data Model</strong> for the full repo list and methodology.
        </p>
        """,
        unsafe_allow_html=True,
    )

    # Disclaimer banner
    st.sidebar.markdown(
        """
        <div style="background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
                    color: white; padding: 12px 16px; border-radius: 8px;
                    margin: 10px 0; text-align: center; font-weight: 600;
                    box-shadow: 0 2px 8px rgba(102, 126, 234, 0.4);">
            ⚠️ Correlation ≠ Causation
        </div>
        """,
        unsafe_allow_html=True,
    )

    pages = {
        "Overview": "pages.1_overview",
        "Repo Explorer": "pages.2_repo_explorer",
        "Cluster Analysis": "pages.3_cluster_analysis",
        "Statistical Analysis": "pages.4_statistical",
        "AI Adoption": "pages.5_ai_adoption",
        "Data Model": "pages.6_data_model",
    }

    # Get initial page from session state (may have been set from URL)
    page_list = list(pages.keys())
    initial_page = st.session_state.get("current_page", "Overview")
    initial_index = page_list.index(initial_page) if initial_page in page_list else 0

    def on_page_change() -> None:
        """Sync page selection to URL."""
        st.session_state.current_page = st.session_state._nav_radio
        sync_to_url()

    # Use radio buttons for navigation
    selection = st.sidebar.radio(
        "Go to",
        page_list,
        index=initial_index,
        key="_nav_radio",
        on_change=on_page_change,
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

        **Current Breakpoint**: {breakpoint_name} ({breakpoint_date})

        **Repos Analyzed**: 21 across 9 clusters

        [GitHub](https://github.com/sillyfellow/ai-oss-impact) ·
        [Report Issue](https://github.com/sillyfellow/ai-oss-impact/issues)
        """
    )
    st.sidebar.markdown(
        """
        <div style="font-size: 0.8em; color: #888; margin-top: 1rem; padding-top: 0.5rem;
                    border-top: 1px solid #eee;">
            © 2025 KotaiCode GmbH<br>
            <a href="mailto:core@kotaico.de" style="color: #667eea;">Contact</a> ·
            <a href="https://ai-oss-impact-study.kotaicode.solutions/imprint" target="_blank" style="color: #667eea;">Imprint</a>
        </div>
        """,
        unsafe_allow_html=True,
    )


if __name__ == "__main__":
    main()
