# AI OSS Impact

Measuring observable changes in open source software development patterns before and after widespread AI-assisted coding adoption (Oct 2022 - present).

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
git clone https://github.com/sillyfellow/ai-oss-impact.git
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

### Run Notebooks

```bash
# Single repo exploration
uv run jupyter notebook notebooks/01_explore_single_repo.ipynb

# Cohort overview and validation
uv run jupyter notebook notebooks/02_cohort_overview.ipynb
```

### Project Structure

```
src/
  config.py           # Settings, constants, repo clusters
  models.py           # Pydantic data models
  storage.py          # SQLite operations
  collector.py        # Collection orchestration
  git_collector.py    # Local git operations
  graphql_collector.py # GitHub GraphQL API
  charts.py           # Plotly visualizations

scripts/
  collect_all.py      # Two-sweep collection CLI
  validate_data.py    # Data quality validation

notebooks/
  01_explore_single_repo.ipynb  # Single repo exploration
  02_cohort_overview.ipynb      # Cohort validation

data/            # SQLite database (gitignored)
repos/           # Git clones (gitignored)
output/charts/   # Exported visualizations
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

MIT
