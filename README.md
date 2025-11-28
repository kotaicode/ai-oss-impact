# AI OSS Impact

Measuring observable changes in open source software development patterns before and after widespread AI-assisted coding adoption (Oct 2022 - present).

## Overview

This project collects GitHub API data from major open source repositories to analyze trends in:
- Commit velocity and size
- PR throughput and cycle time
- Contributor breadth
- First-time contributor success rates
- AI tool mention frequency

## Setup

### Prerequisites
- Python 3.13+
- [uv](https://docs.astral.sh/uv/) package manager
- GitHub personal access token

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
# Run the exploration notebook
uv run jupyter notebook notebooks/01_explore_single_repo.ipynb
```

### Project Structure

```
src/
  config.py      # Settings, constants, repo clusters
  models.py      # Pydantic data models
  storage.py     # SQLite operations
  collector.py   # GitHub API data collection

notebooks/
  01_explore_single_repo.ipynb  # Phase 1 exploration

data/            # SQLite database (gitignored)
output/charts/   # Exported visualizations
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

MIT
