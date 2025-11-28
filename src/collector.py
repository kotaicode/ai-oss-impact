"""GitHub API data collection.

API Usage Estimates (per repository, full 5-year collection):
-----------------------------------------------------------
GitHub REST API has a rate limit of 5,000 requests/hour for authenticated users.

Estimated API calls per data type:
- Repo metadata: 1 call
- Commits: ~N/30 pages + N calls for stats (where N = total commits)
  - Example: 1000 commits = ~34 list pages + 1000 stats calls = ~1034 calls
- PRs: ~N/30 pages (where N = total PRs, scanned ALL for first-timer tracking)
  - Example: 500 PRs = ~17 calls
- Issues: ~N/30 pages (where N = total issues)
  - Example: 300 issues = ~10 calls
- Releases: 1-2 calls (usually < 100 releases)
- Contributors: Reuses PR data, no additional calls

Total estimate for medium-sized repo (1000 commits, 500 PRs, 300 issues):
~1100 API calls = ~13 minutes at rate limit

For full cohort of 22 repos:
- Small repos (~500 commits): ~600 calls each = 13,200 total
- Medium repos (~2000 commits): ~2100 calls each = 46,200 total
- Large repos (~10000 commits): ~10,100 calls each = 222,200 total

Conservative estimate: 50,000-100,000 API calls for full cohort
At 5,000/hour limit: 10-20 hours of collection time
"""

import logging
import re
import time
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime

from github import Github, RateLimitExceededException
from github.Repository import Repository

