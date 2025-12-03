"""Chart metadata for captions and explanations."""

from dataclasses import dataclass


@dataclass(frozen=True)
class ChartMeta:
    """Metadata for a chart including caption and explanation."""

    chart_id: str
    caption: str  # Brief, shown below chart (1-2 sentences)
    explanation: str  # Longer, expandable (2-4 sentences)

    def get_full_text(self) -> str:
        """Combined text for PNG export."""
        return f"{self.caption}\n\n{self.explanation}"

    def format_with_breakpoint(
        self, breakpoint_date: str, breakpoint_name: str
    ) -> "ChartMeta":
        """Return a new ChartMeta with breakpoint placeholders filled in."""
        return ChartMeta(
            chart_id=self.chart_id,
            caption=self.caption.format(
                breakpoint_date=breakpoint_date, breakpoint_name=breakpoint_name
            ),
            explanation=self.explanation.format(
                breakpoint_date=breakpoint_date, breakpoint_name=breakpoint_name
            ),
        )


# Chart metadata registry - use {breakpoint_date} and {breakpoint_name} placeholders
CHART_METADATA: dict[str, ChartMeta] = {
    # Overview page
    "overview_effect_heatmap": ChartMeta(
        chart_id="overview_effect_heatmap",
        caption="Cohen's d effect sizes comparing metrics before and after {breakpoint_date} ({breakpoint_name}).",
        explanation="Blue indicates increases post-AI era, red indicates decreases. "
        "Effect sizes > 0.8 are large, 0.5-0.8 medium, 0.2-0.5 small. "
        "This matrix shows which repositories and metrics changed most significantly.",
    ),
    "overview_cluster_distribution": ChartMeta(
        chart_id="overview_cluster_distribution",
        caption="Distribution of analyzed repositories across technology clusters.",
        explanation="Clusters group repositories by primary technology stack and use case. "
        "Larger clusters provide more statistical power for detecting patterns. "
        "Balance across clusters helps ensure findings aren't biased by one technology.",
    ),
    # Repo Explorer page
    "repo_metric_timeseries": ChartMeta(
        chart_id="repo_metric_timeseries",
        caption="Monthly metric values with AI era breakpoint marker.",
        explanation="The red dashed line marks {breakpoint_date} ({breakpoint_name}). "
        "Compare patterns before and after this line to identify potential AI-related changes. "
        "Seasonal patterns may be visible as recurring peaks/troughs.",
    ),
    "repo_ai_mentions": ChartMeta(
        chart_id="repo_ai_mentions",
        caption="Percentage of commits/PRs mentioning AI tools over time.",
        explanation="AI mention rate tracks references to tools like Copilot, ChatGPT, Claude in commits and PRs. "
        "Rising rates after {breakpoint_date} suggest increasing AI tool adoption in the project. "
        "Rate is calculated as (AI mentions / total activity) × 100.",
    ),
    "repo_contributor_growth": ChartMeta(
        chart_id="repo_contributor_growth",
        caption="Cumulative unique contributors to the repository over time.",
        explanation="Shows the total number of unique contributors who have made at least one PR. "
        "Steeper slopes indicate faster community growth. "
        "Compare growth rates before and after the AI era marker.",
    ),
    # Statistical Analysis page
    "stat_effect_heatmap": ChartMeta(
        chart_id="stat_effect_heatmap",
        caption="Statistical effect sizes for all repository-metric combinations.",
        explanation="Cohen's d measures the standardized difference between pre and post-AI era means. "
        "Only statistically significant results (p < α) are highlighted. "
        "Hover over cells to see exact values and significance levels.",
    ),
    "stat_findings_by_metric": ChartMeta(
        chart_id="stat_findings_by_metric",
        caption="Count of significant findings (p < α) for each metric.",
        explanation="Shows which metrics show the most consistent changes across repositories. "
        "Higher counts suggest metrics more reliably affected by the AI era transition. "
        "Consider both count and effect size direction when interpreting.",
    ),
    "stat_effect_scatter": ChartMeta(
        chart_id="stat_effect_scatter",
        caption="Effect size vs. p-value for all significant findings.",
        explanation="Each point represents one repository-metric combination. "
        "Points further from zero on the x-axis have larger effects. "
        "Points lower on the y-axis have higher statistical significance.",
    ),
    "stat_effect_distribution": ChartMeta(
        chart_id="stat_effect_distribution",
        caption="Effect size distribution for the selected metric across repositories.",
        explanation="Each point shows one repository's Cohen's d effect size. "
        "Dotted lines at ±0.8 mark the threshold for 'large' effects. "
        "Repos above the line showed strong positive impact from AI era; below shows decline.",
    ),
    # AI Adoption page
    "ai_total_mentions": ChartMeta(
        chart_id="ai_total_mentions",
        caption="Total count of AI tool mentions per repository.",
        explanation="Counts references to AI tools (Copilot, ChatGPT, etc.) in commits and PR descriptions. "
        "Higher counts may indicate greater AI tool adoption or discussion. "
        "Large repositories naturally have more opportunities for mentions.",
    ),
    "ai_rate_increase": ChartMeta(
        chart_id="ai_rate_increase",
        caption="Change in AI mention rate from pre to post-AI era.",
        explanation="Calculated as (post-era rate) - (pre-era rate) in percentage points. "
        "Positive values indicate increased AI discussion after {breakpoint_date}. "
        "Normalized rates allow fair comparison across different-sized repositories.",
    ),
    "ai_timeseries": ChartMeta(
        chart_id="ai_timeseries",
        caption="AI mention rates over time for selected repositories.",
        explanation="Shows how AI tool references evolved month-by-month. "
        "Expect near-zero rates before {breakpoint_date}, with potential increases afterward. "
        "Different trajectories may reflect varying adoption speeds across projects.",
    ),
    "ai_correlation_bar": ChartMeta(
        chart_id="ai_correlation_bar",
        caption="Mean correlation between AI mention rate and other metrics.",
        explanation="Positive correlations suggest metrics that tend to increase with AI adoption. "
        "Negative correlations suggest metrics that decrease. "
        "Correlations don't imply causation - other factors may drive both.",
    ),
    "ai_correlation_heatmap": ChartMeta(
        chart_id="ai_correlation_heatmap",
        caption="Per-repository correlations between AI mentions and activity metrics.",
        explanation="Each cell shows correlation coefficient for one repo-metric pair. "
        "Blue indicates positive correlation, red indicates negative. "
        "Strong colors (far from white) suggest stronger relationships.",
    ),
    # Cluster Analysis page
    "cluster_within_timeseries": ChartMeta(
        chart_id="cluster_within_timeseries",
        caption="Metric comparison across repositories within the same cluster.",
        explanation="Compares how different repositories in one technology cluster behave over time. "
        "Similar patterns within a cluster suggest technology-specific factors. "
        "Divergent patterns may indicate project-specific influences.",
    ),
    "cluster_post_values": ChartMeta(
        chart_id="cluster_post_values",
        caption="Average post-AI era metric values by cluster.",
        explanation="Shows absolute metric levels in the post-{breakpoint_date} period. "
        "Useful for comparing baseline activity levels across technology clusters. "
        "Higher values don't necessarily indicate better outcomes - context matters.",
    ),
    "cluster_pct_change": ChartMeta(
        chart_id="cluster_pct_change",
        caption="Percentage change from pre to post-AI era by cluster.",
        explanation="Calculated as ((post - pre) / pre) × 100 for each cluster's mean. "
        "Positive values indicate growth, negative values indicate decline. "
        "Normalizes for different baseline levels across clusters.",
    ),
    # Release metrics
    "repo_releases_timeseries": ChartMeta(
        chart_id="repo_releases_timeseries",
        caption="Release frequency over time with AI era breakpoint marker.",
        explanation="Shows the number of releases published each month. "
        "More frequent releases may indicate faster iteration cycles. "
        "Compare pre/post {breakpoint_date} to see if AI tools affected release cadence.",
    ),
    "repo_days_between_releases": ChartMeta(
        chart_id="repo_days_between_releases",
        caption="Average days between releases over time.",
        explanation="Lower values indicate more frequent releases. "
        "Decreasing trends suggest accelerating release cycles. "
        "High variance may indicate irregular release schedules.",
    ),
}


def get_chart_meta(
    chart_id: str,
    breakpoint_date: str | None = None,
    breakpoint_name: str | None = None,
) -> ChartMeta | None:
    """Get metadata for a chart by ID, with breakpoint placeholders filled in.

    Args:
        chart_id: Unique identifier for the chart
        breakpoint_date: Date string (e.g., "2022-10") to replace {breakpoint_date}
        breakpoint_name: Name string to replace {breakpoint_name}

    Returns:
        ChartMeta if found, None otherwise
    """
    meta = CHART_METADATA.get(chart_id)
    if meta is None:
        return None

    # Try to get breakpoint from Streamlit session state if not provided
    if breakpoint_date is None or breakpoint_name is None:
        try:
            import streamlit as st

            if breakpoint_date is None:
                breakpoint_date = st.session_state.get("breakpoint", "2022-10")
            if breakpoint_name is None:
                breakpoint_name = st.session_state.get(
                    "breakpoint_name", "Copilot GA + ChatGPT"
                )
        except Exception:
            # Fallback if session state unavailable
            breakpoint_date = breakpoint_date or "2022-10"
            breakpoint_name = breakpoint_name or "Copilot GA + ChatGPT"

    return meta.format_with_breakpoint(breakpoint_date, breakpoint_name)
