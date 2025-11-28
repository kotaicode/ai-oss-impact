"""GitHub API data collection."""

import logging
import re
import time
from collections import defaultdict
from datetime import datetime

from github import Github, RateLimitExceededException
from github.Repository import Repository

from .config import AI_KEYWORDS, DATE_RANGE, get_cluster, get_settings
from .models import CommitsMonthly, PRsMonthly, RepoInfo

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Compile regex pattern for AI keywords (case-insensitive)
AI_PATTERN = re.compile(
    "|".join(re.escape(kw) for kw in AI_KEYWORDS),
    re.IGNORECASE,
)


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

        # Stats (lines, files) - requires additional API call
        # Only fetch for a sample to reduce API usage
        if data["commit_count"] <= 50:  # Sample first 50 commits per month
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

    Returns dict with collection stats.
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

    # Fetch from GitHub
    gh = get_github_client()
    repo_info = fetch_repo_metadata(gh, repo_name)

    # Upsert repo (get or create repo_id)
    repo_id = storage.upsert_repo(repo_info)

    # Get repository object for further queries
    repo = gh.get_repo(repo_name)

    # Fetch and store commits
    commits = fetch_commits_monthly(gh, repo, repo_id, start_month, end_month)
    storage.upsert_commits_monthly(commits)

    # Fetch and store PRs
    prs = fetch_prs_monthly(gh, repo, repo_id, start_month, end_month)
    storage.upsert_prs_monthly(prs)

    # Get rate limit info
    remaining, _ = gh.rate_limiting

    return {
        "repo": repo_name,
        "repo_id": repo_id,
        "cached": False,
        "start_month": start_month,
        "end_month": end_month,
        "commits_months": len(commits),
        "prs_months": len(prs),
        "total_commits": sum(c.commit_count for c in commits),
        "total_prs": sum(p.opened_count for p in prs),
        "rate_limit_remaining": remaining,
    }
