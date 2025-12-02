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

    /* Martel font for all text */
    html, body, [class*="css"], .stApp, .stMarkdown, p, span, div, label {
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


def main() -> None:
    """Main dashboard entry point."""
    st.title("AI OSS Impact Study")
    st.markdown(
        """
        Measuring observable changes in open source development patterns
        before/after AI-assisted coding adoption (October 2022).
        """
    )

    # Navigation
    st.sidebar.title("Navigation")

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

    # Import and render selected page
    if selection == "Overview":
        from dashboard.pages import overview

        overview.render()
    elif selection == "Repo Explorer":
        from dashboard.pages import repo_explorer

        repo_explorer.render()
    elif selection == "Cluster Analysis":
        from dashboard.pages import cluster_analysis

        cluster_analysis.render()
    elif selection == "Statistical Analysis":
        from dashboard.pages import statistical

        statistical.render()
    elif selection == "AI Adoption":
        from dashboard.pages import ai_adoption

        ai_adoption.render()
    elif selection == "Data Model":
        from dashboard.pages import data_model

        data_model.render()

    # Footer
    st.sidebar.markdown("---")
    st.sidebar.markdown(
        """
        **Data Range**: 2020-01 to 2025-10

        **Primary Breakpoint**: October 2022
        (Copilot GA + ChatGPT launch)

        **Repos Analyzed**: 21 across 9 clusters
        """
    )


if __name__ == "__main__":
    main()
