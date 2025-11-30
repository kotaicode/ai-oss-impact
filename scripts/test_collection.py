#!/usr/bin/env python
"""Test script to verify data collection pipeline.

Usage:
    uv run python scripts/test_collection.py [--fresh]

Options:
    --fresh     Delete existing data and collect fresh
"""

import sqlite3
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from src import storage
from src.collector import collect_repo
from src.config import PROJECT_ROOT

DB_PATH = PROJECT_ROOT / "data" / "oss_impact.db"
TEST_REPO = "hukkin/tomli"


def clear_test_data():
    """Remove existing test data."""
    if DB_PATH.exists():
        conn = sqlite3.connect(str(DB_PATH))
        conn.execute(
            "DELETE FROM contributors WHERE repo_id IN (SELECT id FROM repos WHERE full_name = ?)",
            (TEST_REPO,),
        )
        conn.execute(
            "DELETE FROM releases WHERE repo_id IN (SELECT id FROM repos WHERE full_name = ?)",
            (TEST_REPO,),
        )
        conn.execute(
            "DELETE FROM issues_monthly WHERE repo_id IN (SELECT id FROM repos WHERE full_name = ?)",
            (TEST_REPO,),
        )
        conn.execute(
            "DELETE FROM prs_monthly WHERE repo_id IN (SELECT id FROM repos WHERE full_name = ?)",
            (TEST_REPO,),
        )
        conn.execute(
            "DELETE FROM commits_monthly WHERE repo_id IN (SELECT id FROM repos WHERE full_name = ?)",
            (TEST_REPO,),
        )
        conn.execute(
            "DELETE FROM collection_progress WHERE repo_id IN (SELECT id FROM repos WHERE full_name = ?)",
            (TEST_REPO,),
        )
        conn.execute(
            "DELETE FROM repo_clones WHERE repo_id IN (SELECT id FROM repos WHERE full_name = ?)",
            (TEST_REPO,),
        )
        conn.execute("DELETE FROM repos WHERE full_name = ?", (TEST_REPO,))
        conn.commit()
        conn.close()
        print(f"✓ Cleared existing data for {TEST_REPO}")


def run_collection():
    """Run data collection for test repo."""
    print(f"\n{'=' * 60}")
    print(f"Collecting data for {TEST_REPO}...")
    print(f"{'=' * 60}\n")

    result = collect_repo(TEST_REPO, force_refresh=True)

    print(f"\n{'=' * 60}")
    print("COLLECTION RESULTS")
    print(f"{'=' * 60}")
    print(f"Repo:         {result['repo']}")
    print(
        f"Commits:      {result['total_commits']} across {result['commits_months']} months"
    )
    print(f"PRs:          {result['total_prs']} across {result['prs_months']} months")
    print(
        f"Issues:       {result['total_issues']} across {result['issues_months']} months"
    )
    print(f"Releases:     {result['releases_count']}")
    print(f"Contributors: {result['contributors_count']}")
    print(f"\nAPI calls:    {result['api_stats']['api_calls_used']}")
    print(f"Duration:     {result['api_stats']['duration_seconds']:.1f}s")

    return result


def verify_data():
    """Verify data was stored correctly."""
    print(f"\n{'=' * 60}")
    print("DATA VERIFICATION")
    print(f"{'=' * 60}")

    conn = sqlite3.connect(str(DB_PATH))
    errors = []

    # Check repos
    row = conn.execute(
        "SELECT id, full_name, collection_status FROM repos WHERE full_name = ?",
        (TEST_REPO,),
    ).fetchone()
    if row:
        print(f"✓ Repo: {row[1]} (status: {row[2]})")
        repo_id = row[0]
    else:
        errors.append("Repo not found in database")
        print("✗ Repo not found")
        return False

    # Check commits
    row = conn.execute(
        "SELECT COUNT(*), SUM(commit_count), SUM(lines_added) FROM commits_monthly WHERE repo_id = ?",
        (repo_id,),
    ).fetchone()
    if row[0] > 0:
        print(
            f"✓ Commits: {row[1]} commits across {row[0]} months, {row[2]} lines added"
        )
    else:
        errors.append("No commits found")
        print("✗ No commits found")

    # Check PRs
    row = conn.execute(
        "SELECT COUNT(*), SUM(opened_count), SUM(merged_count) FROM prs_monthly WHERE repo_id = ?",
        (repo_id,),
    ).fetchone()
    if row[0] > 0:
        print(f"✓ PRs: {row[1]} opened, {row[2]} merged across {row[0]} months")
    else:
        errors.append("No PRs found")
        print("✗ No PRs found")

    # Check issues
    row = conn.execute(
        "SELECT COUNT(*), SUM(opened_count), SUM(closed_count) FROM issues_monthly WHERE repo_id = ?",
        (repo_id,),
    ).fetchone()
    if row[0] > 0:
        print(f"✓ Issues: {row[1]} opened, {row[2]} closed across {row[0]} months")
    else:
        errors.append("No issues found")
        print("✗ No issues found")

    # Check releases
    row = conn.execute(
        "SELECT COUNT(*), MIN(month), MAX(month) FROM releases WHERE repo_id = ?",
        (repo_id,),
    ).fetchone()
    if row[0] > 0:
        print(f"✓ Releases: {row[0]} releases ({row[1]} to {row[2]})")
    else:
        errors.append("No releases found")
        print("✗ No releases found")

    # Check contributors
    row = conn.execute(
        "SELECT COUNT(*), SUM(total_prs) FROM contributors WHERE repo_id = ?",
        (repo_id,),
    ).fetchone()
    if row[0] > 0:
        print(f"✓ Contributors: {row[0]} unique, {row[1]} total PRs")
    else:
        errors.append("No contributors found")
        print("✗ No contributors found")

    # Check repo clone
    row = conn.execute(
        "SELECT repo_path, default_branch FROM repo_clones WHERE repo_id = ?",
        (repo_id,),
    ).fetchone()
    if row:
        print(f"✓ Repo clone: {row[0]} (branch: {row[1]})")
    else:
        errors.append("Repo clone not tracked")
        print("✗ Repo clone not tracked")

    conn.close()

    # Summary
    print(f"\n{'=' * 60}")
    if errors:
        print(f"FAILED: {len(errors)} error(s)")
        for e in errors:
            print(f"  - {e}")
        return False
    else:
        print("ALL CHECKS PASSED ✓")
        return True


def main():
    fresh = "--fresh" in sys.argv

    storage.init_db()

    if fresh:
        clear_test_data()

    run_collection()
    success = verify_data()

    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
