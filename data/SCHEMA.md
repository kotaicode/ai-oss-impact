# Database Schema

SQLite database schema for the AI OSS Impact Study dataset.

## Tables Overview

| Table | Rows | Description |
|-------|------|-------------|
| repos | 21 | Repository metadata |
| commits_monthly | 1,426 | Monthly commit aggregates |
| prs_monthly | 1,508 | Monthly pull request aggregates |
| issues_monthly | 1,439 | Monthly issue aggregates |
| contributors | 66,894 | Contributor records |
| releases | 8,790 | Release/tag records |
| collection_progress | - | Checkpointing for resumable collection |
| repo_clones | - | Local git clone metadata |

## Table Definitions

### repos

Repository metadata and collection status.

| Column | Type | Description |
|--------|------|-------------|
| id | INTEGER | Primary key |
| full_name | TEXT | Repository full name (e.g., "facebook/react") |
| language | TEXT | Primary programming language |
| cluster | TEXT | Technology cluster classification |
| stars | INTEGER | Star count at collection time |
| created_at | DATETIME | Repository creation date |
| collected_at | DATETIME | Data collection timestamp |
| collection_status | TEXT | Status: pending, git_complete, api_in_progress, completed, failed |
| last_error | TEXT | Last error message if collection failed |
| last_api_collected_at | DATETIME | Timestamp of last successful API sweep |

### commits_monthly

Monthly aggregated commit statistics.

| Column | Type | Description |
|--------|------|-------------|
| id | INTEGER | Primary key |
| repo_id | INTEGER | Foreign key to repos.id |
| month | TEXT | Month in YYYY-MM format |
| commit_count | INTEGER | Total commits in month |
| unique_authors | INTEGER | Distinct commit authors |
| lines_added | INTEGER | Total lines added |
| lines_deleted | INTEGER | Total lines deleted |
| avg_files_changed | REAL | Average files changed per commit |
| ai_mention_count | INTEGER | Commits mentioning AI tools |

### prs_monthly

Monthly aggregated pull request statistics.

| Column | Type | Description |
|--------|------|-------------|
| id | INTEGER | Primary key |
| repo_id | INTEGER | Foreign key to repos.id |
| month | TEXT | Month in YYYY-MM format |
| opened_count | INTEGER | PRs opened in month |
| merged_count | INTEGER | PRs merged in month |
| closed_not_merged_count | INTEGER | PRs closed without merge |
| avg_time_to_merge_days | REAL | Average days to merge |
| first_time_contributor_prs | INTEGER | PRs from first-time contributors |
| first_time_contributor_merged | INTEGER | First-time contributor PRs merged |
| ai_mention_count | INTEGER | PRs mentioning AI tools |

### issues_monthly

Monthly aggregated issue statistics.

| Column | Type | Description |
|--------|------|-------------|
| id | INTEGER | Primary key |
| repo_id | INTEGER | Foreign key to repos.id |
| month | TEXT | Month in YYYY-MM format |
| opened_count | INTEGER | Issues opened in month |
| closed_count | INTEGER | Issues closed in month |
| avg_time_to_close_days | REAL | Average days to close |
| ai_mention_count | INTEGER | Issues mentioning AI tools |

### contributors

Individual contributor records per repository.

| Column | Type | Description |
|--------|------|-------------|
| id | INTEGER | Primary key |
| repo_id | INTEGER | Foreign key to repos.id |
| username | TEXT | GitHub username |
| first_contribution_date | DATETIME | Date of first contribution |
| total_prs | INTEGER | Total PRs by this contributor |
| is_ai_era_joiner | BOOLEAN | True if first contribution after Nov 2022 |

### releases

Repository releases and tags.

| Column | Type | Description |
|--------|------|-------------|
| id | INTEGER | Primary key |
| repo_id | INTEGER | Foreign key to repos.id |
| tag_name | TEXT | Release tag name |
| published_at | DATETIME | Release publication date |
| month | TEXT | Month in YYYY-MM format |

### collection_progress

Checkpointing for resumable API collection.

| Column | Type | Description |
|--------|------|-------------|
| id | INTEGER | Primary key |
| repo_id | INTEGER | Foreign key to repos.id |
| data_type | TEXT | Type: "prs" or "issues" |
| last_completed_month | TEXT | Last fully processed month |
| items_processed | INTEGER | Total items processed |
| state_json | TEXT | Serialized collection state |
| cursor | TEXT | GraphQL pagination cursor |
| updated_at | DATETIME | Last checkpoint timestamp |

### repo_clones

Local git clone metadata.

| Column | Type | Description |
|--------|------|-------------|
| repo_id | INTEGER | Primary key, foreign key to repos.id |
| repo_path | TEXT | Local filesystem path |
| cloned_at | DATETIME | Initial clone timestamp |
| updated_at | DATETIME | Last git pull timestamp |
| default_branch | TEXT | Default branch name |

## Indexes

| Index | Table | Columns |
|-------|-------|---------|
| idx_repos_collection_status | repos | collection_status |
| idx_repos_cluster | repos | cluster |
| idx_repos_status_cluster | repos | collection_status, cluster |
| idx_commits_monthly_repo | commits_monthly | repo_id |
| idx_commits_monthly_month | commits_monthly | month |
| idx_prs_monthly_repo | prs_monthly | repo_id |
| idx_prs_monthly_month | prs_monthly | month |
| idx_issues_monthly_repo | issues_monthly | repo_id |
| idx_issues_monthly_month | issues_monthly | month |
| idx_contributors_repo | contributors | repo_id |
| idx_releases_repo | releases | repo_id |
| idx_releases_repo_published | releases | repo_id, published_at |
| idx_collection_progress_repo | collection_progress | repo_id |

## AI Mention Keywords

The ai_mention_count fields track occurrences of these keywords in commit messages, PR titles/descriptions, and issue text:

```
copilot, chatgpt, gpt-4, gpt-3.5, gpt4, gpt3, claude, cursor, codewhisperer, tabnine, ai-generated, ai-assisted
```

## Technology Clusters

| Cluster | Repositories |
|---------|--------------|
| ai-ml-native | pytorch/pytorch, huggingface/transformers |
| devops-infra | ansible/ansible, hashicorp/terraform |
| general-utils | lodash/lodash, psf/requests |
| js-backend | expressjs/express, fastify/fastify |
| js-frontend | facebook/react, vuejs/core, sveltejs/svelte |
| python-data-ml | numpy/numpy, pandas-dev/pandas, scikit-learn/scikit-learn |
| python-web | django/django, fastapi/fastapi, pallets/flask |
| systems | golang/go, rust-lang/rust |
| ts-tooling | microsoft/typescript, prettier/prettier |
