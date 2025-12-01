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

import json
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

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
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


# Rate limit cache to avoid excessive API calls
_rate_limit_cache: dict = {"last_check": 0.0, "remaining": 5000, "reset_time": 0}


def check_rate_limit(gh: Github, force: bool = False) -> None:
    """Check rate limit and sleep if necessary.

    Uses time-based caching to avoid excessive API calls. Only checks
    every 30 seconds unless forced or remaining is low.
    """
    global _rate_limit_cache

    now = time.time()
    # Only check every 30 seconds OR if we think we're low OR forced
    if (
        not force
        and (now - _rate_limit_cache["last_check"] < 30)
        and _rate_limit_cache["remaining"] > 200
    ):
        return

    remaining, limit = gh.rate_limiting
    reset_time = gh.rate_limiting_resettime

    # Update cache
    _rate_limit_cache["last_check"] = now
    _rate_limit_cache["remaining"] = remaining
    _rate_limit_cache["reset_time"] = reset_time

    if remaining < 100:
        sleep_time = max(0, reset_time - time.time()) + 10
        logger.warning(
            f"Rate limit low ({remaining}/{limit} remaining). "
            f"Sleeping for {sleep_time:.0f} seconds..."
        )
        time.sleep(sleep_time)


def get_cached_rate_limit() -> int:
    """Get the cached rate limit remaining count."""
    return _rate_limit_cache["remaining"]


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
def fetch_repo_metadata(gh: Github, repo_name: str) -> tuple[RepoInfo, Repository]:
    """Fetch repository metadata and return both info and repo object.

    Uses repo_name from config (not GitHub's canonical name) to ensure
    consistent matching with CLUSTER_MAP keys.

    Returns:
        Tuple of (RepoInfo, Repository) - reuse the Repository object for subsequent calls.
    """
    check_rate_limit(gh, force=True)  # Force check at start
    repo = gh.get_repo(repo_name)

    info = RepoInfo(
        full_name=repo_name,  # Use config name, not GitHub's (case may differ)
        language=repo.language,
        cluster=get_cluster(repo_name),
        stars=repo.stargazers_count,
        created_at=repo.created_at,
        collected_at=datetime.now(),
    )
    return info, repo


def _build_commits_monthly_model(
    repo_id: int, month: str, data: dict
) -> CommitsMonthly:
    """Build CommitsMonthly model from aggregated data."""
    files_list = data["files_changed"]
    avg_files = sum(files_list) / len(files_list) if files_list else 0.0
    return CommitsMonthly(
        repo_id=repo_id,
        month=month,
        commit_count=data["commit_count"],
        unique_authors=len(data["authors"]),
        lines_added=data["lines_added"],
        lines_deleted=data["lines_deleted"],
        avg_files_changed=round(avg_files, 2),
        ai_mention_count=data["ai_mentions"],
    )


@handle_rate_limit
def fetch_commits_monthly(
    gh: Github,
    repo: Repository,
    repo_id: int,
    start_month: str = DATE_RANGE[0],
    end_month: str = DATE_RANGE[1],
) -> list[CommitsMonthly]:
    """Fetch and aggregate commits by month with per-month checkpointing."""
    from . import storage

    # Check for existing progress (resume support)
    progress = storage.get_collection_progress(repo_id, "commits")
    resume_month = progress["last_completed_month"] if progress else None

    if resume_month:
        logger.info(
            f"[COMMITS] Resuming {repo.full_name} from {resume_month} "
            f"({start_month} to {end_month})..."
        )
    else:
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
    saved_months: set[str] = set()

    for commit in commits:
        check_rate_limit(gh)

        commit_date = commit.commit.author.date
        if not commit_date:
            continue

        month = get_month(commit_date)
        if not (start_month <= month <= end_month):
            continue

        # Skip already-completed months (resume support)
        # Commits come newest-first, so skip months >= resume_month
        # (resume_month was fully saved before we moved to the next month)
        if resume_month and month >= resume_month:
            continue

        # When month changes (commits are newest-first), save the previous month
        if month != last_month_seen and last_month_seen:
            # Previous month is now complete - save it and checkpoint
            if last_month_seen not in saved_months and last_month_seen in monthly_data:
                model = _build_commits_monthly_model(
                    repo_id, last_month_seen, monthly_data[last_month_seen]
                )
                storage.upsert_commits_monthly([model])
                storage.update_collection_progress(
                    repo_id, "commits", last_month_seen, total_processed
                )
                saved_months.add(last_month_seen)
                del monthly_data[last_month_seen]  # Free memory

                logger.info(
                    f"  [{last_month_seen}] saved | API remaining: {get_cached_rate_limit()}"
                )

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
            print(
                f"\r  Commits: {total_processed} processed | API: {get_cached_rate_limit()}",
                end="",
            )

    print()  # Newline after progress

    # Save any remaining months
    result = []
    for month in sorted(monthly_data.keys()):
        if month not in saved_months:
            model = _build_commits_monthly_model(repo_id, month, monthly_data[month])
            storage.upsert_commits_monthly([model])
            result.append(model)

    # Clear progress on successful completion
    storage.clear_collection_progress(repo_id, "commits")

    logger.info(
        f"[COMMITS] Done: {total_processed} commits across "
        f"{len(saved_months) + len(monthly_data)} months"
    )

    return result


