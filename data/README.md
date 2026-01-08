# AI OSS Impact Study Dataset

Dataset for the research paper: "Observable Changes in Open Source Development Patterns Before and After AI Coding Tools: A Multi-Repository Study"

## Overview

This dataset contains monthly development metrics from 21 major open source repositories, collected to study changes in development patterns before and after the widespread adoption of AI coding tools (October 2022 breakpoint).

## Data Coverage

- Time Period: January 2020 - December 2025 (72 months)
- Repositories: 21 major open source projects
- Technology Clusters: 9 categories
- Primary Breakpoint: October 2022 (GitHub Copilot GA + ChatGPT launch)

## Key Findings

- Issue resolution time decreased 63% (154 days pre -> 57 days post)
- PR merge time decreased 45% (33 days pre -> 18 days post)
- 9,200+ AI tool mentions detected across commits, PRs, and issues
- Commit volume remained stable across the breakpoint
- 19 of 21 repositories showed increased AI tool mentions post-breakpoint

## Repository Cohort

AI/ML Native: pytorch/pytorch, huggingface/transformers
DevOps/Infra: ansible/ansible, hashicorp/terraform
General Utils: lodash/lodash, psf/requests
JS Backend: expressjs/express, fastify/fastify
JS Frontend: facebook/react, vuejs/core, sveltejs/svelte
Python Data/ML: numpy/numpy, pandas-dev/pandas, scikit-learn/scikit-learn
Python Web: django/django, fastapi/fastapi, pallets/flask
Systems: golang/go, rust-lang/rust
TS Tooling: microsoft/typescript, prettier/prettier

## Files

- oss_impact.db: SQLite database with all collected metrics
- SCHEMA.md: Detailed database schema documentation
- README.md: This file

## Database Contents

- repos (21 records): Repository metadata
- commits_monthly (1,420 records): Monthly commit aggregates
- prs_monthly (1,466 records): Monthly pull request aggregates
- issues_monthly (1,399 records): Monthly issue aggregates
- contributors (66,820 records): Individual contributor records
- releases (8,790 records): Release/tag records

## Metrics Collected

Velocity Metrics:
- Commit count
- Unique authors
- Lines added/deleted
- Files changed

Efficiency Metrics:
- PR merge time (days)
- Issue close time (days)
- PRs opened/merged/closed
- Issues opened/closed

AI Adoption Metrics:
- AI keyword mentions in commits, PRs, issues
- First-time contributors (pre/post breakpoint)

## Data Collection Methodology

1. Git-based collection: Commits and releases extracted from local repository clones
2. GraphQL API: Pull requests and issues collected via GitHub GraphQL API
3. Monthly aggregation: All metrics aggregated at YYYY-MM granularity
4. AI keyword tracking: Mentions of copilot, chatgpt, gpt-4, claude, cursor, etc.

## Related Resources

- Paper: [arXiv link pending]
- Interactive Dashboard: https://ai-oss-impact-study.kotaicode.solutions
- Source Code: https://github.com/kotaicode/ai-oss-impact

## Citation

If you use this dataset, please cite:

@misc{sadanandan2026aioss,
  author = {Sadanandan, Sandeep},
  title = {Observable Changes in Open Source Development Patterns Before and After AI Coding Tools: A Multi-Repository Study},
  year = {2026},
  publisher = {Zenodo},
  doi = {10.5281/zenodo.18185048}
}

## License

This dataset is released under the CC BY 4.0 license.
https://creativecommons.org/licenses/by/4.0/

## Contact

Dr. Sandeep Sadanandan
KotaiCode GmbH
sandeep@kotaicode.com
