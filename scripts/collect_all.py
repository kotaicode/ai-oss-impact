#!/usr/bin/env python
"""Collect data for all repositories in the cohort.

Usage:
    uv run python scripts/collect_all.py [--sweep git|api|all] [--repo REPO] [--force-refresh] [--stale-days N] [--dry-run]

Examples:
    # Collect all repos (both sweeps)
    uv run python scripts/collect_all.py

    # Git sweep only for a specific repo
    uv run python scripts/collect_all.py --sweep git --repo microsoft/typescript

    # API sweep for a specific repo (must have git_complete status)
    uv run python scripts/collect_all.py --sweep api --repo fastapi/fastapi

    # Force re-collect a specific repo
    uv run python scripts/collect_all.py --repo pandas-dev/pandas --force-refresh

    # Re-collect repos not updated in 30 days
    uv run python scripts/collect_all.py --sweep api --stale-days 30

Sweep modes:
    git  - Clone repos and extract commits/releases (fast, minimal API)
    api  - Fetch PRs/issues for repos with git_complete status (slow, API-heavy)
    all  - Both sweeps in sequence (default)

Environment overrides (.env.local):
    COLLECT_REPOS=owner/repo1,owner/repo2  # Test subset
    DATE_RANGE_START=2022-01
    DATE_RANGE_END=2024-06
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING

# Add src to path before importing project modules
sys.path.insert(0, str(Path(__file__).parent.parent))

from src import collector, storage  # noqa: E402
from src.config import CLUSTER_MAP, get_repos_to_collect  # noqa: E402

if TYPE_CHECKING:
    pass

# Force unbuffered output for real-time progress
print = partial(print, flush=True)


def run_git_sweep(repos: list[str], force_refresh: bool) -> dict:
    """Run git sweep: clone repos, extract commits and releases."""
    results = {"completed": [], "failed": []}

    for i, repo in enumerate(repos, 1):
        cluster = CLUSTER_MAP.get(repo, "unknown")
        print(f"\n[GIT {i}/{len(repos)}] {repo} ({cluster})")

        try:
            result = collector.collect_repo_git_only(repo, force_refresh=force_refresh)
            commits = result.get("commits_count", 0)
            releases = result.get("releases_count", 0)
            print(f"  -> {commits} commits, {releases} releases")
            results["completed"].append(repo)

        except Exception as e:
            print(f"  -> FAILED: {e}")
            results["failed"].append({"repo": repo, "error": str(e)})

    return results


def run_api_sweep(
    repos: list[str], force_refresh: bool, stale_days: int | None = None
) -> dict:
    """Run API sweep: fetch PRs and issues for repos with git data."""
    # Get repos that need API collection
    if force_refresh:
        # If force refresh, use the provided repos list
        repos_to_process = repos
    else:
        # Get repos with git_complete status (never API-collected)
        git_complete_repos = storage.get_repos_needing_api(repos)
        repos_to_process = [r["full_name"] for r in git_complete_repos]

        # Also include stale repos if --stale-days is specified
        if stale_days is not None:
            stale_repos = storage.get_stale_repos(stale_days, repos)
            stale_names = [r["full_name"] for r in stale_repos]
            # Merge without duplicates, preserving order
            for name in stale_names:
                if name not in repos_to_process:
                    repos_to_process.append(name)
            if stale_repos:
                print(
                    f"\nIncluding {len(stale_repos)} stale repos (>{stale_days} days old)"
                )

        if not repos_to_process:
            print("\nNo repos need API collection (none in git_complete status)")
            if stale_days is None:
                print("Run with --sweep git first, --stale-days N, or --force-refresh")
            else:
                print(f"No stale repos found (all collected within {stale_days} days)")
            return {"completed": [], "failed": [], "skipped": repos}

    results = {"completed": [], "failed": []}

    for i, repo in enumerate(repos_to_process, 1):
        cluster = CLUSTER_MAP.get(repo, "unknown")
        print(f"\n[API {i}/{len(repos_to_process)}] {repo} ({cluster})")

        try:
            result = collector.collect_repo_api_only(repo, force_refresh=force_refresh)
            prs = result.get("prs_count", 0)
            issues = result.get("issues_count", 0)
            api_calls = result.get("api_stats", {}).get("api_calls_used", "?")
            print(f"  -> {prs} PRs, {issues} issues ({api_calls} API calls)")
            results["completed"].append(repo)

        except Exception as e:
            print(f"  -> FAILED: {e}")
            results["failed"].append({"repo": repo, "error": str(e)})

    return results


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Collect GitHub data for repository cohort"
    )
    parser.add_argument(
        "--sweep",
        choices=["git", "api", "all"],
        default="all",
        help="Which sweep to run: git (commits/releases), api (PRs/issues), all (both)",
    )
    parser.add_argument(
        "--force-refresh",
        action="store_true",
        help="Ignore cache, re-fetch all data",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show repos to collect without fetching",
    )
    parser.add_argument(
        "--repo",
        type=str,
        help="Specific repo to collect (e.g., microsoft/typescript). Overrides COLLECT_REPOS.",
    )
    parser.add_argument(
        "--stale-days",
        type=int,
        default=None,
        help="Re-collect completed repos not updated in N days (API sweep only)",
    )
    args = parser.parse_args()

    # Determine repos to process
    if args.repo:
        # Single repo mode - validate it exists in CLUSTER_MAP
        if args.repo not in CLUSTER_MAP:
            print(f"Error: '{args.repo}' not in CLUSTER_MAP")
            print(f"Valid repos: {', '.join(sorted(CLUSTER_MAP.keys()))}")
            return 1
        repos = [args.repo]
    else:
        repos = get_repos_to_collect()
    storage.init_db()

    print(f"[{datetime.now():%H:%M:%S}] Cohort collection")
    print(f"  Repos: {len(repos)}")
    print(f"  Sweep: {args.sweep}")
    print(f"  Force refresh: {args.force_refresh}")
    if args.stale_days is not None:
        print(f"  Stale days: {args.stale_days}")

    if args.dry_run:
        print("\nDry run - repos to collect:")
        for repo in repos:
            cluster = CLUSTER_MAP.get(repo, "unknown")
            print(f"  - {repo} ({cluster})")

        # Show current status counts
        summary = storage.get_collection_summary()
        print(f"\nCurrent status: {summary}")
        return 0

    # Check rate limit before starting (only for API sweep)
    if args.sweep in ("api", "all"):
        gh = collector.get_github_client()
        remaining, limit = gh.rate_limiting
        print(f"  API rate limit: {remaining}/{limit}")

        if remaining < 500:
            print(f"\n⚠️  Warning: Low rate limit ({remaining}). Consider waiting.")

    start_time = datetime.now()
    all_results: dict[str, dict | None] = {"git": None, "api": None}

    # Run git sweep
    if args.sweep in ("git", "all"):
        print("\n" + "=" * 50)
        print("GIT SWEEP - Cloning and extracting commits/releases")
        print("=" * 50)
        all_results["git"] = run_git_sweep(repos, args.force_refresh)

    # Run API sweep
    if args.sweep in ("api", "all"):
        print("\n" + "=" * 50)
        print("API SWEEP - Fetching PRs and issues")
        print("=" * 50)
        all_results["api"] = run_api_sweep(repos, args.force_refresh, args.stale_days)

    # Summary
    elapsed = (datetime.now() - start_time).total_seconds()
    print("\n" + "=" * 50)
    print("COLLECTION COMPLETE")
    print(f"  Duration: {elapsed:.1f}s ({elapsed / 60:.1f} min)")

    if all_results["git"]:
        git_r = all_results["git"]
        print("\n  Git sweep:")
        print(f"    Completed: {len(git_r['completed'])}")
        print(f"    Failed:    {len(git_r['failed'])}")

    if all_results["api"]:
        api_r = all_results["api"]
        print("\n  API sweep:")
        print(f"    Completed: {len(api_r['completed'])}")
        print(f"    Failed:    {len(api_r['failed'])}")

    # Show failures
    all_failed = []
    if all_results["git"]:
        all_failed.extend(all_results["git"]["failed"])
    if all_results["api"]:
        all_failed.extend(all_results["api"]["failed"])

    if all_failed:
        print("\nFailed repos:")
        for f in all_failed:
            print(f"  - {f['repo']}: {f['error']}")

    # Show DB summary
    summary = storage.get_collection_summary()
    print(f"\nDatabase status: {summary}")

    # Final rate limit
    if args.sweep in ("api", "all"):
        gh = collector.get_github_client()
        remaining, limit = gh.rate_limiting
        print(f"API rate limit remaining: {remaining}/{limit}")

    return 1 if all_failed else 0


if __name__ == "__main__":
    sys.exit(main())
