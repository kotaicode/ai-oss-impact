#!/usr/bin/env python
"""Generate placeholder values for paper.tex from dashboard analytics.

Usage:
    uv run python scripts/generate_paper_values.py
    uv run python scripts/generate_paper_values.py --breakpoint 2023-03
    uv run python scripts/generate_paper_values.py --output csv
    uv run python scripts/generate_paper_values.py --output latex
"""

import argparse
import sys
from collections import OrderedDict
from datetime import datetime

import pandas as pd

from src.analytics import (
    get_pre_post_delta,
    get_significant_findings,
    load_cohort_data,
)
from src.analytics.cohort_analytics import (
    get_ai_adoption_summary,
    get_cohort_effect_sizes,
    get_effect_size_matrix,
)
from src.analytics.repo_analytics import analyze_repo, get_correlation_with_ai
from src.config import DATE_RANGE, PRIMARY_BREAKPOINT


def get_repo_by_name(cohort_data: dict, name: str):
    """Find repo data by partial name match."""
    for repo_data in cohort_data.values():
        if name.lower() in repo_data.full_name.lower():
            return repo_data
    return None


def generate_values(breakpoint: str) -> OrderedDict:
    """Generate all placeholder values for the paper.

    Args:
        breakpoint: YYYY-MM format breakpoint date

    Returns:
        OrderedDict mapping placeholder name to value
    """
    print(f"Loading cohort data (breakpoint: {breakpoint})...", file=sys.stderr)
    cohort_data = load_cohort_data()

    if not cohort_data:
        print("ERROR: No cohort data available", file=sys.stderr)
        return OrderedDict()

    num_repos = len(cohort_data)
    print(f"Loaded {num_repos} repositories", file=sys.stderr)

    values = OrderedDict()

    # ==========================================================================
    # ABSTRACT & RESULTS INTRO (items 1-7)
    # ==========================================================================
    print("Calculating effect sizes and significant findings...", file=sys.stderr)

    effect_summary = get_cohort_effect_sizes(cohort_data, breakpoint)
    findings = get_significant_findings(cohort_data, alpha=0.05, breakpoint=breakpoint)

    # Count metrics (excluding repo_id, repo_name from effect matrix)
    effect_matrix = get_effect_size_matrix(cohort_data, breakpoint)
    metrics_list = [
        c for c in effect_matrix.columns if c not in ["repo_id", "repo_name"]
    ]
    num_metrics = len(metrics_list)

    # 1. Total statistical tests
    total_tests = num_metrics * num_repos
    values["1. Total statistical tests"] = total_tests

    # 2. Significant changes count
    sig_count = len(findings)
    values["2. Significant changes count"] = sig_count

    # 3. Mean effect for issue_close_time
    issue_close_effect = effect_summary.get("issue_close_time", {}).get(
        "mean_effect", "N/A"
    )
    values["3. Issue close time mean effect (d)"] = issue_close_effect

    # 4. Repos with increased AI mentions (calculated below with AI adoption)

    # 5-6. Repeated (same as 1-2)
    values["5. Total tests (repeated)"] = total_tests
    values["6. Significant count (repeated)"] = sig_count

    # 7. Percentage significant
    pct_sig = round(sig_count / total_tests * 100, 1) if total_tests > 0 else 0
    values["7. Percentage significant"] = f"{pct_sig}%"

    # ==========================================================================
    # VELOCITY TABLE (items 8-15)
    # ==========================================================================
    print("Extracting velocity metrics...", file=sys.stderr)

    velocity_pairs = [
        ("commits", 8, 9),
        ("unique_authors", 10, 11),
        ("lines_added", 12, 13),
        ("lines_deleted", 14, 15),
    ]

    for metric, idx_effect, idx_sig in velocity_pairs:
        metric_data = effect_summary.get(metric, {})
        mean_effect = metric_data.get("mean_effect", "N/A")

        if not findings.empty and "metric" in findings.columns:
            metric_findings = findings[findings["metric"] == metric]
            sig_for_metric = len(metric_findings)
        else:
            sig_for_metric = 0

        values[f"{idx_effect}. {metric} mean effect"] = mean_effect
        values[f"{idx_sig}. {metric} significant"] = f"{sig_for_metric}/{num_repos}"

    # ==========================================================================
    # EFFICIENCY TABLE (items 16-23)
    # ==========================================================================
    print("Extracting efficiency metrics...", file=sys.stderr)

    efficiency_pairs = [
        ("issue_close_time", 16, 17),
        ("pr_merge_time", 18, 19),
        ("issues_closed", 20, 21),
        ("prs_merged", 22, 23),
    ]

    for metric, idx_effect, idx_sig in efficiency_pairs:
        metric_data = effect_summary.get(metric, {})
        mean_effect = metric_data.get("mean_effect", "N/A")

        if not findings.empty and "metric" in findings.columns:
            metric_findings = findings[findings["metric"] == metric]
            sig_for_metric = len(metric_findings)
        else:
            sig_for_metric = 0

        values[f"{idx_effect}. {metric} mean effect"] = mean_effect
        values[f"{idx_sig}. {metric} significant"] = f"{sig_for_metric}/{num_repos}"

    # ==========================================================================
    # INDIVIDUAL REPO CHANGES (items 24-28)
    # ==========================================================================
    print("Calculating individual repo changes...", file=sys.stderr)

    individual_repos = [
        ("TypeScript", 24, 25),
        ("Rust", 26, None),
        ("pandas", 27, None),
        ("react", 28, None),
    ]

    for repo_name, idx_pct, idx_days in individual_repos:
        repo_data = get_repo_by_name(cohort_data, repo_name)
        if repo_data:
            delta = get_pre_post_delta(repo_data, "issue_close_time", breakpoint)
            if delta.pct_change is not None:
                values[f"{idx_pct}. {repo_name} issue_close_time % change"] = (
                    f"{delta.pct_change:+.1f}%"
                )
            else:
                values[f"{idx_pct}. {repo_name} issue_close_time % change"] = "N/A"

            if idx_days:
                values[f"{idx_days}. {repo_name} pre mean (days)"] = (
                    f"{delta.pre_mean:.1f}" if delta.pre_mean else "N/A"
                )
                values[f"{idx_days}. {repo_name} post mean (days)"] = (
                    f"{delta.post_mean:.1f}" if delta.post_mean else "N/A"
                )
        else:
            values[f"{idx_pct}. {repo_name} issue_close_time % change"] = "NOT FOUND"

    # ==========================================================================
    # CLUSTER VARIATIONS (item 29)
    # ==========================================================================
    print("Calculating cluster variations...", file=sys.stderr)

    # Find AI/ML Native repos (PyTorch, Transformers)
    aiml_effect_sizes = []
    for repo_data in cohort_data.values():
        if repo_data.cluster == "ai-ml-native":
            analysis = analyze_repo(repo_data, breakpoint)
            if "unique_authors" in analysis:
                effect = analysis["unique_authors"].effect_size
                if effect is not None:
                    aiml_effect_sizes.append(effect)

    if aiml_effect_sizes:
        aiml_mean_effect = sum(aiml_effect_sizes) / len(aiml_effect_sizes)
        values["29. AI/ML Native unique_authors effect"] = f"{aiml_mean_effect:+.2f}"
    else:
        values["29. AI/ML Native unique_authors effect"] = "N/A"

    # ==========================================================================
    # AI ADOPTION (items 30-33, and item 4)
    # ==========================================================================
    print("Calculating AI adoption stats...", file=sys.stderr)

    adoption_df = get_ai_adoption_summary(cohort_data, breakpoint)

    if not adoption_df.empty:
        # 30. Total AI mentions
        total_mentions = adoption_df["total_ai_mentions"].sum()
        values["30. Total AI mentions"] = f"{int(total_mentions):,}"

        # 31 & 4. Repos with increased mentions
        repos_increased = (adoption_df["ai_rate_change"] > 0).sum()
        values["4. Repos with AI increase"] = f"{repos_increased}/{num_repos}"
        values["31. Repos with AI increase (repeated)"] = (
            f"{repos_increased}/{num_repos}"
        )

        # 32. Percentage with increase
        pct_increase = round(repos_increased / num_repos * 100, 1)
        values["32. Percentage with AI increase"] = f"{pct_increase}%"

        # 33. Mean increase in mention rate
        avg_rate_change = adoption_df["ai_rate_change"].mean()
        values["33. Avg AI rate change"] = f"{avg_rate_change:+.3f}%"
    else:
        values["4. Repos with AI increase"] = "N/A"
        values["30. Total AI mentions"] = "N/A"
        values["31. Repos with AI increase (repeated)"] = "N/A"
        values["32. Percentage with AI increase"] = "N/A"
        values["33. Avg AI rate change"] = "N/A"

    # ==========================================================================
    # CORRELATIONS (items 34-37)
    # ==========================================================================
    print("Calculating correlations...", file=sys.stderr)

    # Collect correlations from all repos
    all_corrs = []
    for repo_data in cohort_data.values():
        corr = get_correlation_with_ai(repo_data)
        if corr:
            for metric, data in corr.items():
                all_corrs.append(
                    {
                        "repo": repo_data.full_name,
                        "metric": metric,
                        "correlation": data["correlation"],
                    }
                )

    if all_corrs:
        corr_df = pd.DataFrame(all_corrs)
        avg_corr = corr_df.groupby("metric")["correlation"].mean()

        corr_metrics = [
            ("issue_close_time", 34),
            ("pr_merge_time", 35),
            ("commit_count", 36),
            ("unique_authors", 37),
        ]

        for metric, idx in corr_metrics:
            if metric in avg_corr.index:
                r_val = avg_corr[metric]
                values[f"{idx}. {metric} correlation (r)"] = f"{r_val:+.3f}"
            else:
                values[f"{idx}. {metric} correlation (r)"] = "N/A"
    else:
        for metric, idx in [
            ("issue_close_time", 34),
            ("pr_merge_time", 35),
            ("commit_count", 36),
            ("unique_authors", 37),
        ]:
            values[f"{idx}. {metric} correlation (r)"] = "N/A"

    # ==========================================================================
    # CONCLUSION (items 38-39) - repeated values
    # ==========================================================================
    values["38. Mean effect (repeated)"] = values.get(
        "3. Issue close time mean effect (d)", "N/A"
    )
    values["39. AI increase (repeated)"] = values.get(
        "4. Repos with AI increase", "N/A"
    )

    # ==========================================================================
    # ZENODO DOI (item 40)
    # ==========================================================================
    values["40. Zenodo DOI"] = "[Upload to Zenodo first]"

    return values


