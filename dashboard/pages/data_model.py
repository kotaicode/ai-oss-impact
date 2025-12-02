"""Data Model page - ERD and schema documentation."""

import pandas as pd
import streamlit as st

from src.analytics import get_available_repos, load_cohort_data
from src.config import AI_KEYWORDS, BREAKPOINT_PRESETS


def render() -> None:
    """Render the data model page."""
    st.header("Data Model & Documentation")

    # Tabs for different sections
    tab1, tab2, tab3, tab4, tab5 = st.tabs(
        [
            "Repository Catalog",
            "Data Coverage",
            "ERD Diagram",
            "Table Schemas",
            "Available Metrics",
        ]
    )

    with tab1:
        render_repo_catalog()

    with tab2:
        render_coverage()

    with tab3:
        render_erd()

    with tab4:
        render_schemas()

    with tab5:
        render_metrics()


def render_repo_catalog() -> None:
    """Render the repository catalog with clusters and repo details."""
    st.subheader("Repository Catalog")

    repos_df = get_available_repos()
    cohort_data = load_cohort_data()

    if repos_df.empty:
        st.warning("No repositories found in database.")
        return

    # Summary metrics
    n_repos = len(repos_df)
    n_clusters = int(repos_df["cluster"].nunique())
    col1, col2 = st.columns(2)
    with col1:
        st.metric("Total Repositories", n_repos)
    with col2:
        st.metric("Clusters", n_clusters)

    st.markdown("---")

    # Clusters overview
    st.markdown("### Clusters")
    st.markdown(
        "Repositories are grouped into clusters based on their primary use case "
        "and technology stack."
    )

    # Group repos by cluster
    clusters = repos_df.groupby("cluster")

    for cluster_name, cluster_repos in clusters:
        repo_count = len(cluster_repos)
        with st.expander(f"**{cluster_name}** ({repo_count} repos)", expanded=False):
            for _, repo in cluster_repos.iterrows():
                repo_id = int(repo["id"])  # type: ignore[arg-type]
                full_name = repo["full_name"]
                language = repo.get("language", "Unknown")
                stars = repo.get("stars", 0)

                # Get stats from cohort data if available
                commits = prs = issues = contributors = 0
                if repo_id in cohort_data:
                    rd = cohort_data[repo_id]
                    if not rd.commits.empty:
                        commits = int(rd.commits["commit_count"].sum())
                    if not rd.prs.empty:
                        prs = int(rd.prs["opened_count"].sum())
                    if not rd.issues.empty:
                        issues = int(rd.issues["opened_count"].sum())
                    contributors = len(rd.contributors)

                st.markdown(
                    f"**[{full_name}](https://github.com/{full_name})** "
                    f"· {language} · ⭐ {stars:,}"
                )
                st.caption(
                    f"Commits: {commits:,} · PRs: {prs:,} · "
                    f"Issues: {issues:,} · Contributors: {contributors:,}"
                )

    st.markdown("---")

    # Full repository table
    st.markdown("### All Repositories")

    # Build comprehensive table
    table_data = []
    for _, repo in repos_df.iterrows():
        repo_id = int(repo["id"])  # type: ignore[arg-type]
        row = {
            "Repository": repo["full_name"],
            "Cluster": repo["cluster"],
            "Language": repo.get("language", "Unknown"),
            "Stars": repo.get("stars", 0),
            "Commits": 0,
            "PRs": 0,
            "Issues": 0,
            "Contributors": 0,
        }
        if repo_id in cohort_data:
            rd = cohort_data[repo_id]
            if not rd.commits.empty:
                row["Commits"] = int(rd.commits["commit_count"].sum())
            if not rd.prs.empty:
                row["PRs"] = int(rd.prs["opened_count"].sum())
            if not rd.issues.empty:
                row["Issues"] = int(rd.issues["opened_count"].sum())
            row["Contributors"] = len(rd.contributors)
        table_data.append(row)

    table_df = pd.DataFrame(table_data)
    table_df = table_df.sort_values("Stars", ascending=False)

    # Format numbers with commas
    st.dataframe(
        table_df.style.format(
            {
                "Stars": "{:,}",
                "Commits": "{:,}",
                "PRs": "{:,}",
                "Issues": "{:,}",
                "Contributors": "{:,}",
            }
        ),
        use_container_width=True,
        hide_index=True,
    )


