"""GitHub GraphQL API data collection.

Uses GraphQL for ~70% fewer API calls compared to REST:
- REST: 30 items/page, lazy-loaded properties
- GraphQL: 100 items/page, all fields in single response

Rate Limiting:
- GraphQL uses points system (5,000 points/hour)
- Each query costs ~1 point (plus complexity for large responses)
- 100-item pages are more efficient than 30-item REST pages
"""

import json
import logging
import re
import time
from collections import defaultdict
from datetime import datetime
from functools import partial

import requests

from .config import AI_KEYWORDS, DATE_RANGE, get_settings
from .models import Contributor, IssuesMonthly, PRsMonthly

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)

# Force unbuffered output for real-time progress
print = partial(print, flush=True)

GITHUB_GRAPHQL_URL = "https://api.github.com/graphql"

# Compile regex pattern for AI keywords (case-insensitive)
AI_PATTERN = re.compile(
    "|".join(re.escape(kw) for kw in AI_KEYWORDS),
    re.IGNORECASE,
)

# GraphQL query for pull requests
PR_QUERY = """
query($owner: String!, $name: String!, $cursor: String) {
  repository(owner: $owner, name: $name) {
    pullRequests(first: 100, after: $cursor, orderBy: {field: CREATED_AT, direction: ASC}) {
      pageInfo {
        hasNextPage
        endCursor
      }
      nodes {
        number
        title
        body
        createdAt
        mergedAt
        closedAt
        state
        author { login }
      }
    }
  }
  rateLimit {
    remaining
    resetAt
  }
}
"""

# GraphQL query for issues (excludes PRs)
ISSUE_QUERY = """
query($owner: String!, $name: String!, $cursor: String) {
  repository(owner: $owner, name: $name) {
    issues(first: 100, after: $cursor, orderBy: {field: CREATED_AT, direction: ASC}) {
      pageInfo {
        hasNextPage
        endCursor
      }
      nodes {
        number
        title
        body
        createdAt
        closedAt
        state
        author { login }
      }
    }
  }
  rateLimit {
    remaining
    resetAt
  }
}
"""


def _get_token() -> str:
    """Get GitHub token from settings."""
    return get_settings().github_token


def _graphql_request(query: str, variables: dict) -> dict:
    """Execute a GraphQL query.

    Args:
        query: GraphQL query string
        variables: Query variables

    Returns:
        Response data dict

    Raises:
        requests.HTTPError: On API errors
        ValueError: On GraphQL errors
    """
    token = _get_token()
    response = requests.post(
        GITHUB_GRAPHQL_URL,
        json={"query": query, "variables": variables},
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
        timeout=30,
    )
    response.raise_for_status()

    data = response.json()

    # Check for GraphQL errors
    if "errors" in data:
        errors = data["errors"]
        error_msg = "; ".join(e.get("message", str(e)) for e in errors)
        raise ValueError(f"GraphQL error: {error_msg}")

    return data["data"]


def _check_rate_limit(rate_limit: dict) -> None:
    """Check rate limit and sleep if necessary."""
    remaining = rate_limit.get("remaining", 5000)
    reset_at = rate_limit.get("resetAt")

    if remaining < 50:
        if reset_at:
            reset_time = datetime.fromisoformat(reset_at.replace("Z", "+00:00"))
            now = datetime.now(reset_time.tzinfo)
            sleep_seconds = max(0, (reset_time - now).total_seconds()) + 10
        else:
            sleep_seconds = 60

        logger.warning(
            f"GraphQL rate limit low ({remaining} remaining). "
            f"Sleeping for {sleep_seconds:.0f}s..."
        )
        time.sleep(sleep_seconds)


def _get_month(dt_str: str) -> str:
    """Extract YYYY-MM from ISO datetime string."""
    return dt_str[:7]


def _has_ai_mention(text: str | None) -> bool:
    """Check if text contains AI-related keywords."""
    if not text:
        return False
    return bool(AI_PATTERN.search(text))