def output_markdown_table(values: OrderedDict) -> str:
    """Format values as a markdown table."""
    lines = [
        "| # | Placeholder | Value |",
        "|---|-------------|-------|",
    ]
    for name, value in values.items():
        # Extract number from name like "1. Total statistical tests"
        parts = name.split(". ", 1)
        if len(parts) == 2:
            num, desc = parts
        else:
            num, desc = "", name
        lines.append(f"| {num} | {desc} | {value} |")

    return "\n".join(lines)


def output_csv(values: OrderedDict) -> str:
    """Format values as CSV."""
    lines = ["number,placeholder,value"]
    for name, value in values.items():
        parts = name.split(". ", 1)
        if len(parts) == 2:
            num, desc = parts
        else:
            num, desc = "", name
        # Escape commas in value
        value_str = str(value).replace('"', '""')
        lines.append(f'{num},"{desc}","{value_str}"')

    return "\n".join(lines)


def _format_breakpoint_readable(breakpoint: str) -> str:
    """Convert YYYY-MM to readable format like 'October 2022'."""
    try:
        dt = datetime.strptime(breakpoint, "%Y-%m")
        return dt.strftime("%B %Y")
    except ValueError:
        return breakpoint


def _get_pre_breakpoint_end(breakpoint: str) -> str:
    """Get the month before breakpoint in readable format."""
    try:
        dt = datetime.strptime(breakpoint, "%Y-%m")
        # Go back one month
        if dt.month == 1:
            prev_dt = dt.replace(year=dt.year - 1, month=12)
        else:
            prev_dt = dt.replace(month=dt.month - 1)
        return prev_dt.strftime("%B %Y")
    except ValueError:
        return breakpoint