from .config import AI_KEYWORDS, DATE_RANGE, get_cluster, get_settings
from .models import (
    CommitsMonthly,
    Contributor,
    IssuesMonthly,
    PRsMonthly,
    Release,
    RepoInfo,
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Compile regex pattern for AI keywords (case-insensitive)
AI_PATTERN = re.compile(
    "|".join(re.escape(kw) for kw in AI_KEYWORDS),
    re.IGNORECASE,
)


@dataclass
class APIStats:
    """Track API usage statistics for a collection run."""

    start_remaining: int = 0
    end_remaining: int = 0
    commits_processed: int = 0
    prs_processed: int = 0
    issues_processed: int = 0
    releases_processed: int = 0
    start_time: datetime = field(default_factory=datetime.now)
    end_time: datetime | None = None

    @property
    def calls_used(self) -> int:
        """Estimated API calls used (based on rate limit delta)."""
        return self.start_remaining - self.end_remaining

    @property
    def duration_seconds(self) -> float:
        """Collection duration in seconds."""
        end = self.end_time or datetime.now()
        return (end - self.start_time).total_seconds()

    @property
    def calls_per_minute(self) -> float:
        """API calls per minute."""
        if self.duration_seconds == 0:
            return 0
        return self.calls_used / self.duration_seconds * 60

    def summary(self) -> dict:
        """Return summary dict for logging/reporting."""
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


def get_github_client() -> Github:
    """Create authenticated GitHub client."""
    settings = get_settings()
    return Github(settings.github_token)


def check_rate_limit(gh: Github) -> None:
    """Check rate limit and sleep if necessary."""
    remaining, limit = gh.rate_limiting
    reset_time = gh.rate_limiting_resettime

    if remaining < 100:
        sleep_time = max(0, reset_time - time.time()) + 10
        logger.warning(
            f"Rate limit low ({remaining}/{limit} remaining). "
            f"Sleeping for {sleep_time:.0f} seconds..."
        )
        time.sleep(sleep_time)


def handle_rate_limit(func):
    """Decorator to handle rate limit exceptions."""

    def wrapper(*args, **kwargs):
        max_retries = 3
        for attempt in range(max_retries):
            try:
                return func(*args, **kwargs)
            except RateLimitExceededException:
                if attempt < max_retries - 1:
                    logger.warning("Rate limit exceeded, waiting...")
                    time.sleep(60 * (attempt + 1))
                else:
                    raise

    return wrapper


def get_month(dt: datetime) -> str:
    """Extract YYYY-MM from datetime."""
    return dt.strftime("%Y-%m")


def is_in_date_range(dt: datetime, start: str, end: str) -> bool:
    """Check if datetime is within date range."""
    month = get_month(dt)
    return start <= month <= end


def has_ai_mention(text: str | None) -> bool:
    """Check if text contains AI-related keywords."""
    if not text:
        return False
    return bool(AI_PATTERN.search(text))


@handle_rate_limit
def fetch_repo_metadata(gh: Github, repo_name: str) -> RepoInfo:
    """Fetch repository metadata."""
    check_rate_limit(gh)
    repo = gh.get_repo(repo_name)

    return RepoInfo(
        full_name=repo.full_name,
        language=repo.language,
        cluster=get_cluster(repo_name),
        stars=repo.stargazers_count,
        created_at=repo.created_at,
        collected_at=datetime.now(),
    )


@handle_rate_limit
def fetch_commits_monthly(
    gh: Github,
    repo: Repository,
    repo_id: int,
    start_month: str = DATE_RANGE[0],
    end_month: str = DATE_RANGE[1],
) -> list[CommitsMonthly]:
    """Fetch and aggregate commits by month."""
    logger.info(
        f"[COMMITS] Fetching {repo.full_name} ({start_month} to {end_month})..."
    )

    # Monthly aggregation containers
    monthly_data: dict[str, dict] = defaultdict(
        lambda: {
            "commit_count": 0,
            "authors": set(),
            "lines_added": 0,
            "lines_deleted": 0,
            "files_changed": [],
            "ai_mentions": 0,
        }
    )

    # Parse date range
    start_dt = datetime.strptime(start_month + "-01", "%Y-%m-%d")
    end_dt = datetime.strptime(end_month + "-28", "%Y-%m-%d")

    commits = repo.get_commits(since=start_dt, until=end_dt)
    total_processed = 0
    last_month_seen = ""

    for commit in commits:
        check_rate_limit(gh)

        commit_date = commit.commit.author.date
        if not commit_date:
            continue

        month = get_month(commit_date)
        if not (start_month <= month <= end_month):
            continue

        # Log when we move to a new month
        if month != last_month_seen:
            if last_month_seen:
                remaining, _ = gh.rate_limiting
                logger.info(f"  [{last_month_seen}] done | API remaining: {remaining}")
            last_month_seen = month

        data = monthly_data[month]
        data["commit_count"] += 1

        # Author
        author = commit.commit.author.name or "unknown"
        data["authors"].add(author)

        # Message for AI keyword scanning
        message = commit.commit.message or ""
        if has_ai_mention(message):
            data["ai_mentions"] += 1

        # Stats (lines, files) - requires additional API call per commit
        try:
            stats = commit.stats
            if stats:
                data["lines_added"] += stats.additions
                data["lines_deleted"] += stats.deletions
            data["files_changed"].append(len(commit.files) if commit.files else 0)
        except Exception as e:
            logger.debug(f"Could not get stats for commit: {e}")

        total_processed += 1
        if total_processed % 100 == 0:
            remaining, _ = gh.rate_limiting
            print(
                f"\r  Commits: {total_processed} processed | API: {remaining}", end=""
            )

    print()  # Newline after progress
    logger.info(
        f"[COMMITS] Done: {total_processed} commits across {len(monthly_data)} months"
    )

    # Convert to list of CommitsMonthly
    result = []
    for month in sorted(monthly_data.keys()):
        data = monthly_data[month]
        files_list = data["files_changed"]
        avg_files = sum(files_list) / len(files_list) if files_list else 0.0

        result.append(
            CommitsMonthly(
                repo_id=repo_id,
                month=month,
                commit_count=data["commit_count"],
                unique_authors=len(data["authors"]),
                lines_added=data["lines_added"],
                lines_deleted=data["lines_deleted"],
                avg_files_changed=round(avg_files, 2),
                ai_mention_count=data["ai_mentions"],
            )
        )

    return result


@handle_rate_limit
def fetch_prs_monthly(
    gh: Github,
    repo: Repository,
    repo_id: int,
    start_month: str = DATE_RANGE[0],
    end_month: str = DATE_RANGE[1],
) -> list[PRsMonthly]:
    """Fetch and aggregate pull requests by month."""
    logger.info(f"[PRs] Fetching {repo.full_name} ({start_month} to {end_month})...")

    # Track first-time contributors
    known_contributors: set[str] = set()

    # Monthly aggregation
    monthly_data: dict[str, dict] = defaultdict(
        lambda: {
            "opened": 0,
            "merged": 0,
            "closed_not_merged": 0,
            "merge_times": [],
            "first_timer_prs": 0,
            "first_timer_merged": 0,
            "ai_mentions": 0,
        }
    )

    # Get all PRs sorted by creation date
    prs = repo.get_pulls(state="all", sort="created", direction="asc")
    total_processed = 0
    in_range_count = 0

    for pr in prs:
        check_rate_limit(gh)

        created_at = pr.created_at
        if not created_at:
            continue

        month = get_month(created_at)
        if not (start_month <= month <= end_month):
            # Still track contributor even if outside date range
            if pr.user:
                known_contributors.add(pr.user.login)
            total_processed += 1
            continue

        in_range_count += 1
        data = monthly_data[month]
        data["opened"] += 1

        # Check if first-time contributor (for PRs in range)
        is_first_timer = False
        if pr.user and pr.user.login not in known_contributors:
            is_first_timer = True
            data["first_timer_prs"] += 1
            known_contributors.add(pr.user.login)

        # AI mention check
        title = pr.title or ""
        body = pr.body or ""
        if has_ai_mention(title) or has_ai_mention(body):
            data["ai_mentions"] += 1

        # Merge status
        if pr.merged:
            data["merged"] += 1
            if is_first_timer:
                data["first_timer_merged"] += 1

            # Time to merge
            if pr.merged_at and created_at:
                merge_days = (pr.merged_at - created_at).total_seconds() / 86400
                data["merge_times"].append(merge_days)
        elif pr.state == "closed":
            data["closed_not_merged"] += 1

        total_processed += 1
        if total_processed % 100 == 0:
            remaining, _ = gh.rate_limiting
            print(
                f"\r  PRs: {total_processed} scanned, {in_range_count} in range | API: {remaining}",
                end="",
            )

    print()  # Newline after progress
    logger.info(
        f"[PRs] Done: {in_range_count} PRs in range (scanned {total_processed} total) "
        f"across {len(monthly_data)} months"
    )

    # Convert to list of PRsMonthly
    result = []
    for month in sorted(monthly_data.keys()):
        data = monthly_data[month]
        merge_times = data["merge_times"]
        avg_merge = sum(merge_times) / len(merge_times) if merge_times else None

        result.append(
            PRsMonthly(
                repo_id=repo_id,
                month=month,
                opened_count=data["opened"],
                merged_count=data["merged"],
                closed_not_merged_count=data["closed_not_merged"],
                avg_time_to_merge_days=round(avg_merge, 2) if avg_merge else None,
                first_time_contributor_prs=data["first_timer_prs"],
                first_time_contributor_merged=data["first_timer_merged"],
                ai_mention_count=data["ai_mentions"],
            )
        )

    return result


@handle_rate_limit
def fetch_issues_monthly(
    gh: Github,
    repo: Repository,
    repo_id: int,
    start_month: str = DATE_RANGE[0],
    end_month: str = DATE_RANGE[1],
) -> list[IssuesMonthly]:
    """Fetch and aggregate issues by month."""
    logger.info(f"[ISSUES] Fetching {repo.full_name} ({start_month} to {end_month})...")

    # Monthly aggregation
    monthly_data: dict[str, dict] = defaultdict(
        lambda: {
            "opened": 0,
            "closed": 0,
            "close_times": [],
            "ai_mentions": 0,
        }
    )

    # GitHub API doesn't have 'until' for issues, so we fetch all and filter
    issues = repo.get_issues(state="all", sort="created", direction="asc")
    total_processed = 0
    in_range_count = 0

    for issue in issues:
        check_rate_limit(gh)

        # Skip pull requests (GitHub API returns PRs as issues too)
        if issue.pull_request is not None:
            continue

        created_at = issue.created_at
        if not created_at:
            continue

        month = get_month(created_at)
        if month > end_month:
            # Since sorted asc, we can break early
            break
        if month < start_month:
            total_processed += 1
            continue

        in_range_count += 1
        data = monthly_data[month]
        data["opened"] += 1

        # AI mention check
        title = issue.title or ""
        body = issue.body or ""
        if has_ai_mention(title) or has_ai_mention(body):
            data["ai_mentions"] += 1

        # Closed status
        if issue.state == "closed" and issue.closed_at:
            data["closed"] += 1
            close_days = (issue.closed_at - created_at).total_seconds() / 86400
            data["close_times"].append(close_days)

        total_processed += 1
        if total_processed % 200 == 0:
            remaining, _ = gh.rate_limiting
            print(
                f"\r  Issues: {total_processed} scanned, {in_range_count} in range | API: {remaining}",
                end="",
            )

    print()
    logger.info(
        f"[ISSUES] Done: {in_range_count} issues in range "
        f"across {len(monthly_data)} months"
    )

    # Convert to list of IssuesMonthly
    result = []
    for month in sorted(monthly_data.keys()):
        data = monthly_data[month]
        close_times = data["close_times"]
        avg_close = sum(close_times) / len(close_times) if close_times else None

        result.append(
            IssuesMonthly(
                repo_id=repo_id,
                month=month,
                opened_count=data["opened"],
                closed_count=data["closed"],
                avg_time_to_close_days=round(avg_close, 2) if avg_close else None,
                ai_mention_count=data["ai_mentions"],
            )
        )

    return result


@handle_rate_limit
def fetch_releases(
    gh: Github,
    repo: Repository,
    repo_id: int,
) -> list[Release]:
    """Fetch all releases."""
    logger.info(f"[RELEASES] Fetching {repo.full_name}...")

    check_rate_limit(gh)
    releases = repo.get_releases()
    result = []

    for release in releases:
        if not release.published_at:
            continue

        result.append(
            Release(
                repo_id=repo_id,
                tag_name=release.tag_name,
                published_at=release.published_at,
                month=get_month(release.published_at),
            )
        )

    logger.info(f"[RELEASES] Done: {len(result)} releases")
    return result


@handle_rate_limit
def fetch_contributors(
    gh: Github,
    repo: Repository,
    repo_id: int,
    start_month: str = DATE_RANGE[0],
    end_month: str = DATE_RANGE[1],
) -> list[Contributor]:
    """Fetch contributors via PRs (first PR = first contribution)."""
    logger.info(
        f"[CONTRIBUTORS] Fetching {repo.full_name} ({start_month} to {end_month})..."
    )

    # Track contributors: username -> {first_date, pr_count}
    contributors: dict[str, dict] = {}

    # Get all PRs to track contributor history
    prs = repo.get_pulls(state="all", sort="created", direction="asc")
    total_processed = 0

    for pr in prs:
        check_rate_limit(gh)

        if not pr.user or not pr.created_at:
            total_processed += 1
            continue

        username = pr.user.login
        created_at = pr.created_at
        month = get_month(created_at)

        # Track contributor
        if username not in contributors:
            contributors[username] = {
                "first_date": created_at,
                "pr_count": 0,
            }
        else:
            # Update first date if earlier
            if created_at < contributors[username]["first_date"]:
                contributors[username]["first_date"] = created_at

        # Count PRs in range
        if start_month <= month <= end_month:
            contributors[username]["pr_count"] += 1

        total_processed += 1
        if total_processed % 500 == 0:
            remaining, _ = gh.rate_limiting
            print(
                f"\r  Contributors: {total_processed} PRs scanned, "
                f"{len(contributors)} unique | API: {remaining}",
                end="",
            )

    print()
    logger.info(
        f"[CONTRIBUTORS] Done: {len(contributors)} unique contributors "
        f"from {total_processed} PRs"
    )

    # Convert to list of Contributor
    ai_era_start = "2022-10"
    result = []
    for username, data in contributors.items():
        first_month = get_month(data["first_date"])
        result.append(
            Contributor(
                repo_id=repo_id,
                username=username,
                first_contribution_date=data["first_date"],
                total_prs=data["pr_count"],
                is_ai_era_joiner=first_month >= ai_era_start,
            )
        )

    return result


def estimate_api_calls(commits: int, prs: int, issues: int) -> dict:
    """Estimate API calls needed for a repository.

    Args:
        commits: Total number of commits to fetch
        prs: Total number of PRs to fetch
        issues: Total number of issues to fetch

    Returns:
        Dict with estimated calls per data type and total
    """
    # API pagination is 30 items per page for most endpoints
    PAGE_SIZE = 30

    # Commits: list pages + 1 call per commit for stats/files
    commit_list_calls = (commits + PAGE_SIZE - 1) // PAGE_SIZE
    commit_stats_calls = commits  # Each commit.stats triggers an API call
    commit_total = commit_list_calls + commit_stats_calls

    # PRs: list pages only (we access properties already fetched)
    pr_calls = (prs + PAGE_SIZE - 1) // PAGE_SIZE

    # Issues: list pages only
    issue_calls = (issues + PAGE_SIZE - 1) // PAGE_SIZE

    # Fixed calls: repo metadata, releases (usually 1-2 pages)
    fixed_calls = 5

    # Contributors reuses PR data, so minimal extra
    contributor_calls = pr_calls  # Same pagination as PRs

    total = commit_total + pr_calls + issue_calls + fixed_calls + contributor_calls

    return {
        "commits": {"list_pages": commit_list_calls, "stats_calls": commit_stats_calls},
        "prs": pr_calls,
        "issues": issue_calls,
        "releases": 2,
        "contributors": contributor_calls,
        "fixed": fixed_calls,
        "total": total,
        "estimated_minutes": round(total / 83, 1),  # ~5000/hr = 83/min
    }


def collect_repo(
    repo_name: str,
    force_refresh: bool = False,
    max_age_days: int = 7,
) -> dict:
    """Collect data for a single repository with smart caching.

    Args:
        repo_name: Full repository name (e.g., "fastapi/fastapi")
        force_refresh: If True, ignore cache and re-fetch all data
        max_age_days: Consider cache fresh if collected within this many days

    Returns:
        Dict with collection stats including:
        - repo, repo_id: Repository identification
        - cached: Whether data was served from cache
        - api_stats: Detailed API usage statistics (if not cached)
        - Data counts: commits, PRs, issues, releases, contributors
    """
    # Import here to avoid circular imports
    from . import storage

    storage.init_db()

    # Check for existing data
    collection_info = storage.get_repo_collection_info(repo_name)

    if collection_info and not force_refresh:
        repo_id, collected_at, latest_month = collection_info
        age = datetime.now() - collected_at

        # Fresh data - use cache
        if age.days < max_age_days:
            logger.info(
                f"Using cached data for {repo_name} (collected {age.days} days ago)"
            )
            return {
                "repo": repo_name,
                "repo_id": repo_id,
                "cached": True,
                "collected_at": collected_at.isoformat(),
                "age_days": age.days,
                "api_stats": {"api_calls_used": 0, "note": "served from cache"},
            }

        # Stale data - delta fetch from latest_month
        start_month = latest_month if latest_month else DATE_RANGE[0]
        logger.info(
            f"Delta fetch for {repo_name} from {start_month} "
            f"(last collected {age.days} days ago)"
        )
    else:
        # No data - full fetch
        start_month = DATE_RANGE[0]
        repo_id = None
        logger.info(f"Full fetch for {repo_name} from {start_month}")

    end_month = DATE_RANGE[1]

    # Initialize API stats tracking
    gh = get_github_client()
    stats = APIStats(start_remaining=gh.rate_limiting[0], start_time=datetime.now())

    logger.info(
        f"[API] Starting collection | Rate limit: {stats.start_remaining}/5000 remaining"
    )

    # Fetch repo metadata
    repo_info = fetch_repo_metadata(gh, repo_name)
    repo_id = storage.upsert_repo(repo_info)

    # Get repository object for further queries
    repo = gh.get_repo(repo_name)

    # Fetch and store commits
    commits = fetch_commits_monthly(gh, repo, repo_id, start_month, end_month)
    storage.upsert_commits_monthly(commits)
    stats.commits_processed = sum(c.commit_count for c in commits)

    # Fetch and store PRs
    prs = fetch_prs_monthly(gh, repo, repo_id, start_month, end_month)
    storage.upsert_prs_monthly(prs)
    stats.prs_processed = sum(p.opened_count for p in prs)

    # Fetch and store issues
    issues = fetch_issues_monthly(gh, repo, repo_id, start_month, end_month)
    storage.upsert_issues_monthly(issues)
    stats.issues_processed = sum(i.opened_count for i in issues)

    # Fetch and store releases (no date range - get all)
    releases = fetch_releases(gh, repo, repo_id)
    storage.upsert_releases(releases)
    stats.releases_processed = len(releases)

    # Fetch and store contributors (via PRs - reuses PR scan, minimal extra calls)
    contributors = fetch_contributors(gh, repo, repo_id, start_month, end_month)
    storage.upsert_contributors(contributors)

    # Finalize stats
    stats.end_remaining = gh.rate_limiting[0]
    stats.end_time = datetime.now()

    # Log API usage summary
    logger.info(
        f"[API] Collection complete | "
        f"Calls used: {stats.calls_used} | "
        f"Duration: {stats.duration_seconds:.1f}s | "
        f"Rate: {stats.calls_per_minute:.1f} calls/min | "
        f"Remaining: {stats.end_remaining}/5000"
    )

    return {
        "repo": repo_name,
        "repo_id": repo_id,
        "cached": False,
        "start_month": start_month,
        "end_month": end_month,
        "commits_months": len(commits),
        "prs_months": len(prs),
        "issues_months": len(issues),
        "releases_count": len(releases),
        "contributors_count": len(contributors),
        "total_commits": stats.commits_processed,
        "total_prs": stats.prs_processed,
        "total_issues": stats.issues_processed,
        "api_stats": stats.summary(),
    }
