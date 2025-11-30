#!/usr/bin/env python
"""Collect data for all repositories in the cohort.

Usage:
    uv run python scripts/collect_all.py [--force-refresh] [--dry-run]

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


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Collect GitHub data for repository cohort"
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
    args = parser.parse_args()

    repos = get_repos_to_collect()
    storage.init_db()

    print(f"[{datetime.now():%H:%M:%S}] Cohort collection")
    print(f"  Repos: {len(repos)}")
    print(f"  Force refresh: {args.force_refresh}")

    if args.dry_run:
        print("\nDry run - repos to collect:")
        for repo in repos:
            cluster = CLUSTER_MAP.get(repo, "unknown")
            print(f"  - {repo} ({cluster})")
        return 0

    # Check rate limit before starting
    gh = collector.get_github_client()
    remaining, limit = gh.rate_limiting
    print(f"  API rate limit: {remaining}/{limit}")

    if remaining < 500:
        print(f"\n⚠️  Warning: Low rate limit ({remaining}). Consider waiting.")

    # Ensure all repos exist in DB with pending status
    for repo in repos:
        storage.ensure_repo_exists(repo)

    results = {"completed": [], "failed": [], "cached": []}
    start_time = datetime.now()

    for i, repo in enumerate(repos, 1):
        cluster = CLUSTER_MAP.get(repo, "unknown")
        print(f"\n[{i}/{len(repos)}] {repo} ({cluster})")

        # Update status to in_progress
        repo_id = storage.get_repo_id(repo)
        if repo_id:
            storage.update_repo_status(repo_id, "in_progress")

        try:
            result = collector.collect_repo(repo, force_refresh=args.force_refresh)

            # Update repo_id after collection (may have been created)
            repo_id = result.get("repo_id") or storage.get_repo_id(repo)

            if result.get("cached"):
                print(f"  -> Cached ({result.get('age_days', '?')} days old)")
                results["cached"].append(repo)
            else:
                api_calls = result.get("api_stats", {}).get("api_calls_used", "?")
                duration = result.get("api_stats", {}).get("duration_seconds", "?")
                print(f"  -> Collected ({api_calls} API calls, {duration}s)")
                results["completed"].append(repo)

            if repo_id:
                storage.update_repo_status(repo_id, "completed")

        except Exception as e:
            print(f"  -> FAILED: {e}")
            if repo_id:
                storage.update_repo_status(repo_id, "failed", str(e))
            results["failed"].append({"repo": repo, "error": str(e)})

    # Summary
    elapsed = (datetime.now() - start_time).total_seconds()
    print("\n" + "=" * 50)
    print("COLLECTION COMPLETE")
    print(f"  Duration: {elapsed:.1f}s ({elapsed / 60:.1f} min)")
    print(f"  Completed: {len(results['completed'])}")
    print(f"  Cached:    {len(results['cached'])}")
    print(f"  Failed:    {len(results['failed'])}")

    if results["failed"]:
        print("\nFailed repos:")
        for f in results["failed"]:
            print(f"  - {f['repo']}: {f['error']}")

    # Show DB summary
    summary = storage.get_collection_summary()
    print(f"\nDatabase status: {summary}")

    # Final rate limit
    remaining, _ = gh.rate_limiting
    print(f"API rate limit remaining: {remaining}/{limit}")

    return 1 if results["failed"] else 0


if __name__ == "__main__":
    sys.exit(main())
