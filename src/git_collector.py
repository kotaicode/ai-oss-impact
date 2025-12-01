"""Local git operations for data collection.

Replaces expensive GitHub API calls with local git commands for:
- Commits: git log with stats
- Releases: git tags
"""

import logging
import re
import subprocess
from collections import defaultdict
from datetime import datetime
from pathlib import Path

from .config import AI_KEYWORDS, DATE_RANGE, REPOS_DIR
from .models import CommitsMonthly, Release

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

# Shallow clone boundary
SHALLOW_SINCE = "2020-01-01"


def get_repo_path(repo_name: str) -> Path:
    """Get local path for a repository.

    Args:
        repo_name: Full repo name like "owner/repo"

    Returns:
        Path like repos/owner/repo/
    """
    owner, name = repo_name.split("/")
    return REPOS_DIR / owner / name


def _run_git(args: list[str], cwd: Path) -> subprocess.CompletedProcess:
    """Run a git command in the specified directory."""
    return subprocess.run(
        ["git"] + args,
        cwd=cwd,
        capture_output=True,
        text=True,
        check=True,
    )


def _get_default_branch(repo_path: Path) -> str:
    """Detect the default branch of a repository."""
    try:
        result = _run_git(["symbolic-ref", "refs/remotes/origin/HEAD"], repo_path)
        # Output like "refs/remotes/origin/main"
        return result.stdout.strip().split("/")[-1]
    except subprocess.CalledProcessError:
        # Fallback: try common branch names
        for branch in ["main", "master"]:
            try:
                _run_git(["rev-parse", f"origin/{branch}"], repo_path)
                return branch
            except subprocess.CalledProcessError:
                continue
        return "main"  # Default fallback


def clone_repo(repo_name: str) -> tuple[Path, str]:
    """Clone a repository with shallow history since 2020.

    Args:
        repo_name: Full repo name like "owner/repo"

    Returns:
        Tuple of (repo_path, default_branch)
    """
    repo_path = get_repo_path(repo_name)
    repo_path.parent.mkdir(parents=True, exist_ok=True)

    url = f"https://github.com/{repo_name}.git"

    logger.info(f"[GIT] Cloning {repo_name} (shallow since {SHALLOW_SINCE})...")

    # Clone without tags (shallow clone excludes old tags)
    subprocess.run(
        [
            "git",
            "clone",
            "--shallow-since",
            SHALLOW_SINCE,
            "--single-branch",
            "--no-tags",
            url,
            str(repo_path),
        ],
        capture_output=True,
        text=True,
        check=True,
    )

    # Fetch ALL tags separately (includes tags pointing to old commits)
    _run_git(["fetch", "--tags", "--force"], repo_path)

    default_branch = _get_default_branch(repo_path)
    logger.info(f"[GIT] Cloned {repo_name} (branch: {default_branch})")

    return repo_path, default_branch


def update_repo(repo_path: Path, default_branch: str) -> None:
    """Update an existing repo clone with latest commits.

    Fetches new commits while maintaining the shallow boundary.
    """
    logger.info(f"[GIT] Updating {repo_path.name}...")

    # Fetch with shallow-since to maintain boundary
    _run_git(["fetch", "--shallow-since", SHALLOW_SINCE, "origin"], repo_path)

    # Reset to latest
    _run_git(["reset", "--hard", f"origin/{default_branch}"], repo_path)

    # Refresh tags (ensure we have all tags including new ones)
    _run_git(["fetch", "--tags", "--force"], repo_path)

    logger.info(f"[GIT] Updated {repo_path.name}")


def ensure_repo_cloned(
    repo_name: str,
    repo_id: int,
    max_age_days: int = 7,
    force_refresh: bool = False,
) -> Path:
    """Ensure repo is cloned and up-to-date.

    Args:
        repo_name: Full repo name like "owner/repo"
        repo_id: Database ID for the repo
        max_age_days: Consider clone fresh if updated within this many days
        force_refresh: If True, always update

    Returns:
        Path to the local repo
    """
    from . import storage

    repo_path = get_repo_path(repo_name)
    clone_info = storage.get_repo_clone(repo_id)

    if clone_info and repo_path.exists():
        # Repo already cloned - check freshness
        age = datetime.now() - clone_info["updated_at"]

        if not force_refresh and age.days < max_age_days:
            logger.info(
                f"[GIT] Using cached clone for {repo_name} "
                f"(updated {age.days} days ago)"
            )
            return repo_path

        # Stale - update it
        try:
            update_repo(repo_path, clone_info["default_branch"])
            storage.update_repo_clone_timestamp(repo_id)
            return repo_path
        except subprocess.CalledProcessError as e:
            logger.warning(f"[GIT] Update failed, re-cloning: {e.stderr}")
            # Fall through to re-clone

    # Clone fresh
    if repo_path.exists():
        import shutil

        shutil.rmtree(repo_path)

    repo_path, default_branch = clone_repo(repo_name)
    storage.upsert_repo_clone(repo_id, str(repo_path), default_branch)

    return repo_path


