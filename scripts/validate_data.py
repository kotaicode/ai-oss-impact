#!/usr/bin/env python
"""Validate collected data quality.

Usage:
    uv run python scripts/validate_data.py [--verbose]

Checks:
    1. Collection status summary
    2. Missing repos (expected vs collected)
    3. Monthly data gaps (missing months in date range)
    4. Cluster coverage
    5. Outlier detection (unusually low/high values)
    6. Date range coverage

Exit codes:
    0: All validations pass
    1: Warnings (data collected but quality issues)
    2: Errors (missing data, incomplete collection)
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime
from functools import partial
from pathlib import Path

# Add src to path before importing project modules
sys.path.insert(0, str(Path(__file__).parent.parent))

from src import storage  # noqa: E402
from src.config import CLUSTER_MAP, DATE_RANGE  # noqa: E402

# Force unbuffered output
print = partial(print, flush=True)


def generate_month_range(start: str, end: str) -> list[str]:
    """Generate list of YYYY-MM strings between start and end (inclusive)."""
    months = []
    year, month = map(int, start.split("-"))
    end_year, end_month = map(int, end.split("-"))

    while (year, month) <= (end_year, end_month):
        months.append(f"{year:04d}-{month:02d}")
        month += 1
        if month > 12:
            month = 1
            year += 1

    return months


def check_collection_status() -> tuple[bool, dict]:
    """Check repos by collection status.

    Returns:
        Tuple of (has_completed_repos, status_counts)
    """
    summary = storage.get_collection_summary()
    completed = summary.get("completed", 0)
    return completed > 0, summary


def check_missing_repos() -> tuple[bool, list[str]]:
    """Find repos in CLUSTER_MAP but not collected (or not completed).

    Returns:
        Tuple of (all_collected, missing_repos_list)
    """
    repos_df = storage.get_all_repos_df()
    collected_repos = (
        set(repos_df["full_name"].tolist()) if len(repos_df) > 0 else set()
    )
    expected_repos = set(CLUSTER_MAP.keys())

    missing = expected_repos - collected_repos
    return len(missing) == 0, sorted(missing)


def check_incomplete_repos() -> tuple[bool, list[dict]]:
    """Find repos that are not in 'completed' status.

    Returns:
        Tuple of (all_complete, incomplete_repos_list)
    """
    repos_df = storage.get_all_repos_df()
    if len(repos_df) == 0:
        return False, []

    incomplete = []
    for _, repo in repos_df.iterrows():
        status = repo.get("collection_status", "unknown")
        if status != "completed":
            incomplete.append(
                {
                    "repo": repo["full_name"],
                    "status": status,
                    "error": repo.get("last_error"),
                }
            )

    return len(incomplete) == 0, incomplete


def check_monthly_gaps(repo_id: int, repo_name: str) -> list[str]:
    """Find missing months in date range for a repo.

    Returns:
        List of missing month strings (YYYY-MM)
    """
    status = storage.get_collection_status(repo_id)
    commits_info = status["commits_monthly"]

    if commits_info["count"] == 0:
        return ["NO DATA"]

    min_month = commits_info["min_month"]
    max_month = commits_info["max_month"]

    # Get actual months in commits_monthly
    commits_df = storage.get_commits_df(repo_id)
    actual_months = set(commits_df["month"].tolist())

    # Expected months between min and max
    expected_months = set(generate_month_range(min_month, max_month))

    missing = expected_months - actual_months
    return sorted(missing)


def check_cluster_coverage() -> tuple[bool, dict]:
    """Verify all clusters have at least 1 completed repo.

    Returns:
        Tuple of (all_clusters_covered, coverage_dict)
    """
    repos_df = storage.get_all_repos_df()
    if len(repos_df) == 0:
        return False, {}

    # Filter to completed repos
    completed = repos_df[repos_df["collection_status"] == "completed"]

    # Count by cluster
    expected_clusters = set(CLUSTER_MAP.values())
    actual_clusters = (
        set(completed["cluster"].tolist()) if len(completed) > 0 else set()
    )

    coverage = {}
    for cluster in sorted(expected_clusters):
        count = (
            len(completed[completed["cluster"] == cluster]) if len(completed) > 0 else 0
        )
        coverage[cluster] = count

    missing_clusters = expected_clusters - actual_clusters
    return len(missing_clusters) == 0, coverage


def check_date_range_coverage() -> tuple[bool, dict]:
    """Check if data covers expected date range (2020-01 to 2025-10).

    Returns:
        Tuple of (covers_range, range_info)
    """
    repos_df = storage.get_all_repos_df()
    if len(repos_df) == 0:
        return False, {}

    global_min = None
    global_max = None

    for _, repo in repos_df.iterrows():
        if repo.get("collection_status") != "completed":
            continue

        status = storage.get_collection_status(int(repo["id"]))  # type: ignore[arg-type]
        commits_info = status["commits_monthly"]

        if commits_info["min_month"]:
            if global_min is None or commits_info["min_month"] < global_min:
                global_min = commits_info["min_month"]
        if commits_info["max_month"]:
            if global_max is None or commits_info["max_month"] > global_max:
                global_max = commits_info["max_month"]

    expected_start, expected_end = DATE_RANGE
    covers_start = global_min is not None and global_min <= expected_start
    covers_end = global_max is not None and global_max >= expected_end

    return covers_start and covers_end, {
        "expected_start": expected_start,
        "expected_end": expected_end,
        "actual_start": global_min,
        "actual_end": global_max,
        "covers_start": covers_start,
        "covers_end": covers_end,
    }


def check_outliers(verbose: bool = False) -> list[dict]:
    """Find repos with unusually low data counts (potential collection issues).

    Returns:
        List of outlier warnings
    """
    repos_df = storage.get_all_repos_df()
    if len(repos_df) == 0:
        return []

    warnings = []
    for _, repo in repos_df.iterrows():
        if repo.get("collection_status") != "completed":
            continue

        status = storage.get_collection_status(int(repo["id"]))  # type: ignore[arg-type]

        # Check for suspiciously low counts
        commits_count = status["commits_monthly"]["count"]
        prs_count = status["prs_monthly"]["count"]
        issues_count = status["issues_monthly"]["count"]

        # Less than 12 months of data is suspicious for active repos
        if commits_count < 12:
            warnings.append(
                {
                    "repo": repo["full_name"],
                    "issue": f"Only {commits_count} months of commit data",
                }
            )

        # Zero PRs or issues might indicate collection issue
        if prs_count == 0:
            warnings.append(
                {
                    "repo": repo["full_name"],
                    "issue": "No PR data collected",
                }
            )

        if issues_count == 0:
            warnings.append(
                {
                    "repo": repo["full_name"],
                    "issue": "No issue data collected",
                }
            )

    return warnings


def main() -> int:
    """Run all validations and return exit code."""
    parser = argparse.ArgumentParser(description="Validate collected data quality")
    parser.add_argument(
        "--verbose", "-v", action="store_true", help="Show detailed output"
    )
    args = parser.parse_args()

    storage.init_db()

    print(f"[{datetime.now():%H:%M:%S}] Data Validation")
    print(f"  Database: {storage.get_db_path()}")
    print(f"  Expected repos: {len(CLUSTER_MAP)}")
    print(f"  Date range: {DATE_RANGE[0]} to {DATE_RANGE[1]}")
    print()

    has_errors = False
    has_warnings = False

    # 1. Collection Status
    print("=" * 50)
    print("1. COLLECTION STATUS")
    print("=" * 50)
    ok, status_counts = check_collection_status()
    for status, count in sorted(status_counts.items()):
        marker = "✓" if status == "completed" and count > 0 else " "
        print(f"  {marker} {status}: {count}")

    if not ok:
        print("\n  ⚠️  No completed repos!")
        has_errors = True
    print()

    # 2. Missing Repos
    print("=" * 50)
    print("2. MISSING REPOS")
    print("=" * 50)
    ok, missing = check_missing_repos()
    if ok:
        print("  ✓ All expected repos are in database")
    else:
        print(f"  ⚠️  {len(missing)} repos not in database:")
        for repo in missing:
            print(f"      - {repo}")
        has_errors = True
    print()

    # 3. Incomplete Repos
    print("=" * 50)
    print("3. INCOMPLETE REPOS")
    print("=" * 50)
    ok, incomplete = check_incomplete_repos()
    if ok:
        print("  ✓ All repos completed successfully")
    else:
        print(f"  ⚠️  {len(incomplete)} repos not completed:")
        for repo in incomplete:
            error_msg = f" ({repo['error'][:50]}...)" if repo.get("error") else ""
            print(f"      - {repo['repo']}: {repo['status']}{error_msg}")
        has_warnings = True
    print()

    # 4. Cluster Coverage
    print("=" * 50)
    print("4. CLUSTER COVERAGE")
    print("=" * 50)
    ok, coverage = check_cluster_coverage()
    for cluster, count in sorted(coverage.items()):
        marker = "✓" if count > 0 else "✗"
        print(f"  {marker} {cluster}: {count} repos")

    if not ok:
        print("\n  ⚠️  Some clusters have no completed repos!")
        has_warnings = True
    print()

    # 5. Date Range Coverage
    print("=" * 50)
    print("5. DATE RANGE COVERAGE")
    print("=" * 50)
    ok, range_info = check_date_range_coverage()
    if range_info:
        start_marker = "✓" if range_info["covers_start"] else "✗"
        end_marker = "✓" if range_info["covers_end"] else "✗"
        print(
            f"  Expected: {range_info['expected_start']} to {range_info['expected_end']}"
        )
        print(f"  Actual:   {range_info['actual_start']} to {range_info['actual_end']}")
        print(f"  {start_marker} Covers start: {range_info['covers_start']}")
        print(f"  {end_marker} Covers end: {range_info['covers_end']}")

        if not ok:
            has_warnings = True
    else:
        print("  ✗ No data to check")
        has_errors = True
    print()

    # 6. Monthly Gaps (only in verbose mode)
    if args.verbose:
        print("=" * 50)
        print("6. MONTHLY GAPS (per repo)")
        print("=" * 50)
        repos_df = storage.get_all_repos_df()
        for _, repo in repos_df.iterrows():
            if repo.get("collection_status") != "completed":
                continue
            gaps = check_monthly_gaps(int(repo["id"]), str(repo["full_name"]))  # type: ignore[arg-type]
            if gaps:
                print(f"  ⚠️  {repo['full_name']}: {len(gaps)} gaps")
                if args.verbose:
                    for gap in gaps[:5]:
                        print(f"      - {gap}")
                    if len(gaps) > 5:
                        print(f"      ... and {len(gaps) - 5} more")
                has_warnings = True
            else:
                print(f"  ✓ {repo['full_name']}: no gaps")
        print()

    # 7. Outliers
    print("=" * 50)
    print("7. DATA QUALITY WARNINGS")
    print("=" * 50)
    outliers = check_outliers(args.verbose)
    if outliers:
        print(f"  ⚠️  {len(outliers)} potential issues:")
        for warning in outliers:
            print(f"      - {warning['repo']}: {warning['issue']}")
        has_warnings = True
    else:
        print("  ✓ No obvious data quality issues")
    print()

    # Summary
    print("=" * 50)
    print("SUMMARY")
    print("=" * 50)
    if has_errors:
        print("  ✗ ERRORS: Critical issues found (missing data)")
        return 2
    elif has_warnings:
        print("  ⚠️  WARNINGS: Minor issues found (data quality)")
        return 1
    else:
        print("  ✓ PASS: All validations passed")
        return 0


if __name__ == "__main__":
    sys.exit(main())
