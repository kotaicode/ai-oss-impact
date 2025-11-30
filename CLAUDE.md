# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Python data analysis project measuring observable changes in open source development patterns before/after AI-assisted coding adoption (Oct 2022). Collects GitHub API data from 20-25 major repositories, stores in SQLite, and produces interactive Plotly visualizations.

## Tech Stack

- Python 3.13 (managed via uv)
- PyGithub for GitHub API access
- pydantic/pydantic-settings for data validation and config
- SQLite for storage
- pandas for data manipulation
- Plotly/matplotlib for charts
- Jupyter notebooks for analysis
- ruff for linting/formatting
- pre-commit + commitizen for code quality

## Project Structure

```
src/
  config.py      # Settings (pydantic-settings), constants, repo clusters
  models.py      # Pydantic data models (RepoInfo, CommitsMonthly, PRsMonthly)
  storage.py     # SQLite operations (init, upsert, query)
  collector.py   # GitHub API collection with rate limit handling
notebooks/
  01_explore_single_repo.ipynb  # Phase 2 single-repo exploration
  02_cohort_overview.ipynb      # Phase 3 cohort validation
scripts/
  collect_all.py  # Cohort collection CLI
data/            # SQLite database (gitignored)
output/charts/   # Exported visualizations
```

## Commands

```bash
# Setup
uv sync --all-extras
uv run pre-commit install
uv run pre-commit install --hook-type commit-msg

# Run notebook
uv run jupyter notebook notebooks/01_explore_single_repo.ipynb

# Lint/format
uv run ruff check .
uv run ruff format .

# Run tests
uv run pytest

# Cohort collection
uv run python scripts/collect_all.py --dry-run    # Preview repos
uv run python scripts/collect_all.py              # Collect all
uv run python scripts/collect_all.py --force-refresh  # Re-fetch all
```

## Key Concepts

- **Primary breakpoint**: 2022-10 (Copilot GA + ChatGPT launch)
- **Analysis window**: 2020-01 to 2025-10
- **Monthly aggregation**: All metrics stored at month granularity (YYYY-MM)
- **AI keywords**: defined in `src/config.py` - copilot, chatgpt, gpt-4, claude, cursor, etc.

## Data Model

Core tables: `repos`, `commits_monthly`, `prs_monthly`, `issues_monthly`, `releases`, `contributors`

All monthly tables have `repo_id` FK and `month` (YYYY-MM format).

The `repos` table tracks collection status:
- `collection_status`: pending | in_progress | completed | failed
- `last_error`: Error message for failed collections

## Environment

Requires `GITHUB_TOKEN` in `.env.local` file for API access.

Optional overrides in `.env.local`:
- `TEST_REPO` - Override default test repo (e.g., `hukkin/tomli`)
- `DATE_RANGE_START` - Override start date (e.g., `2022-01`)
- `DATE_RANGE_END` - Override end date (e.g., `2024-06`)
- `COLLECT_REPOS` - Comma-separated list of repos for cohort collection (e.g., `hukkin/tomli,psf/requests`). If not set, uses all repos in `CLUSTER_MAP`.

## GitHub API Usage

### Rate Limits
- Authenticated: 5,000 requests/hour
- Rate limit tracked via `gh.rate_limiting` tuple

### API Calls per Data Type

| Data Type | API Calls | Notes |
|-----------|-----------|-------|
| Repo metadata | 1 | Single call |
| Commits | N + N/30 | N stats calls + pagination |
| PRs | N/30 | Pagination only (scans ALL for first-timer tracking) |
| Issues | N/30 | Pagination only |
| Releases | 1-2 | Usually < 100 releases |
| Contributors | 0 | Reuses PR scan data |

### Estimates per Repository Size

| Size | Commits | PRs | Issues | Est. API Calls | Est. Time |
|------|---------|-----|--------|----------------|-----------|
| Small | 500 | 200 | 100 | ~600 | ~7 min |
| Medium | 2,000 | 500 | 300 | ~2,100 | ~25 min |
| Large | 10,000 | 2,000 | 1,000 | ~10,200 | ~2 hrs |

### Full Cohort (22 repos)
- Conservative estimate: 50,000-100,000 API calls
- At 5,000/hour limit: **10-20 hours total collection time**

### Caching
- Data cached in SQLite with `collected_at` timestamp
- Default `max_age_days=7` - data younger than 7 days served from cache
- Delta fetch: Only fetches data from `latest_month` onwards
- `force_refresh=True` bypasses cache entirely

### Monitoring
```python
from src.collector import collect_repo

result = collect_repo("owner/repo")
print(result["api_stats"])
# {
#   "api_calls_used": 1234,
#   "duration_seconds": 180.5,
#   "calls_per_minute": 41.0,
#   "commits_processed": 500,
#   "prs_processed": 200,
#   "issues_processed": 100,
#   "releases_processed": 25,
#   "rate_limit_remaining": 3766
# }
```