def fetch_prs_graphql(
    repo_name: str,
    repo_id: int,
    start_month: str = DATE_RANGE[0],
    end_month: str = DATE_RANGE[1],
    resume_cursor: str | None = None,
    resume_state: dict | None = None,
) -> tuple[list[PRsMonthly], dict[str, dict], dict]:
    """Fetch PRs using GraphQL with cursor-based pagination.

    Args:
        repo_name: Full repo name like "owner/repo"
        repo_id: Database ID for the repo
        start_month: Start of date range (YYYY-MM)
        end_month: End of date range (YYYY-MM)
        resume_cursor: GraphQL cursor to resume from
        resume_state: Restored state dict with known_contributors, monthly_data

    Returns:
        Tuple of (prs_monthly_list, contributor_data, final_state)
        - prs_monthly_list: List of PRsMonthly models
        - contributor_data: Dict of {username: {"first_date": datetime, "pr_count": int}}
        - final_state: State dict to save for resume (for last page checkpoint)
    """
    from . import storage

    owner, name = repo_name.split("/")

    # Initialize or restore state
    if resume_state:
        known_contributors = set(resume_state.get("known_contributors", []))
        monthly_data = defaultdict(
            lambda: {
                "opened": 0,
                "merged": 0,
                "closed_not_merged": 0,
                "merge_times": [],
                "first_timer_prs": 0,
                "first_timer_merged": 0,
                "ai_mentions": 0,
            },
            resume_state.get("monthly_data", {}),
        )
        contributor_data = resume_state.get("contributor_data", {})
        # Convert stored dates back to datetime
        for _username, data in contributor_data.items():
            if isinstance(data["first_date"], str):
                data["first_date"] = datetime.fromisoformat(data["first_date"])
        saved_months = set(resume_state.get("saved_months", []))
        total_processed = resume_state.get("total_processed", 0)
        in_range_count = resume_state.get("in_range_count", 0)
        logger.info(
            f"[GQL-PRs] Resuming {repo_name} from cursor "
            f"(restored {len(known_contributors)} contributors, {total_processed} processed)"
        )
    else:
        known_contributors: set[str] = set()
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
        contributor_data: dict[str, dict] = {}
        saved_months: set[str] = set()
        total_processed = 0
        in_range_count = 0
        logger.info(f"[GQL-PRs] Fetching {repo_name} ({start_month} to {end_month})...")

    cursor = resume_cursor
    api_calls = 0
    last_month_seen = ""

    def track_contributor(username: str, created_at: datetime, month: str) -> None:
        """Track contributor data from PR."""
        if username not in contributor_data:
            contributor_data[username] = {"first_date": created_at, "pr_count": 0}
        elif created_at < contributor_data[username]["first_date"]:
            contributor_data[username]["first_date"] = created_at
        if start_month <= month <= end_month:
            contributor_data[username]["pr_count"] += 1

    def build_state() -> dict:
        """Build state dict for checkpoint."""
        # Serialize contributor_data dates
        serializable_contributors = {}
        for username, data in contributor_data.items():
            serializable_contributors[username] = {
                "first_date": data["first_date"].isoformat(),
                "pr_count": data["pr_count"],
            }
        return {
            "known_contributors": list(known_contributors),
            "monthly_data": dict(monthly_data),
            "contributor_data": serializable_contributors,
            "saved_months": list(saved_months),
            "total_processed": total_processed,
            "in_range_count": in_range_count,
        }

    while True:
        # Execute GraphQL query
        data = _graphql_request(
            PR_QUERY, {"owner": owner, "name": name, "cursor": cursor}
        )
        api_calls += 1

        # Check rate limit
        if "rateLimit" in data:
            _check_rate_limit(data["rateLimit"])
            remaining = data["rateLimit"].get("remaining", "?")
        else:
            remaining = "?"

        prs_data = data["repository"]["pullRequests"]
        page_info = prs_data["pageInfo"]
        nodes = prs_data["nodes"]

        for pr in nodes:
            if not pr:
                continue

            created_at_str = pr["createdAt"]
            if not created_at_str:
                continue

            created_at = datetime.fromisoformat(created_at_str.replace("Z", "+00:00"))
            month = _get_month(created_at_str)
            username = pr["author"]["login"] if pr.get("author") else None

            # Track contributor for ALL PRs (needed for accurate first_date)
            if username:
                track_contributor(username, created_at, month)
                known_contributors.add(username)

            # Skip PRs outside date range
            if not (start_month <= month <= end_month):
                total_processed += 1
                continue

            # When month changes (oldest-first), save previous month
            if month != last_month_seen and last_month_seen:
                if (
                    last_month_seen not in saved_months
                    and last_month_seen in monthly_data
                ):
                    model = _build_prs_monthly_model(
                        repo_id, last_month_seen, monthly_data[last_month_seen]
                    )
                    storage.upsert_prs_monthly([model])
                    saved_months.add(last_month_seen)
                    del monthly_data[last_month_seen]
                    logger.info(
                        f"  [{last_month_seen}] saved | GQL remaining: {remaining}"
                    )

            last_month_seen = month
            in_range_count += 1
            data_month = monthly_data[month]
            data_month["opened"] += 1

            # Check if first-time contributor
            is_first_timer = False
            if username and username not in known_contributors:
                is_first_timer = True
                data_month["first_timer_prs"] += 1
                known_contributors.add(username)

            # AI mention check
            title = pr.get("title") or ""
            body = pr.get("body") or ""
            if _has_ai_mention(title) or _has_ai_mention(body):
                data_month["ai_mentions"] += 1

            # Merge status
            state = pr.get("state", "")
            merged_at_str = pr.get("mergedAt")

            if merged_at_str:
                data_month["merged"] += 1
                if is_first_timer:
                    data_month["first_timer_merged"] += 1
                merged_at = datetime.fromisoformat(merged_at_str.replace("Z", "+00:00"))
                merge_days = (merged_at - created_at).total_seconds() / 86400
                data_month["merge_times"].append(merge_days)
            elif state == "CLOSED":
                data_month["closed_not_merged"] += 1

            total_processed += 1

        # Save checkpoint after each page
        storage.update_collection_progress(
            repo_id,
            "prs",
            cursor=page_info["endCursor"],
            items_processed=total_processed,
            state_json=json.dumps(build_state()),
        )

        # Progress logging
        print(
            f"\r  PRs: {total_processed} scanned, {in_range_count} in range | "
            f"API: {api_calls} calls | GQL remaining: {remaining}",
            end="",
        )

        # Check for more pages
        if not page_info["hasNextPage"]:
            break

        cursor = page_info["endCursor"]

    print()  # Newline after progress

    # Save any remaining months
    result = []
    for month in sorted(monthly_data.keys()):
        if month not in saved_months:
            model = _build_prs_monthly_model(repo_id, month, monthly_data[month])
            storage.upsert_prs_monthly([model])
            result.append(model)

    # Clear progress on completion
    storage.clear_collection_progress(repo_id, "prs")

    logger.info(
        f"[GQL-PRs] Done: {in_range_count} PRs in range (scanned {total_processed} total) | "
        f"{api_calls} API calls | {len(contributor_data)} contributors tracked"
    )

    return result, contributor_data, build_state()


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


