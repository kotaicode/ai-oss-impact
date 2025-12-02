"""Dashboard analytics layer - reusable functions independent of UI."""

from .cohort_analytics import (
    aggregate_metric_by_cluster,
    get_cluster_summaries,
    get_cohort_summary,
    get_effect_size_matrix,
    get_significant_findings,
)
from .comparison import (
    compare_clusters,
    compare_repos,
    rank_repos_by_metric,
)
from .data_service import (
    RepoData,
    filter_by_date_range,
    get_available_clusters,
    get_available_repos,
    load_cohort_data,
    load_repo_data,
)
from .derived_metrics import (
    calculate_author_productivity,
    calculate_churn_rate,
    calculate_first_timer_success_rate,
    calculate_issue_velocity,
    calculate_lines_per_commit,
    calculate_merge_rate,
    calculate_net_code_change,
)
from .repo_analytics import (
    RepoSummary,
    analyze_repo,
    get_comparison_data,
    get_metric_time_series,
    get_pre_post_delta,
    get_repo_summary,
)

__all__ = [
    # Data Service
    "RepoData",
    "load_repo_data",
    "load_cohort_data",
    "get_available_repos",
    "get_available_clusters",
    "filter_by_date_range",
    # Repo Analytics
    "RepoSummary",
    "get_repo_summary",
    "analyze_repo",
    "get_metric_time_series",
    "get_pre_post_delta",
    "get_comparison_data",
    # Cohort Analytics
    "get_cohort_summary",
    "get_cluster_summaries",
    "get_effect_size_matrix",
    "get_significant_findings",
    "aggregate_metric_by_cluster",
    # Comparison
    "compare_repos",
    "compare_clusters",
    "rank_repos_by_metric",
    # Derived Metrics
    "calculate_merge_rate",
    "calculate_first_timer_success_rate",
    "calculate_net_code_change",
    "calculate_churn_rate",
    "calculate_author_productivity",
    "calculate_issue_velocity",
    "calculate_lines_per_commit",
]
