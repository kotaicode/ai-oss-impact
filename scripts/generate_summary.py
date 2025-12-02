#!/usr/bin/env python3
"""Generate a standalone findings summary report from collected data."""

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent.parent))

from src import metrics, storage
from src.config import CLUSTER_MAP, PRIMARY_BREAKPOINT


def generate_findings_summary(output_path: Path | None = None) -> dict:
    """Generate comprehensive findings summary from database."""
    storage.init_db()

    # Load repos
    repos_df = storage.get_all_repos_df()
    completed = repos_df[repos_df["collection_status"] == "completed"]

    if len(completed) == 0:
        print("No completed repos found. Run collection first.")
        return {}

    repo_names = dict(zip(completed["id"], completed["full_name"], strict=False))

    # Load all data
    all_commits = {}
    all_prs = {}
    all_issues = {}

    for repo_id in repo_names:
        all_commits[repo_id] = storage.get_commits_df(repo_id)
        all_prs[repo_id] = storage.get_prs_df(repo_id)
        all_issues[repo_id] = storage.get_issues_df(repo_id)

    # Run analysis
    all_results = []
    for repo_id in repo_names:
        result = metrics.run_full_analysis(
            repo_id=repo_id,
            commits_df=all_commits[repo_id],
            prs_df=all_prs[repo_id],
            issues_df=all_issues.get(repo_id),
            breakpoint=PRIMARY_BREAKPOINT,
        )
        all_results.append(result)

    cohort_df = metrics.aggregate_cohort_results(all_results)
    significant = metrics.summarize_significant_findings(cohort_df, alpha=0.05)

    # Effect size summary
    effect_cols = [c for c in cohort_df.columns if c.endswith("_effect_size")]
    effect_summary = []
    for col in effect_cols:
        metric = col.replace("_effect_size", "")
        values = cohort_df[col].dropna()
        if len(values) > 0:
            effect_summary.append(
                {
                    "metric": metric,
                    "mean_effect": float(values.mean()),
                    "median_effect": float(values.median()),
                    "large_effects": int((values.abs() >= 0.8).sum()),
                    "interpretation": metrics.interpret_cohens_d(float(values.mean())),
                }
            )

    # AI mention analysis
    ai_data = []
    for repo_id, repo_name in repo_names.items():
        ai_df = metrics.calculate_ai_mention_rate(
            all_commits[repo_id], all_prs[repo_id]
        )
        pre_ai = ai_df[ai_df["month"] < PRIMARY_BREAKPOINT]["ai_mention_rate"]
        post_ai = ai_df[ai_df["month"] >= PRIMARY_BREAKPOINT]["ai_mention_rate"]

        ai_data.append(
            {
                "repo": repo_name.split("/")[1],
                "pre_ai_rate": float(pre_ai.mean()) if len(pre_ai) > 0 else 0,
                "post_ai_rate": float(post_ai.mean()) if len(post_ai) > 0 else 0,
                "total_ai_mentions": int(ai_df["ai_mentions"].sum()),
            }
        )

    # Seasonality
    seasonal_count = 0
    for repo_id in repo_names:
        result = metrics.detect_seasonality(
            all_commits[repo_id], "commit_count", period=12
        )
        if result.has_seasonality:
            seasonal_count += 1

    # Build summary
    summary = {
        "generated_at": datetime.now().isoformat(),
        "breakpoint": PRIMARY_BREAKPOINT,
        "cohort": {
            "total_repos": len(repo_names),
            "clusters": len(set(CLUSTER_MAP.values())),
            "repos_by_cluster": {},
        },
        "statistical_analysis": {
            "significant_findings": len(significant) if not significant.empty else 0,
            "alpha": 0.05,
            "top_findings": [],
        },
        "effect_sizes": effect_summary,
        "ai_mentions": {
            "total_mentions": sum(d["total_ai_mentions"] for d in ai_data),
            "avg_post_rate": np.mean([d["post_ai_rate"] for d in ai_data]),
            "repos_with_increase": sum(
                1 for d in ai_data if d["post_ai_rate"] > d["pre_ai_rate"]
            ),
        },
        "seasonality": {
            "repos_with_seasonality": seasonal_count,
            "total_repos": len(repo_names),
        },
        "key_insights": [],
    }

    # Cluster breakdown
    for repo_name in repo_names.values():
        cluster = CLUSTER_MAP.get(repo_name, "unknown")
        summary["cohort"]["repos_by_cluster"].setdefault(cluster, []).append(
            repo_name.split("/")[1]
        )

    # Top findings
    if not significant.empty:
        significant["repo"] = significant["repo_id"].map(repo_names)  # type: ignore[arg-type]
        significant["abs_effect"] = significant["effect_size"].abs()
        top_5 = significant.nlargest(5, "abs_effect")

        for _, row in top_5.iterrows():
            repo_val = row["repo"]
            repo_short = (
                str(repo_val).split("/")[1] if pd.notna(repo_val) else "unknown"
            )  # type: ignore[arg-type]
            summary["statistical_analysis"]["top_findings"].append(
                {
                    "repo": repo_short,
                    "metric": row["metric"],
                    "effect_size": float(row["effect_size"]),
                    "p_value": float(row["p_value"]),
                    "pct_change": float(row["pct_change"]),
                    "interpretation": metrics.interpret_cohens_d(
                        float(row["effect_size"])
                    ),
                }
            )

    # Generate key insights
    insights = []

    # Issue close time insight
    issue_effects = [e for e in effect_summary if e["metric"] == "issue_close_time"]
    if issue_effects and issue_effects[0]["mean_effect"] < -0.5:
        insights.append(
            f"Issue close time decreased significantly (effect: "
            f"{issue_effects[0]['mean_effect']:.2f}), suggesting faster issue resolution."
        )

    # AI mention trend
    if summary["ai_mentions"]["repos_with_increase"] > len(repo_names) * 0.7:
        insights.append(
            f"{summary['ai_mentions']['repos_with_increase']}/{len(repo_names)} repos "
            "show increased AI-related mentions after Oct 2022."
        )

    # Seasonality impact
    if seasonal_count < len(repo_names) * 0.3:
        insights.append(
            f"Low seasonality detected ({seasonal_count}/{len(repo_names)} repos), "
            "suggesting pre/post comparisons are not confounded by seasonal patterns."
        )

    summary["key_insights"] = insights

    # Save if path provided
    if output_path:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, "w") as f:
            json.dump(summary, f, indent=2)
        print(f"✓ Summary saved to: {output_path}")

    return summary