def fetch_issues_graphql(
    repo_name: str,
    repo_id: int,
    start_month: str = DATE_RANGE[0],
    end_month: str = DATE_RANGE[1],
    resume_cursor: str | None = None,
    resume_state: dict | None = None,
) -> list[IssuesMonthly]:
    """Fetch issues using GraphQL with cursor-based pagination.

    Args:
        repo_name: Full repo name like "owner/repo"
        repo_id: Database ID for the repo
        start_month: Start of date range (YYYY-MM)
        end_month: End of date range (YYYY-MM)
        resume_cursor: GraphQL cursor to resume from
        resume_state: Restored state dict with monthly_data

    Returns:
        List of IssuesMonthly models
    """
    from . import storage

    owner, name = repo_name.split("/")

    # Initialize or restore state
    if resume_state:
        monthly_data = defaultdict(
            lambda: {
                "opened": 0,
                "closed": 0,
                "close_times": [],
                "ai_mentions": 0,
            },
            resume_state.get("monthly_data", {}),
        )
        saved_months = set(resume_state.get("saved_months", []))
        total_processed = resume_state.get("total_processed", 0)
        in_range_count = resume_state.get("in_range_count", 0)
        logger.info(
            f"[GQL-Issues] Resuming {repo_name} from cursor "
            f"({total_processed} processed)"
        )
    else:
        monthly_data: dict[str, dict] = defaultdict(
            lambda: {
                "opened": 0,
                "closed": 0,
                "close_times": [],
                "ai_mentions": 0,
            }
        )
        saved_months: set[str] = set()
        total_processed = 0
        in_range_count = 0
        logger.info(
            f"[GQL-Issues] Fetching {repo_name} ({start_month} to {end_month})..."
        )

    cursor = resume_cursor
    api_calls = 0
    last_month_seen = ""

    def build_state() -> dict:
        """Build state dict for checkpoint."""
        return {
            "monthly_data": dict(monthly_data),
            "saved_months": list(saved_months),
            "total_processed": total_processed,
            "in_range_count": in_range_count,
        }

    while True:
        # Execute GraphQL query
        data = _graphql_request(
            ISSUE_QUERY, {"owner": owner, "name": name, "cursor": cursor}
        )
        api_calls += 1

        # Check rate limit
        if "rateLimit" in data:
            _check_rate_limit(data["rateLimit"])
            remaining = data["rateLimit"].get("remaining", "?")
        else:
            remaining = "?"

        issues_data = data["repository"]["issues"]
        page_info = issues_data["pageInfo"]
        nodes = issues_data["nodes"]

        for issue in nodes:
            if not issue:
                continue

            created_at_str = issue["createdAt"]
            if not created_at_str:
                continue

            created_at = datetime.fromisoformat(created_at_str.replace("Z", "+00:00"))
            month = _get_month(created_at_str)

            # Early exit if past end date (sorted ASC)
            if month > end_month:
                # We're past the range, but need to finish this page for checkpoint
                total_processed += 1
                continue

            # Skip issues before start date
            if month < start_month:
                total_processed += 1
                continue

            # When month changes (oldest-first), save previous month
            if month != last_month_seen and last_month_seen:
                if (
                    last_month_seen not in saved_months
                    and last_month_seen in monthly_data
                ):
                    model = _build_issues_monthly_model(
                        repo_id, last_month_seen, monthly_data[last_month_seen]
                    )
                    storage.upsert_issues_monthly([model])
                    saved_months.add(last_month_seen)
                    del monthly_data[last_month_seen]
                    logger.info(
                        f"  [{last_month_seen}] saved | GQL remaining: {remaining}"
                    )

            last_month_seen = month
            in_range_count += 1
            data_month = monthly_data[month]
            data_month["opened"] += 1

            # AI mention check
            title = issue.get("title") or ""
            body = issue.get("body") or ""
            if _has_ai_mention(title) or _has_ai_mention(body):
                data_month["ai_mentions"] += 1

            # Closed status
            state = issue.get("state", "")
            closed_at_str = issue.get("closedAt")

            if state == "CLOSED" and closed_at_str:
                data_month["closed"] += 1
                closed_at = datetime.fromisoformat(closed_at_str.replace("Z", "+00:00"))
                close_days = (closed_at - created_at).total_seconds() / 86400
                data_month["close_times"].append(close_days)

            total_processed += 1

        # Save checkpoint after each page
        storage.update_collection_progress(
            repo_id,
            "issues",
            cursor=page_info["endCursor"],
            items_processed=total_processed,
            state_json=json.dumps(build_state()),
        )

        # Progress logging
        print(
            f"\r  Issues: {total_processed} scanned, {in_range_count} in range | "
            f"API: {api_calls} calls | GQL remaining: {remaining}",
            end="",
        )

        # Check for more pages
        if not page_info["hasNextPage"]:
            break

        cursor = page_info["endCursor"]

    print()  # Newline after progress

    # Save any remaining months
    result = []
    for month in sorted(monthly_data.keys()):
        if month not in saved_months:
            model = _build_issues_monthly_model(repo_id, month, monthly_data[month])
            storage.upsert_issues_monthly([model])
            result.append(model)

    # Clear progress on completion
    storage.clear_collection_progress(repo_id, "issues")

    logger.info(
        f"[GQL-Issues] Done: {in_range_count} issues in range | {api_calls} API calls"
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
        first_date = data["first_date"]
        # Handle both datetime and string
        if isinstance(first_date, str):
            first_date = datetime.fromisoformat(first_date)
        first_month = first_date.strftime("%Y-%m")

        result.append(
            Contributor(
                repo_id=repo_id,
                username=username,
                first_contribution_date=first_date,
                total_prs=data["pr_count"],
                is_ai_era_joiner=first_month >= ai_era_start,
            )
        )

    return result