def _count_months(start: str, end: str) -> int:
    """Count months between two YYYY-MM dates (inclusive)."""
    try:
        start_dt = datetime.strptime(start, "%Y-%m")
        end_dt = datetime.strptime(end, "%Y-%m")
        return (end_dt.year - start_dt.year) * 12 + (end_dt.month - start_dt.month) + 1
    except ValueError:
        return 0


def _escape_latex(value: str) -> str:
    """Escape special LaTeX characters in values."""
    # Handle percentage signs
    value = str(value).replace("%", "\\%")
    return value


def _format_effect(value) -> str:
    """Format effect size with sign."""
    if value == "N/A" or value is None:
        return "N/A"
    try:
        v = float(value)
        return f"{v:+.2f}"
    except (ValueError, TypeError):
        return str(value)


def output_latex(values: OrderedDict, breakpoint: str) -> str:
    """Format values as LaTeX command definitions.

    Args:
        values: OrderedDict of placeholder values
        breakpoint: YYYY-MM format breakpoint date

    Returns:
        LaTeX newcommand definitions for paper.tex preamble
    """
    # Calculate period info
    data_start = DATE_RANGE[0]
    data_end = DATE_RANGE[1]
    pre_end = _get_pre_breakpoint_end(breakpoint)

    # Calculate month before breakpoint in YYYY-MM format
    try:
        bp_dt = datetime.strptime(breakpoint, "%Y-%m")
        if bp_dt.month == 1:
            pre_end_yyyymm = f"{bp_dt.year - 1}-12"
        else:
            pre_end_yyyymm = f"{bp_dt.year}-{bp_dt.month - 1:02d}"
    except ValueError:
        pre_end_yyyymm = breakpoint

    pre_months = _count_months(data_start, pre_end_yyyymm)
    post_months = _count_months(breakpoint, data_end)

    # Format data range endpoints
    data_start_readable = _format_breakpoint_readable(data_start)
    data_end_readable = _format_breakpoint_readable(data_end)

    lines = [
        "% =============================================================================",
        "% STUDY PARAMETERS - Generated from scripts/generate_paper_values.py",
        f"% Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}",
        f"% Breakpoint: {breakpoint}",
        "% Usage: uv run python scripts/generate_paper_values.py --output latex",
        "% =============================================================================",
        "",
        "% Breakpoint and period info",
        f"\\newcommand{{\\studyBreakpoint}}{{{_format_breakpoint_readable(breakpoint)}}}",
        f"\\newcommand{{\\studyBreakpointYYYYMM}}{{{breakpoint}}}",
        f"\\newcommand{{\\preBreakpointEnd}}{{{pre_end}}}",
        f"\\newcommand{{\\preBreakpointMonths}}{{{pre_months}}}",
        f"\\newcommand{{\\postBreakpointMonths}}{{{post_months}}}",
        f"\\newcommand{{\\dataRangeStart}}{{{data_start_readable}}}",
        f"\\newcommand{{\\dataRangeEnd}}{{{data_end_readable}}}",
        f"\\newcommand{{\\dataRangeMonths}}{{{pre_months + post_months}}}",
        "",
    ]

    # Extract number of repos from significant counts (e.g., "8/21" -> 21)
    num_repos = 21  # default
    for name, value in values.items():
        if "significant" in name.lower() and "/" in str(value):
            try:
                num_repos = int(str(value).split("/")[1])
                break
            except (IndexError, ValueError):
                pass

    # Summary statistics
    lines.append("% Summary statistics")
    lines.append(
        f"\\newcommand{{\\totalTests}}{{{values.get('1. Total statistical tests', 'N/A')}}}"
    )
    lines.append(
        f"\\newcommand{{\\significantCount}}{{{values.get('2. Significant changes count', 'N/A')}}}"
    )
    lines.append(
        f"\\newcommand{{\\significantPct}}{{{_escape_latex(values.get('7. Percentage significant', 'N/A'))}}}"
    )
    lines.append(f"\\newcommand{{\\numRepos}}{{{num_repos}}}")
    lines.append("")

    # Velocity metrics
    lines.append("% Velocity metrics (effect size, significant count)")
    velocity_map = [
        ("commits", "commits"),
        ("unique_authors", "uniqueAuthors"),
        ("lines_added", "linesAdded"),
        ("lines_deleted", "linesDeleted"),
    ]
    for metric, cmd in velocity_map:
        effect_key = f"{metric} mean effect"
        sig_key = f"{metric} significant"
        effect_val = None
        sig_val = None
        for k, v in values.items():
            if effect_key in k.lower():
                effect_val = _format_effect(v)
            if sig_key in k.lower():
                sig_val = v
        lines.append(f"\\newcommand{{\\{cmd}Effect}}{{{effect_val or 'N/A'}}}")
        lines.append(f"\\newcommand{{\\{cmd}Sig}}{{{sig_val or 'N/A'}}}")
    lines.append("")

    # Efficiency metrics
    lines.append("% Efficiency metrics")
    efficiency_map = [
        ("issue_close_time", "issueCloseTime"),
        ("pr_merge_time", "prMergeTime"),
        ("issues_closed", "issuesClosed"),
        ("prs_merged", "prsMerged"),
    ]
    for metric, cmd in efficiency_map:
        effect_key = f"{metric} mean effect"
        sig_key = f"{metric} significant"
        effect_val = None
        sig_val = None
        for k, v in values.items():
            if effect_key in k.lower():
                effect_val = _format_effect(v)
            if sig_key in k.lower():
                sig_val = v
        lines.append(f"\\newcommand{{\\{cmd}Effect}}{{{effect_val or 'N/A'}}}")
        lines.append(f"\\newcommand{{\\{cmd}Sig}}{{{sig_val or 'N/A'}}}")
    lines.append("")

    # Individual repo changes
    lines.append("% Individual repository changes (issue_close_time)")
    repo_map = [
        ("TypeScript", "typescript"),
        ("Rust", "rust"),
        ("pandas", "pandas"),
        ("react", "react"),
    ]
    for repo_name, cmd in repo_map:
        pct_key = f"{repo_name} issue_close_time % change"
        for k, v in values.items():
            if pct_key.lower() in k.lower():
                lines.append(f"\\newcommand{{\\{cmd}PctChange}}{{{_escape_latex(v)}}}")
                break
        else:
            lines.append(f"\\newcommand{{\\{cmd}PctChange}}{{N/A}}")

    # TypeScript pre/post days
    for k, v in values.items():
        if "typescript pre mean" in k.lower():
            lines.append(f"\\newcommand{{\\typescriptPreDays}}{{{v}}}")
        if "typescript post mean" in k.lower():
            lines.append(f"\\newcommand{{\\typescriptPostDays}}{{{v}}}")
    lines.append("")

    # Cluster effects
    lines.append("% Cluster effects")
    for k, v in values.items():
        if "ai/ml native" in k.lower() and "unique_authors" in k.lower():
            lines.append(f"\\newcommand{{\\aimlNativeAuthorsEffect}}{{{v}}}")
            break
    else:
        lines.append("\\newcommand{\\aimlNativeAuthorsEffect}{N/A}")
    lines.append("")

    # AI adoption
    lines.append("% AI adoption")
    lines.append(
        f"\\newcommand{{\\totalAIMentions}}{{{values.get('30. Total AI mentions', 'N/A')}}}"
    )
    lines.append(
        f"\\newcommand{{\\reposWithAIIncrease}}{{{values.get('4. Repos with AI increase', 'N/A')}}}"
    )
    lines.append(
        f"\\newcommand{{\\pctWithAIIncrease}}{{{_escape_latex(values.get('32. Percentage with AI increase', 'N/A'))}}}"
    )
    lines.append(
        f"\\newcommand{{\\avgAIRateChange}}{{{_escape_latex(values.get('33. Avg AI rate change', 'N/A'))}}}"
    )
    lines.append("")

    # Correlations
    lines.append("% Correlations (r values)")
    corr_map = [
        ("issue_close_time", "corrIssueCloseTime"),
        ("pr_merge_time", "corrPRMergeTime"),
        ("commit_count", "corrCommitCount"),
        ("unique_authors", "corrUniqueAuthors"),
    ]
    for metric, cmd in corr_map:
        for k, v in values.items():
            if f"{metric} correlation" in k.lower():
                lines.append(f"\\newcommand{{\\{cmd}}}{{{v}}}")
                break
        else:
            lines.append(f"\\newcommand{{\\{cmd}}}{{N/A}}")
    lines.append("")

    # Zenodo DOI (manual)
    lines.append("% Zenodo DOI (update manually after upload)")
    lines.append(
        f"\\newcommand{{\\zenodoDOI}}{{{values.get('40. Zenodo DOI', '[pending]')}}}"
    )

    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(
        description="Generate placeholder values for paper.tex"
    )
    parser.add_argument(
        "--breakpoint",
        default=PRIMARY_BREAKPOINT,
        help=f"Breakpoint date in YYYY-MM format (default: {PRIMARY_BREAKPOINT})",
    )
    parser.add_argument(
        "--output",
        choices=["markdown", "csv", "latex"],
        default="markdown",
        help="Output format (default: markdown)",
    )
    args = parser.parse_args()

    values = generate_values(args.breakpoint)

    if not values:
        print("No values generated", file=sys.stderr)
        sys.exit(1)

    if args.output == "csv":
        print(output_csv(values))
    elif args.output == "latex":
        print(output_latex(values, args.breakpoint))
    else:
        print(f"\n## Paper Placeholder Values (breakpoint: {args.breakpoint})\n")
        print(output_markdown_table(values))
        print(f"\n*Generated from {len(values)} placeholders*")


if __name__ == "__main__":
    main()