def _build_prs_monthly_model(repo_id: int, month: str, data: dict) -> PRsMonthly:
    """Build PRsMonthly model from aggregated data."""
    merge_times = data["merge_times"]
    avg_merge = sum(merge_times) / len(merge_times) if merge_times else None
    return PRsMonthly(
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


@handle_rate_limit
def fetch_prs_monthly(
    gh: Github,
    repo: Repository,
    repo_id: int,
    start_month: str = DATE_RANGE[0],
    end_month: str = DATE_RANGE[1],
) -> tuple[list[PRsMonthly], dict[str, dict]]:
    """Fetch and aggregate pull requests by month with per-month checkpointing.

    Also collects contributor data to avoid duplicate PR fetch.

    Returns:
        Tuple of (prs_monthly_list, contributors_dict)
        contributors_dict: {username: {"first_date": datetime, "pr_count": int}}
    """
    from . import storage

    # Check for existing progress (resume support)
    progress = storage.get_collection_progress(repo_id, "prs")
    resume_month = progress["last_completed_month"] if progress else None

    # Restore known_contributors from state if resuming
    known_contributors: set[str] = set()
    if progress and progress["state_json"]:
        try:
            state = json.loads(progress["state_json"])
            known_contributors = set(state.get("known_contributors", []))
        except (json.JSONDecodeError, TypeError) as e:
            logger.warning(
                f"Failed to restore known_contributors state: {e}. "
                "First-timer detection may be inaccurate."
            )

    if resume_month:
        logger.info(
            f"[PRs] Resuming {repo.full_name} from {resume_month} "
            f"(restored {len(known_contributors)} known contributors)..."
        )
    else:
        logger.info(
            f"[PRs] Fetching {repo.full_name} ({start_month} to {end_month})..."
        )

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

    # Track contributor data: username -> {first_date, pr_count}
    # This eliminates the need for a separate fetch_contributors call
    contributor_data: dict[str, dict] = {}

    # Get all PRs sorted by creation date (ascending = oldest first)
    prs = repo.get_pulls(state="all", sort="created", direction="asc")
    total_processed = 0
    in_range_count = 0
    last_month_seen = ""
    saved_months: set[str] = set()

    def track_contributor(
        username: str, pr_created_at: datetime, pr_month: str
    ) -> None:
        """Track contributor data from PR."""
        if username not in contributor_data:
            contributor_data[username] = {"first_date": pr_created_at, "pr_count": 0}
        elif pr_created_at < contributor_data[username]["first_date"]:
            contributor_data[username]["first_date"] = pr_created_at
        # Count PRs in range
        if start_month <= pr_month <= end_month:
            contributor_data[username]["pr_count"] += 1

    for pr in prs:
        check_rate_limit(gh)

        created_at = pr.created_at
        if not created_at:
            continue

        month = get_month(created_at)

        # Track contributor for ALL PRs (needed for accurate first_date)
        if pr.user:
            track_contributor(pr.user.login, created_at, month)
            known_contributors.add(pr.user.login)

        # PRs outside date range: skip monthly aggregation
        if not (start_month <= month <= end_month):
            total_processed += 1
            continue

        # Skip already-completed months
        # PRs come oldest-first, so skip months <= resume_month
        # (resume_month was fully saved before we moved to the next month)
        if resume_month and month <= resume_month:
            total_processed += 1
            continue

        # When month changes (PRs are oldest-first), save the previous month
        if month != last_month_seen and last_month_seen:
            if last_month_seen not in saved_months and last_month_seen in monthly_data:
                model = _build_prs_monthly_model(
                    repo_id, last_month_seen, monthly_data[last_month_seen]
                )
                storage.upsert_prs_monthly([model])
                # Save known_contributors in state for resume
                state_json = json.dumps(
                    {"known_contributors": list(known_contributors)}
                )
                storage.update_collection_progress(
                    repo_id, "prs", last_month_seen, total_processed, state_json
                )
                saved_months.add(last_month_seen)
                del monthly_data[last_month_seen]

                logger.info(
                    f"  [{last_month_seen}] saved | API remaining: {get_cached_rate_limit()}"
                )

        last_month_seen = month
        in_range_count += 1
        data = monthly_data[month]
        data["opened"] += 1

        # Check if first-time contributor BEFORE adding to known_contributors
        is_first_timer = False
        if pr.user and pr.user.login not in known_contributors:
            is_first_timer = True
            data["first_timer_prs"] += 1
            known_contributors.add(pr.user.login)
        elif pr.user:
            known_contributors.add(pr.user.login)

        # Track first-timer merged
        if is_first_timer and pr.merged:
            data["first_timer_merged"] += 1

        # AI mention check
        title = pr.title or ""
        body = pr.body or ""
        if has_ai_mention(title) or has_ai_mention(body):
            data["ai_mentions"] += 1

        # Merge status
        if pr.merged:
            data["merged"] += 1

            # Time to merge
            if pr.merged_at and created_at:
                merge_days = (pr.merged_at - created_at).total_seconds() / 86400
                data["merge_times"].append(merge_days)
        elif pr.state == "closed":
            data["closed_not_merged"] += 1

        total_processed += 1
        if total_processed % 100 == 0:
            print(
                f"\r  PRs: {total_processed} scanned, {in_range_count} in range | API: {get_cached_rate_limit()}",
                end="",
            )

    print()  # Newline after progress

    # Save any remaining months
    result = []
    for month in sorted(monthly_data.keys()):
        if month not in saved_months:
            model = _build_prs_monthly_model(repo_id, month, monthly_data[month])
            storage.upsert_prs_monthly([model])
            result.append(model)

    # Clear progress on successful completion
    storage.clear_collection_progress(repo_id, "prs")

    logger.info(
        f"[PRs] Done: {in_range_count} PRs in range (scanned {total_processed} total) "
        f"across {len(saved_months) + len(monthly_data)} months | "
        f"{len(contributor_data)} contributors tracked"
    )

    return result, contributor_data


def build_contributors_from_pr_data(
    repo_id: int,
    contributor_data: dict[str, dict],
) -> list[Contributor]:
    """Build Contributor models from PR tracking data.

    Args:
        repo_id: Database ID for the repo
        contributor_data: Dict of {username: {"first_date": datetime, "pr_count": int}}

    Returns:
        List of Contributor models
    """
    ai_era_start = "2022-10"
    result = []

    for username, data in contributor_data.items():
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


def _build_issues_monthly_model(repo_id: int, month: str, data: dict) -> IssuesMonthly:
    """Build IssuesMonthly model from aggregated data."""
    close_times = data["close_times"]
    avg_close = sum(close_times) / len(close_times) if close_times else None
    return IssuesMonthly(
        repo_id=repo_id,
        month=month,
        opened_count=data["opened"],
        closed_count=data["closed"],
        avg_time_to_close_days=round(avg_close, 2) if avg_close else None,
        ai_mention_count=data["ai_mentions"],
    )


@handle_rate_limit
def fetch_issues_monthly(
    gh: Github,
    repo: Repository,
    repo_id: int,
    start_month: str = DATE_RANGE[0],
    end_month: str = DATE_RANGE[1],
) -> list[IssuesMonthly]:
    """Fetch and aggregate issues by month with per-month checkpointing."""
    from . import storage

    # Check for existing progress (resume support)
    progress = storage.get_collection_progress(repo_id, "issues")
    resume_month = progress["last_completed_month"] if progress else None

    if resume_month:
        logger.info(
            f"[ISSUES] Resuming {repo.full_name} from {resume_month} "
            f"({start_month} to {end_month})..."
        )
    else:
        logger.info(
            f"[ISSUES] Fetching {repo.full_name} ({start_month} to {end_month})..."
        )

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
    last_month_seen = ""
    saved_months: set[str] = set()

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

        # Skip already-completed months (resume support)
        # Issues come oldest-first, so skip months <= resume_month
        # (resume_month was fully saved before we moved to the next month)
        if resume_month and month <= resume_month:
            total_processed += 1
            continue

        # When month changes (issues are oldest-first), save the previous month
        if month != last_month_seen and last_month_seen:
            if last_month_seen not in saved_months and last_month_seen in monthly_data:
                model = _build_issues_monthly_model(
                    repo_id, last_month_seen, monthly_data[last_month_seen]
                )
                storage.upsert_issues_monthly([model])
                storage.update_collection_progress(
                    repo_id, "issues", last_month_seen, total_processed
                )
                saved_months.add(last_month_seen)
                del monthly_data[last_month_seen]

                logger.info(
                    f"  [{last_month_seen}] saved | API remaining: {get_cached_rate_limit()}"
                )

        last_month_seen = month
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
            print(
                f"\r  Issues: {total_processed} scanned, {in_range_count} in range | API: {get_cached_rate_limit()}",
                end="",
            )

    print()

    # Save any remaining months
    result = []
    for month in sorted(monthly_data.keys()):
        if month not in saved_months:
            model = _build_issues_monthly_model(repo_id, month, monthly_data[month])
            storage.upsert_issues_monthly([model])
            result.append(model)

    # Clear progress on successful completion
    storage.clear_collection_progress(repo_id, "issues")

    logger.info(
        f"[ISSUES] Done: {in_range_count} issues in range "
        f"across {len(saved_months) + len(monthly_data)} months"
    )

    return result


@handle_rate_limit
def fetch_releases(
    gh: Github,
    repo: Repository,
    repo_id: int,
) -> list[Release]:
    """Fetch all releases with incremental saving."""
    from . import storage

    logger.info(f"[RELEASES] Fetching {repo.full_name}...")

    check_rate_limit(gh)
    releases = repo.get_releases()
    result = []
    count = 0

    for release in releases:
        if not release.published_at:
            continue

        model = Release(
            repo_id=repo_id,
            tag_name=release.tag_name,
            published_at=release.published_at,
            month=get_month(release.published_at),
        )
        # Save each release immediately (idempotent upsert)
        storage.upsert_releases([model])
        result.append(model)
        count += 1

        # Update progress periodically
        if count % 50 == 0:
            storage.update_collection_progress(
                repo_id, "releases", items_processed=count
            )

    # Clear progress on completion
    storage.clear_collection_progress(repo_id, "releases")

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
    """Fetch contributors via PRs with incremental saving.

    DEPRECATED: Use build_contributors_from_pr_data() with data from fetch_prs_monthly()
    instead. This function fetches all PRs again, which is wasteful.
    """
    import warnings

    warnings.warn(
        "fetch_contributors is deprecated. Use build_contributors_from_pr_data() "
        "with contributor_data from fetch_prs_monthly() instead.",
        DeprecationWarning,
        stacklevel=2,
    )
    from . import storage

    logger.info(
        f"[CONTRIBUTORS] Fetching {repo.full_name} ({start_month} to {end_month})..."
    )

    # Track contributors: username -> {first_date, pr_count}
    contributors: dict[str, dict] = {}
    ai_era_start = "2022-10"

    # Get all PRs to track contributor history
    prs = repo.get_pulls(state="all", sort="created", direction="asc")
    total_processed = 0
    last_save_count = 0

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

        # Save contributors periodically (every 500 PRs)
        if total_processed % 500 == 0:
            print(
                f"\r  Contributors: {total_processed} PRs scanned, "
                f"{len(contributors)} unique | API: {get_cached_rate_limit()}",
                end="",
            )

            # Save new contributors incrementally
            if len(contributors) > last_save_count:
                batch = []
                for uname, data in contributors.items():
                    first_month = get_month(data["first_date"])
                    batch.append(
                        Contributor(
                            repo_id=repo_id,
                            username=uname,
                            first_contribution_date=data["first_date"],
                            total_prs=data["pr_count"],
                            is_ai_era_joiner=first_month >= ai_era_start,
                        )
                    )
                storage.upsert_contributors(batch)
                storage.update_collection_progress(
                    repo_id, "contributors", items_processed=len(contributors)
                )
                last_save_count = len(contributors)

    print()

    # Final save of all contributors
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

    storage.upsert_contributors(result)

    # Clear progress on completion
    storage.clear_collection_progress(repo_id, "contributors")

    logger.info(
        f"[CONTRIBUTORS] Done: {len(contributors)} unique contributors "
        f"from {total_processed} PRs"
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


def collect_repo_git_only(
    repo_name: str,
    force_refresh: bool = False,
    max_age_days: int = 7,
) -> dict:
    """Sweep 1: Clone repo and extract commits/releases from git.

    Fast operation that doesn't use API rate limits (except 1 call for metadata).
    Marks repo as 'git_complete' when done.

    Args:
        repo_name: Full repository name (e.g., "fastapi/fastapi")
        force_refresh: If True, re-clone and re-extract
        max_age_days: Consider git clone fresh if updated within this many days

    Returns:
        Dict with collection stats
    """
    from . import git_collector, storage

    storage.init_db()

    start_month = DATE_RANGE[0]
    end_month = DATE_RANGE[1]

    # Fetch repo metadata (1 API call) to get repo_id
    gh = get_github_client()
    logger.info(f"[GIT-SWEEP] Starting {repo_name}")

    repo_info, _ = fetch_repo_metadata(gh, repo_name)
    repo_id = storage.upsert_repo(repo_info)
    storage.update_repo_status(repo_id, "git_in_progress")

    try:
        # Clone/update repo locally
        repo_path = git_collector.ensure_repo_cloned(
            repo_name, repo_id, max_age_days, force_refresh
        )

        # Extract commits from git
        commits = git_collector.fetch_commits_from_git(
            repo_path, repo_id, start_month, end_month
        )
        storage.upsert_commits_monthly(commits)
        commits_count = sum(c.commit_count for c in commits)

        # Extract releases from git tags
        releases = git_collector.fetch_releases_from_git(repo_path, repo_id)
        storage.upsert_releases(releases)

        # Mark as git_complete (ready for API sweep)
        storage.update_repo_status(repo_id, "git_complete")

        logger.info(
            f"[GIT-SWEEP] Done {repo_name}: "
            f"{commits_count} commits, {len(releases)} releases"
        )

        return {
            "repo": repo_name,
            "repo_id": repo_id,
            "sweep": "git",
            "commits_count": commits_count,
            "commits_months": len(commits),
            "releases_count": len(releases),
        }

    except Exception as e:
        error_msg = f"{type(e).__name__}: {e}"
        logger.error(f"[GIT-SWEEP] Failed {repo_name}: {error_msg}")
        storage.update_repo_status(repo_id, "failed", error_msg)
        raise


def collect_repo_api_only(
    repo_name: str,
    force_refresh: bool = False,
) -> dict:
    """Sweep 2: Fetch PRs and issues via GraphQL API.

    Uses GraphQL for ~70% fewer API calls compared to REST.
    Requires repo to be in 'git_complete' status (or force_refresh=True).
    Marks repo as 'completed' when done.

    Args:
        repo_name: Full repository name (e.g., "fastapi/fastapi")
        force_refresh: If True, re-fetch even if data exists

    Returns:
        Dict with collection stats
    """
    import json

    from . import graphql_collector, storage

    storage.init_db()

    start_month = DATE_RANGE[0]
    end_month = DATE_RANGE[1]

    # Get repo_id
    repo_id = storage.get_repo_id(repo_name)
    if not repo_id:
        raise ValueError(f"Repo {repo_name} not found. Run git sweep first.")

    start_time = datetime.now()

    # Check for resume state
    pr_progress = storage.get_collection_progress(repo_id, "prs")
    issue_progress = storage.get_collection_progress(repo_id, "issues")

    pr_cursor = pr_progress["cursor"] if pr_progress else None
    pr_state = None
    if pr_progress and pr_progress["state_json"]:
        try:
            pr_state = json.loads(pr_progress["state_json"])
        except (json.JSONDecodeError, TypeError):
            pass

    issue_cursor = issue_progress["cursor"] if issue_progress else None
    issue_state = None
    if issue_progress and issue_progress["state_json"]:
        try:
            issue_state = json.loads(issue_progress["state_json"])
        except (json.JSONDecodeError, TypeError):
            pass

    if pr_cursor or issue_cursor:
        logger.info(
            f"[API-SWEEP] Resuming {repo_name} (PR cursor: {bool(pr_cursor)}, Issue cursor: {bool(issue_cursor)})"
        )
    else:
        logger.info(f"[API-SWEEP] Starting {repo_name}")

    storage.update_repo_status(repo_id, "api_in_progress")

    try:
        # Fetch PRs via GraphQL (with contributor tracking)
        prs, contributor_data, _ = graphql_collector.fetch_prs_graphql(
            repo_name,
            repo_id,
            start_month,
            end_month,
            resume_cursor=pr_cursor,
            resume_state=pr_state,
        )
        prs_count = sum(p.opened_count for p in prs)

        # Fetch issues via GraphQL
        issues = graphql_collector.fetch_issues_graphql(
            repo_name,
            repo_id,
            start_month,
            end_month,
            resume_cursor=issue_cursor,
            resume_state=issue_state,
        )
        issues_count = sum(i.opened_count for i in issues)

        # Build contributors from PR data
        contributors = graphql_collector.build_contributors_from_pr_data(
            repo_id, contributor_data
        )
        storage.upsert_contributors(contributors)

        # Mark as completed
        storage.update_repo_status(repo_id, "completed")
        storage.clear_collection_progress(repo_id)

    except Exception as e:
        error_msg = f"{type(e).__name__}: {e}"
        logger.error(f"[API-SWEEP] Failed {repo_name}: {error_msg}")
        storage.update_repo_status(repo_id, "failed", error_msg)
        raise

    duration = (datetime.now() - start_time).total_seconds()

    logger.info(f"[API-SWEEP] Done {repo_name} | Duration: {duration:.1f}s")

    return {
        "repo": repo_name,
        "repo_id": repo_id,
        "sweep": "api",
        "prs_count": prs_count,
        "issues_count": issues_count,
        "contributors_count": len(contributors),
        "api_stats": {
            "duration_seconds": round(duration, 1),
            "note": "GraphQL API (cursor-based pagination)",
        },
    }


def collect_repo(
    repo_name: str,
    force_refresh: bool = False,
    max_age_days: int = 7,
) -> dict:
    """Collect data for a single repository using hybrid local git + API approach.

    Uses local git clone for commits and releases (fast), API for PRs/Issues (GitHub-only).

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
    from . import git_collector, storage

    storage.init_db()

    # Check for existing data
    collection_info = storage.get_repo_collection_info(repo_name)

    if collection_info and not force_refresh:
        repo_id, collected_at, latest_month = collection_info
        age = datetime.now() - collected_at

        # Fresh data - use cache (only if we have actual data)
        if age.days < max_age_days and latest_month is not None:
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

    # Fetch repo metadata first to get repo_id (API - 1 call, reuses repo object)
    repo_info, repo = fetch_repo_metadata(gh, repo_name)
    repo_id = storage.upsert_repo(repo_info)
    storage.update_repo_status(repo_id, "in_progress")

    try:
        # === LOCAL GIT: Commits and Releases (fast!) ===

        # Ensure repo is cloned/updated locally
        repo_path = git_collector.ensure_repo_cloned(
            repo_name, repo_id, max_age_days, force_refresh
        )

        # Fetch commits from LOCAL GIT (no API calls!)
        commits = git_collector.fetch_commits_from_git(
            repo_path, repo_id, start_month, end_month
        )
        storage.upsert_commits_monthly(commits)
        stats.commits_processed = sum(c.commit_count for c in commits)

        # Fetch releases from LOCAL GIT (no API calls!)
        releases = git_collector.fetch_releases_from_git(repo_path, repo_id)
        storage.upsert_releases(releases)
        stats.releases_processed = len(releases)

        # === GITHUB API: PRs, Issues, Contributors ===
        # Reuse repo object from metadata fetch (no additional API call)

        # Fetch PRs (saves internally with checkpointing, also collects contributor data)
        prs, contributor_data = fetch_prs_monthly(
            gh, repo, repo_id, start_month, end_month
        )
        stats.prs_processed = sum(p.opened_count for p in prs)

        # Fetch issues (saves internally with checkpointing)
        issues = fetch_issues_monthly(gh, repo, repo_id, start_month, end_month)
        stats.issues_processed = sum(i.opened_count for i in issues)

        # Build contributors from PR data (NO API calls - data already collected!)
        contributors = build_contributors_from_pr_data(repo_id, contributor_data)
        storage.upsert_contributors(contributors)
        logger.info(
            f"[CONTRIBUTORS] Saved {len(contributors)} contributors from PR data"
        )

        # Collection successful - update status and clear all progress
        storage.update_repo_status(repo_id, "completed")
        storage.clear_collection_progress(repo_id)  # Clear all data types

    except Exception as e:
        # Collection failed - update status with error
        error_msg = f"{type(e).__name__}: {e}"
        logger.error(f"Collection failed for {repo_name}: {error_msg}")
        storage.update_repo_status(repo_id, "failed", error_msg)
        raise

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