def render_erd() -> None:
    """Render the ERD diagram."""
    st.subheader("Entity Relationship Diagram")

    st.markdown(
        """
        The database consists of 8 tables tracking GitHub repository metrics
        over time. All monthly tables are keyed by `(repo_id, month)`.
        """
    )

    # Mermaid diagram
    erd_code = """
```mermaid
erDiagram
    repos ||--o{ commits_monthly : "has"
    repos ||--o{ prs_monthly : "has"
    repos ||--o{ issues_monthly : "has"
    repos ||--o{ releases : "has"
    repos ||--o{ contributors : "has"
    repos ||--|| repo_clones : "cloned as"

    repos {
        int id PK
        text full_name UK
        text language
        text cluster
        int stars
        datetime created_at
        text collection_status
    }

    commits_monthly {
        int repo_id FK
        text month UK
        int commit_count
        int unique_authors
        int lines_added
        int lines_deleted
        int ai_mention_count
    }

    prs_monthly {
        int repo_id FK
        text month UK
        int opened_count
        int merged_count
        real avg_time_to_merge_days
        int first_time_contributor_prs
        int ai_mention_count
    }

    issues_monthly {
        int repo_id FK
        text month UK
        int opened_count
        int closed_count
        real avg_time_to_close_days
        int ai_mention_count
    }

    releases {
        int repo_id FK
        text tag_name UK
        datetime published_at
        text month
    }

    contributors {
        int repo_id FK
        text username UK
        datetime first_contribution_date
        int total_prs
        bool is_ai_era_joiner
    }
```
    """
    st.markdown(erd_code)

    st.info(
        "Note: Mermaid diagrams may not render in all Streamlit deployments. "
        "The schema is described in the Table Schemas tab."
    )


def render_schemas() -> None:
    """Render table schema documentation."""
    st.subheader("Table Schemas")

    schemas = {
        "repos": {
            "description": "Repository metadata and collection status",
            "columns": [
                ("id", "INTEGER", "Primary key, auto-increment"),
                ("full_name", "TEXT", "GitHub full name (e.g., 'facebook/react')"),
                ("language", "TEXT", "Primary programming language"),
                ("cluster", "TEXT", "Logical grouping (e.g., 'js-frontend')"),
                ("stars", "INTEGER", "GitHub star count at collection time"),
                ("created_at", "DATETIME", "Repository creation date"),
                ("collection_status", "TEXT", "pending|git_complete|completed|failed"),
            ],
        },
        "commits_monthly": {
            "description": "Monthly aggregated commit statistics",
            "columns": [
                ("repo_id", "INTEGER", "Foreign key to repos"),
                ("month", "TEXT", "Month in YYYY-MM format"),
                ("commit_count", "INTEGER", "Total commits in month"),
                ("unique_authors", "INTEGER", "Distinct committers"),
                ("lines_added", "INTEGER", "Total lines added"),
                ("lines_deleted", "INTEGER", "Total lines deleted"),
                ("ai_mention_count", "INTEGER", "Commits with AI keywords"),
            ],
        },
        "prs_monthly": {
            "description": "Monthly aggregated PR statistics",
            "columns": [
                ("repo_id", "INTEGER", "Foreign key to repos"),
                ("month", "TEXT", "Month in YYYY-MM format"),
                ("opened_count", "INTEGER", "PRs opened in month"),
                ("merged_count", "INTEGER", "PRs merged in month"),
                ("avg_time_to_merge_days", "REAL", "Average days to merge"),
                ("first_time_contributor_prs", "INTEGER", "First-timer PRs"),
                ("ai_mention_count", "INTEGER", "PRs with AI keywords"),
            ],
        },
        "issues_monthly": {
            "description": "Monthly aggregated issue statistics",
            "columns": [
                ("repo_id", "INTEGER", "Foreign key to repos"),
                ("month", "TEXT", "Month in YYYY-MM format"),
                ("opened_count", "INTEGER", "Issues opened"),
                ("closed_count", "INTEGER", "Issues closed"),
                ("avg_time_to_close_days", "REAL", "Average days to close"),
                ("ai_mention_count", "INTEGER", "Issues with AI keywords"),
            ],
        },
        "contributors": {
            "description": "Repository contributors derived from PR data",
            "columns": [
                ("repo_id", "INTEGER", "Foreign key to repos"),
                ("username", "TEXT", "GitHub username"),
                ("first_contribution_date", "DATETIME", "Date of first PR"),
                ("total_prs", "INTEGER", "Total PRs from contributor"),
                ("is_ai_era_joiner", "BOOLEAN", "Joined after Oct 2022"),
            ],
        },
        "releases": {
            "description": "Repository releases/tags",
            "columns": [
                ("repo_id", "INTEGER", "Foreign key to repos"),
                ("tag_name", "TEXT", "Git tag/release name"),
                ("published_at", "DATETIME", "Release publication date"),
                ("month", "TEXT", "Month derived from published_at"),
            ],
        },
    }

    for table_name, info in schemas.items():
        with st.expander(f"📋 {table_name}", expanded=False):
            st.markdown(f"*{info['description']}*")
            st.markdown("| Column | Type | Description |")
            st.markdown("|--------|------|-------------|")
            for col, dtype, desc in info["columns"]:
                st.markdown(f"| `{col}` | {dtype} | {desc} |")


