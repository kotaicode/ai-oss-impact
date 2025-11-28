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
  01_explore_single_repo.ipynb  # Phase 1 single-repo exploration
scripts/         # CLI tools (future phases)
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
```

## Key Concepts

- **Primary breakpoint**: 2022-10 (Copilot GA + ChatGPT launch)
- **Analysis window**: 2020-01 to 2025-10
- **Monthly aggregation**: All metrics stored at month granularity (YYYY-MM)
- **AI keywords**: defined in `src/config.py` - copilot, chatgpt, gpt-4, claude, cursor, etc.

## Data Model

Core tables (Phase 1): `repos`, `commits_monthly`, `prs_monthly`

All monthly tables have `repo_id` FK and `month` (YYYY-MM format).

## Environment

Requires `GITHUB_TOKEN` in `.env.local` file for API access.
