# AI OSS Impact

Measuring observable changes in open source software development patterns before and after widespread AI-assisted coding adoption (Oct 2022 - present).

## Live Resources

- **Interactive Dashboard**: https://ai-oss-impact-study.kotaicode.solutions
- **Dataset (Zenodo)**: https://doi.org/10.5281/zenodo.18185048
- **Paper (Zenodo)**: https://doi.org/10.5281/zenodo.18207663

## Overview

This project collects GitHub data from 21 major open source repositories to analyze trends in:
- Commit velocity and size
- PR throughput and cycle time
- Contributor breadth
- First-time contributor success rates
- AI tool mention frequency

**Key features:**
- Two-sweep collection: fast git cloning + efficient GraphQL API
- Bulletproof checkpointing: resume from exact position on interruption
- ~70% fewer API calls vs REST API (100 items/page with GraphQL)

## Setup

### Prerequisites
- Python 3.13+
- [uv](https://docs.astral.sh/uv/) package manager
- GitHub personal access token
- Git (for cloning repositories)

### Installation

```bash
# Clone repository
git clone https://github.com/kotaicode/ai-oss-impact.git
cd ai-oss-impact

# Install dependencies
uv sync --all-extras

# Install pre-commit hooks
uv run pre-commit install
uv run pre-commit install --hook-type commit-msg

# Create .env.local with your GitHub token
echo "GITHUB_TOKEN=your_token_here" > .env.local
```

## Usage

### Collect Data

```bash
# Two-sweep collection (recommended)
uv run python scripts/collect_all.py --sweep git   # Fast: clone repos, extract commits/releases
uv run python scripts/collect_all.py --sweep api   # Slow: fetch PRs/issues via GraphQL

# Or run both sweeps together
uv run python scripts/collect_all.py --sweep all

# Preview what will be collected
uv run python scripts/collect_all.py --dry-run

# Validate collected data
uv run python scripts/validate_data.py
```

### Run Analysis

```bash
# Generate findings summary (CLI)
uv run python scripts/generate_summary.py

# Interactive statistical analysis notebook
uv run jupyter notebook notebooks/03_statistical_tests.ipynb
```

### Interactive Dashboard

```bash
# Launch Streamlit dashboard
uv run streamlit run dashboard/app.py
# Opens at http://localhost:8501
```

The dashboard provides:
- **Overview** - Cohort-level KPIs, effect size heatmap, top findings
- **Repo Explorer** - Single repo deep-dive with time series and statistical tests
- **Cluster Analysis** - Within/across cluster comparisons
- **Statistical Analysis** - Full statistical exploration with configurable alpha
- **AI Adoption** - AI mention tracking, rankings, correlations
- **Data Model** - ERD diagram, table schemas, metric documentation

Multiple breakpoint presets available (Copilot GA, GPT-4, Claude 3, etc.) with URL persistence for shareable views.

### Run Notebooks

```bash
# Single repo exploration
uv run jupyter notebook notebooks/01_explore_single_repo.ipynb

# Cohort overview and validation
uv run jupyter notebook notebooks/02_cohort_overview.ipynb

# Statistical analysis (pre/post AI era comparison)
uv run jupyter notebook notebooks/03_statistical_tests.ipynb
```

### Project Structure

```
src/
  config.py            # Settings, constants, repo clusters (CLUSTER_MAP)
  models.py            # Pydantic data models
  storage.py           # SQLite operations
  collector.py         # Collection orchestration
  git_collector.py     # Local git operations
  graphql_collector.py # GitHub GraphQL API
  metrics.py           # Statistical analysis functions
  charts.py            # Plotly visualizations
  analytics/           # Dashboard analytics layer
    data_service.py    # Data loading and caching
    repo_analytics.py  # Single-repo analysis
    cohort_analytics.py # Multi-repo aggregations
    comparison.py      # Repo/cluster comparisons
    caching.py         # LRU cache utilities

dashboard/
  app.py               # Streamlit entry point
  pages/               # Dashboard pages
  components/          # Reusable UI components

scripts/
  collect_all.py       # Two-sweep collection CLI
  validate_data.py     # Data quality validation
  generate_summary.py  # Generate findings summary

notebooks/
  01_explore_single_repo.ipynb  # Single repo exploration
  02_cohort_overview.ipynb      # Cohort validation
  03_statistical_tests.ipynb    # Statistical analysis

.streamlit/
  config.toml          # Theme and settings

data/            # SQLite database (gitignored)
repos/           # Git clones (gitignored)
output/
  charts/        # Exported HTML visualizations
  findings_summary.json  # Analysis results
```

## Repository Cohort

21 repositories across 9 clusters:
- **Python Data/ML**: pandas, scikit-learn, numpy
- **Python Web**: django, fastapi, flask
- **JavaScript Frontend**: react, vue, svelte
- **JavaScript Backend**: express, fastify
- **TypeScript Tooling**: typescript, prettier
- **Systems**: rust, go
- **DevOps/Infra**: ansible, terraform
- **AI/ML Native**: pytorch, transformers
- **General Utilities**: requests, lodash

## Adding a New Repository

### Step 1: Add to Cluster Map

Edit `src/config.py` and add to `CLUSTER_MAP`:

```python
CLUSTER_MAP = {
    ...
    "owner/repo": "cluster-name",  # Add your repo
}
```

### Step 2: Collect Data

```bash
# Git sweep (fast: ~1-2 min per repo)
uv run python scripts/collect_all.py --sweep git --repo owner/repo

# API sweep (slower: depends on repo size)
uv run python scripts/collect_all.py --sweep api --repo owner/repo
```

### Step 3: Validate

```bash
uv run python scripts/validate_data.py
```

### Step 4: Re-run Analysis

```bash
# Regenerate findings summary
uv run python scripts/generate_summary.py

# Or run the full notebook for interactive analysis
uv run jupyter notebook notebooks/03_statistical_tests.ipynb
```

### Alternative: One-off Collection

Collect a repo without adding to `CLUSTER_MAP`:

```bash
# Set COLLECT_REPOS in .env.local
echo "COLLECT_REPOS=owner/repo" >> .env.local
uv run python scripts/collect_all.py
```

## Development

```bash
# Run linter
uv run ruff check .

# Run formatter
uv run ruff format .

# Run tests
uv run pytest
```

## License

- **Code:** AGPL-3.0-or-later
- **Data:** CC-BY 4.0
