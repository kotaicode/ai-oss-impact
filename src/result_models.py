"""Pydantic models for function return types.

These models provide runtime validation and static type checking
for functions that previously returned untyped dicts.
"""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, computed_field


class PrePostMeans(BaseModel):
    """Pre/post breakpoint comparison result."""

    pre_mean: float | None = None
    post_mean: float | None = None
    delta: float | None = None
    pct_change: float | None = None
    pre_months: int = 0
    post_months: int = 0


class NormalityTest(BaseModel):
    """Shapiro-Wilk normality test result."""

    statistic: float | None = None
    p_value: float | None = None
    is_normal: bool | None = None


class StatisticalTest(BaseModel):
    """Statistical test result (t-test or Mann-Whitney U)."""

    test: str
    t_stat: float | None = None
    u_stat: float | None = None
    p_value: float | None = None
    effect_size: float | None = None
    effect_interpretation: str = "N/A"
    is_significant: bool | None = None
    pre_n: int = 0
    post_n: int = 0
    pre_normal: bool | None = None
    post_normal: bool | None = None


class SlopeAnalysis(BaseModel):
    """Trend slope analysis result."""

    pre_slope: float | None = None
    post_slope: float | None = None
    slope_delta: float | None = None
    slope_change_pct: float | None = None
    trend_direction: str | None = None


class SeasonalityResult(BaseModel):
    """Seasonality detection result."""

    has_seasonality: bool | None = None
    seasonal_strength: float | None = None
    autocorrelation: float | None = None
    peak_month: int | None = None
    trough_month: int | None = None


class MetricAnalysis(BaseModel):
    """Full analysis for a single metric."""

    pre_mean: float | None = None
    post_mean: float | None = None
    delta: float | None = None
    pct_change: float | None = None
    test: str | None = None
    p_value: float | None = None
    effect_size: float | None = None
    is_significant: bool | None = None
    pre_slope: float | None = None
    post_slope: float | None = None
    trend_direction: str | None = None


class CorrelationInfo(BaseModel):
    """Correlation analysis for a single metric."""

    correlation: float
    strength: str
    direction: str
    interpretation: str


class CohortSummary(BaseModel):
    """Cohort-level aggregate statistics."""

    total_repos: int = 0
    total_commits: int = 0
    total_prs: int = 0
    total_issues: int = 0
    total_contributors: int = 0
    total_releases: int = 0
    clusters: dict[str, int] = Field(default_factory=dict)


class ClusterSummary(BaseModel):
    """Summary statistics for a single cluster."""

    cluster_name: str
    repos: list[str] = Field(default_factory=list)
    repo_count: int = 0
    total_commits: int = 0
    total_prs: int = 0
    total_contributors: int = 0


class EffectSizeStats(BaseModel):
    """Aggregated effect sizes for a metric across repos."""

    mean_effect: float
    median_effect: float
    large_positive: int
    large_negative: int
    total_repos: int


class APIStats(BaseModel):
    """API usage tracking during collection."""

    model_config = ConfigDict(frozen=False)

    start_remaining: int = 0
    end_remaining: int = 0
    commits_processed: int = 0
    prs_processed: int = 0
    issues_processed: int = 0
    releases_processed: int = 0
    start_time: datetime = Field(default_factory=datetime.now)
    end_time: datetime | None = None

    @computed_field
    @property
    def calls_used(self) -> int:
        """Calculate API calls used."""
        return self.start_remaining - self.end_remaining

    @computed_field
    @property
    def duration_seconds(self) -> float:
        """Calculate duration in seconds."""
        end = self.end_time or datetime.now()
        return (end - self.start_time).total_seconds()

    @computed_field
    @property
    def calls_per_minute(self) -> float:
        """Calculate API calls per minute."""
        if self.duration_seconds == 0:
            return 0.0
        return self.calls_used / self.duration_seconds * 60

    def summary(self) -> dict:
        """Return summary dict for logging/reporting (backward compat)."""
        return {
            "api_calls_used": self.calls_used,
            "duration_seconds": round(self.duration_seconds, 1),
            "calls_per_minute": round(self.calls_per_minute, 1),
            "commits_processed": self.commits_processed,
            "prs_processed": self.prs_processed,
            "issues_processed": self.issues_processed,
            "releases_processed": self.releases_processed,
            "rate_limit_remaining": self.end_remaining,
        }


class CollectionResult(BaseModel):
    """Result from collect_repo() family of functions."""

    repo: str
    repo_id: int
    sweep: str | None = None
    cached: bool = False

    # Counts
    commits_count: int = 0
    commits_months: int = 0
    prs_count: int = 0
    prs_months: int = 0
    issues_count: int = 0
    issues_months: int = 0
    releases_count: int = 0
    contributors_count: int = 0

    # Range
    start_month: str | None = None
    end_month: str | None = None

    # Cache info
    collected_at: str | None = None
    age_days: int | None = None

    # API stats (keep as dict for flexibility)
    api_stats: dict | None = None