def render_metrics() -> None:
    """Render available metrics documentation."""
    st.subheader("Available Metrics")

    col1, col2 = st.columns(2)

    with col1:
        st.markdown("### Stored Metrics")
        st.markdown(
            """
            **Commit Metrics:**
            - `commit_count` - Total commits per month
            - `unique_authors` - Distinct committers per month
            - `lines_added` - Total lines added
            - `lines_deleted` - Total lines deleted
            - `ai_mention_count` - Commits mentioning AI tools

            **PR Metrics:**
            - `opened_count` - PRs opened per month
            - `merged_count` - PRs merged per month
            - `avg_time_to_merge_days` - Average merge time
            - `first_time_contributor_prs` - First-timer PRs
            - `first_time_contributor_merged` - First-timer PRs merged

            **Issue Metrics:**
            - `opened_count` - Issues opened per month
            - `closed_count` - Issues closed per month
            - `avg_time_to_close_days` - Average close time
            """
        )

    with col2:
        st.markdown("### Derived Metrics")
        st.markdown(
            """
            **Computed on-the-fly:**
            - `merge_rate` - merged/opened × 100
            - `first_timer_success_rate` - first-timer merged/opened × 100
            - `net_code_change` - lines_added - lines_deleted
            - `churn_rate` - deleted/total_changes × 100
            - `author_productivity` - commits/unique_authors
            - `issue_velocity` - closed/opened ratio
            - `ai_mention_rate` - AI mentions/total activity × 100

            **Statistical Metrics:**
            - `pre_mean` / `post_mean` - Period averages
            - `effect_size` - Cohen's d
            - `p_value` - Statistical significance
            - `slope_change` - Trend acceleration
            """
        )

    st.markdown("### AI Keywords Tracked")
    st.markdown(
        "The following keywords are searched in commit messages and PR content:"
    )
    st.code(", ".join(AI_KEYWORDS), language=None)

    st.markdown("### Breakpoint Presets")
    for preset in BREAKPOINT_PRESETS.values():
        st.markdown(
            f"- **{preset['name']}** ({preset['date']}): {preset['description']}"
        )


def render_coverage() -> None:
    """Render data coverage summary."""
    st.subheader("Data Coverage")

    cohort_data = load_cohort_data()

    if not cohort_data:
        st.warning("No data loaded.")
        return

    repos_df = get_available_repos()

    # Aggregate stats
    total_commits = 0
    total_prs = 0
    total_issues = 0
    total_contributors = 0
    total_releases = 0
    min_month = "9999-12"
    max_month = "0000-01"

    for repo_data in cohort_data.values():
        if not repo_data.commits.empty:
            total_commits += repo_data.commits["commit_count"].sum()
            min_month = min(min_month, repo_data.commits["month"].min())
            max_month = max(max_month, repo_data.commits["month"].max())
        if not repo_data.prs.empty:
            total_prs += repo_data.prs["opened_count"].sum()
        if not repo_data.issues.empty:
            total_issues += repo_data.issues["opened_count"].sum()
        total_contributors += len(repo_data.contributors)
        total_releases += len(repo_data.releases)

    # Summary metrics
    st.markdown("### Aggregate Statistics")
    col1, col2, col3 = st.columns(3)
    with col1:
        st.metric("Repositories", len(repos_df))
        st.metric("Clusters", int(repos_df["cluster"].nunique()))
    with col2:
        st.metric("Total Commits", f"{int(total_commits):,}")
        st.metric("Total PRs", f"{int(total_prs):,}")
    with col3:
        st.metric("Total Issues", f"{int(total_issues):,}")
        st.metric("Total Contributors", f"{total_contributors:,}")

    st.markdown("---")

    # Date range info
    st.markdown("### Data Range")
    st.markdown(f"**Coverage Period**: {min_month} to {max_month}")
    st.markdown(f"**Total Releases Tracked**: {total_releases:,}")

    # Cluster summary
    st.markdown("### Cluster Breakdown")
    cluster_counts = repos_df.groupby("cluster").size().reset_index(name="Repos")  # type: ignore[call-overload]
    cluster_counts = cluster_counts.sort_values("Repos", ascending=False)
    cluster_counts.columns = ["Cluster", "Repos"]
    st.dataframe(cluster_counts, use_container_width=True, hide_index=True)