def _parse_numstat_block(lines: list[str]) -> tuple[int, int, int]:
    """Parse numstat lines to get additions, deletions, files changed.

    Returns:
        Tuple of (lines_added, lines_deleted, files_changed)
    """
    added = 0
    deleted = 0
    files = 0

    for line in lines:
        if not line.strip():
            continue
        parts = line.split("\t")
        if len(parts) >= 2:
            try:
                # "-" means binary file
                a = int(parts[0]) if parts[0] != "-" else 0
                d = int(parts[1]) if parts[1] != "-" else 0
                added += a
                deleted += d
                files += 1
            except ValueError:
                continue

    return added, deleted, files


def fetch_commits_from_git(
    repo_path: Path,
    repo_id: int,
    start_month: str = DATE_RANGE[0],
    end_month: str = DATE_RANGE[1],
) -> list[CommitsMonthly]:
    """Extract commit data from local git repo.

    Args:
        repo_path: Path to cloned repo
        repo_id: Database ID for the repo
        start_month: Start of date range (YYYY-MM)
        end_month: End of date range (YYYY-MM)

    Returns:
        List of CommitsMonthly objects
    """
    logger.info(f"[GIT-COMMITS] Extracting from {repo_path.name}...")

    # Build date range for git
    since = f"{start_month}-01"
    # End of end_month
    end_year, end_m = end_month.split("-")
    if int(end_m) == 12:
        until = f"{int(end_year) + 1}-01-01"
    else:
        until = f"{end_year}-{int(end_m) + 1:02d}-01"

    # Use a unique delimiter that won't appear in commit messages
    record_sep = "---END_COMMIT_RECORD---"
    field_sep = "---FIELD_SEP---"

    # Format: hash|parents|author|date|subject|body, followed by numstat
    # %P = parent hashes (empty for root/graft commits in shallow clones)
    log_format = f"%H{field_sep}%P{field_sep}%an{field_sep}%ai{field_sep}%s{field_sep}%b{record_sep}"

    try:
        result = _run_git(
            [
                "log",
                f"--format={log_format}",
                "--numstat",
                f"--since={since}",
                f"--until={until}",
            ],
            repo_path,
        )
    except subprocess.CalledProcessError as e:
        logger.error(f"[GIT-COMMITS] git log failed: {e.stderr}")
        return []

    # Parse output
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

    output = result.stdout
    total_commits = 0

    # Git outputs: <header>---END_COMMIT_RECORD---\n<numstat>\n<next header>...
    # So numstat for a commit appears AFTER its record separator.
    # Parse by finding all commits first, then match numstat to them.

    # Split by record separator
    parts = output.split(record_sep)

    # Build list of commits with their numstat
    commits_data = []
    for part in parts:
        part = part.strip()
        if not part:
            continue

        lines = part.split("\n")

        # Find the header line (contains field_sep)
        header_line = None
        header_idx = -1
        for idx, ln in enumerate(lines):
            if field_sep in ln:
                header_line = ln
                header_idx = idx
                break

        if header_line:
            # Lines before header are numstat from the previous commit
            numstat_before = [
                ln for ln in lines[:header_idx] if ln.strip() and "\t" in ln
            ]

            # Assign numstat to previous commit if exists
            if commits_data and numstat_before:
                commits_data[-1]["numstat"] = numstat_before

            # Parse this commit's header
            fields = header_line.split(field_sep)
            if len(fields) >= 5:
                commits_data.append(
                    {
                        "hash": fields[0].strip(),
                        "parents": fields[1].strip(),  # Empty for root/graft commits
                        "author": fields[2].strip(),
                        "date_str": fields[3].strip(),
                        "subject": fields[4].strip(),
                        "body": fields[5].strip() if len(fields) > 5 else "",
                        "numstat": [],  # Will be filled from next block
                    }
                )
        else:
            # No header - just numstat lines for the last commit
            numstat_lines = [ln for ln in lines if ln.strip() and "\t" in ln]
            if commits_data and numstat_lines:
                commits_data[-1]["numstat"] = numstat_lines

    # Process all commits
    graft_commits_skipped = 0
    for commit in commits_data:
        # Parse date
        try:
            date_part = commit["date_str"].split()[0]
            commit_date = datetime.strptime(date_part, "%Y-%m-%d")
        except (ValueError, IndexError):
            continue

        month = commit_date.strftime("%Y-%m")
        if not (start_month <= month <= end_month):
            continue

        # Skip numstat for root/graft commits (no parents in shallow clone)
        # These show ALL existing lines as "added" which skews the data
        is_graft_commit = not commit.get("parents", "").strip()

        if is_graft_commit:
            lines_added, lines_deleted, files = 0, 0, 0
            graft_commits_skipped += 1
        else:
            lines_added, lines_deleted, files = _parse_numstat_block(commit["numstat"])

        # Update monthly data
        data = monthly_data[month]
        data["commit_count"] += 1
        data["authors"].add(commit["author"])
        data["lines_added"] += lines_added
        data["lines_deleted"] += lines_deleted
        data["files_changed"].append(files)

        # Check for AI mentions in subject and body
        message = f"{commit['subject']}\n{commit['body']}"
        if AI_PATTERN.search(message):
            data["ai_mentions"] += 1

        total_commits += 1

    logger.info(
        f"[GIT-COMMITS] Extracted {total_commits} commits "
        f"across {len(monthly_data)} months"
        + (
            f" (skipped numstat for {graft_commits_skipped} graft commits)"
            if graft_commits_skipped
            else ""
        )
    )

    # Convert to CommitsMonthly models
    result_list = []
    for month in sorted(monthly_data.keys()):
        data = monthly_data[month]
        files_list = data["files_changed"]
        avg_files = sum(files_list) / len(files_list) if files_list else 0.0

        result_list.append(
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

    return result_list


def fetch_releases_from_git(repo_path: Path, repo_id: int) -> list[Release]:
    """Extract releases from git tags.

    Args:
        repo_path: Path to cloned repo
        repo_id: Database ID for the repo

    Returns:
        List of Release objects
    """
    logger.info(f"[GIT-RELEASES] Extracting from {repo_path.name}...")

    try:
        # Get all tags with their dates
        result = _run_git(
            [
                "for-each-ref",
                "--format=%(refname:short)|%(creatordate:iso-strict)",
                "refs/tags",
            ],
            repo_path,
        )
    except subprocess.CalledProcessError as e:
        logger.error(f"[GIT-RELEASES] git for-each-ref failed: {e.stderr}")
        return []

    releases = []
    for line in result.stdout.strip().split("\n"):
        if not line or "|" not in line:
            continue

        parts = line.split("|")
        tag_name = parts[0].strip()
        date_str = parts[1].strip() if len(parts) > 1 else ""

        if not date_str:
            # Try to get date from the tagged commit
            try:
                date_result = _run_git(
                    ["log", "-1", "--format=%ai", tag_name],
                    repo_path,
                )
                date_str = date_result.stdout.strip()
            except subprocess.CalledProcessError:
                continue

        if not date_str:
            continue

        try:
            # Parse ISO format or git date format
            if "T" in date_str:
                # ISO format: 2024-01-15T10:30:00+00:00
                published_at = datetime.fromisoformat(date_str.replace("Z", "+00:00"))
            else:
                # Git format: 2024-01-15 10:30:00 +0000
                date_part = " ".join(date_str.split()[:2])
                published_at = datetime.strptime(date_part, "%Y-%m-%d %H:%M:%S")
        except ValueError:
            continue

        month = published_at.strftime("%Y-%m")

        releases.append(
            Release(
                repo_id=repo_id,
                tag_name=tag_name,
                published_at=published_at,
                month=month,
            )
        )

    logger.info(f"[GIT-RELEASES] Extracted {len(releases)} releases")
    return releases