def print_summary(summary: dict) -> None:
    """Print human-readable summary to console."""
    print("\n" + "=" * 70)
    print("AI OSS IMPACT STUDY - FINDINGS SUMMARY")
    print("=" * 70)

    print(f"\nGenerated: {summary['generated_at']}")
    print(f"Breakpoint: {summary['breakpoint']} (Copilot GA + ChatGPT launch)")

    print("\n📊 COHORT OVERVIEW")
    print(f"   Total repos: {summary['cohort']['total_repos']}")
    print(f"   Clusters: {summary['cohort']['clusters']}")

    print("\n📈 STATISTICAL ANALYSIS")
    print(
        f"   Significant findings (p < 0.05): {summary['statistical_analysis']['significant_findings']}"
    )

    if summary["statistical_analysis"]["top_findings"]:
        print("\n   Top findings by effect size:")
        for i, f in enumerate(summary["statistical_analysis"]["top_findings"][:5], 1):
            direction = "↑" if f["effect_size"] > 0 else "↓"
            print(
                f"   {i}. {f['repo']} - {f['metric']}: {direction} {abs(f['pct_change']):.1f}% ({f['interpretation']})"
            )

    print("\n🤖 AI MENTIONS")
    print(f"   Total AI-related mentions: {summary['ai_mentions']['total_mentions']}")
    print(
        f"   Repos with increased AI mentions: {summary['ai_mentions']['repos_with_increase']}/{summary['cohort']['total_repos']}"
    )

    print("\n📅 SEASONALITY")
    print(
        f"   Repos with seasonal patterns: {summary['seasonality']['repos_with_seasonality']}/{summary['seasonality']['total_repos']}"
    )

    if summary["key_insights"]:
        print("\n💡 KEY INSIGHTS")
        for insight in summary["key_insights"]:
            print(f"   • {insight}")

    print("\n" + "=" * 70)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Generate findings summary from collected GitHub data"
    )
    parser.add_argument(
        "--output",
        "-o",
        type=Path,
        default=Path(__file__).parent.parent / "output" / "findings_summary.json",
        help="Output path for JSON summary (default: output/findings_summary.json)",
    )
    parser.add_argument(
        "--quiet",
        "-q",
        action="store_true",
        help="Suppress console output, only write JSON file",
    )

    args = parser.parse_args()

    summary = generate_findings_summary(args.output)

    if summary and not args.quiet:
        print_summary(summary)
