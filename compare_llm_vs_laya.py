"""
compare_llm_vs_laya.py
~~~~~~~~~~~~~~~~~~~~~~
Comprehensive Head-to-Head Comparative Benchmark:
Full LLM Pipeline vs Hybrid LLM + LAYA Pipeline.

Compares:
1. Layer 2: Defect Reasoning & False-Positive Discard Efficacy
2. Layer 4: Independent Auditor Validation Efficacy & Rejection Rate (RRR)
3. Historical Version Correspondence (Matched, Partially Matched, Not Matched)
4. Decision Concordance / Agreement Rate between LLM and LAYA
5. Processing Latency & Computational Overhead

Usage:
  python compare_llm_vs_laya.py --benchmark sample_benchmark.json
  python compare_llm_vs_laya.py --benchmark sample_benchmark.json --laya-threshold 0.25
  python compare_llm_vs_laya.py --provider gemini --model gemini-2.5-flash
  python compare_llm_vs_laya.py --benchmark benchmark_15_projects.json
"""

import argparse
import csv
import json
import os
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from sqam_analyzer import (
    GeminiLLMClient,
    MockLLMClient,
    OpenAILLMClient,
    RequirementQualityPipeline,
    SRSContext,
)
from sqam_analyzer.decision_backend import LayaBackend
from sqam_analyzer.laya_pipeline import build_laya_pipeline
from sqam_analyzer.evaluator import (
    HistoricalCorrespondence,
    SRSEvaluator,
    VersionedRequirementPair,
)
from sqam_analyzer.models import (
    DefectStatus,
    PipelineExecutionResult,
    Requirement,
    ValidationVerdict,
)

console = Console()


def load_benchmark(file_path: str) -> List[VersionedRequirementPair]:
    with open(file_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return [VersionedRequirementPair(**item) for item in data]


def get_default_srs_context() -> SRSContext:
    return SRSContext(
        document_title="Cross-Domain SRS Quality Benchmark",
        domain_summary=(
            "Cross-domain specifications covering transportation, avionics, robotics, "
            "and safety-critical control systems. Governed by ISO/IEC/IEEE 29148:2018."
        ),
        glossary={
            "Vital Anomaly": "Critical state disturbance defined in project safety manual.",
            "UIC 612": "Driver-machine interface standard for railway applications.",
        },
        surrounding_requirements=[
            "REQ-SMIRK-03: The system shall transmit status telemetry to ground control at 1 Hz.",
            "REQ-SAFE-01: System fail-safe state shall engage within 200 milliseconds of anomaly.",
        ],
        applicable_standards=["ISO/IEC/IEEE 29148:2018", "IEC 61508"],
    )


@dataclass
class PairedComparisonRow:
    pair_id: str
    project_name: str
    v_n_original: str
    v_n1_ground_truth: str
    # Layer 1
    l1_shortcomings_count: int
    l1_attributes: str
    # Layer 2 LLM vs LAYA
    llm_l2_retained: int
    llm_l2_discarded: int
    laya_l2_retained: int
    laya_l2_discarded: int
    l2_agreement: bool
    # Layer 3 Refinements
    llm_l3_refined: str
    laya_l3_refined: str
    # Layer 4 Verdicts
    llm_l4_verdict: str
    laya_l4_verdict: str
    l4_agreement: bool
    # Historical Correspondence
    llm_correspondence: str
    laya_correspondence: str
    # Timings
    llm_latency_sec: float
    laya_latency_sec: float


def run_paired_comparison(
    pairs: List[VersionedRequirementPair],
    llm_pipeline: RequirementQualityPipeline,
    laya_pipeline: RequirementQualityPipeline,
    srs_context: SRSContext,
) -> Tuple[List[PairedComparisonRow], Dict[str, Any]]:
    rows: List[PairedComparisonRow] = []

    llm_evaluator = SRSEvaluator(pipeline=llm_pipeline)
    laya_evaluator = SRSEvaluator(pipeline=laya_pipeline)

    console.print(f"[bold cyan]Running LLM Pipeline on {len(pairs)} benchmark requirements...[/bold cyan]")
    t0 = time.perf_counter()
    llm_eval = llm_evaluator.evaluate_dataset(pairs, srs_context)
    llm_total_time = time.perf_counter() - t0

    console.print(f"[bold cyan]Running Hybrid LAYA Pipeline on {len(pairs)} benchmark requirements...[/bold cyan]")
    t1 = time.perf_counter()
    laya_eval = laya_evaluator.evaluate_dataset(pairs, srs_context)
    laya_total_time = time.perf_counter() - t1

    llm_items = {item.pair.pair_id: item for item in llm_eval["item_results"]}
    laya_items = {item.pair.pair_id: item for item in laya_eval["item_results"]}

    l2_agreement_count = 0
    l4_agreement_count = 0

    for pair in pairs:
        pid = pair.pair_id
        llm_item = llm_items[pid]
        laya_item = laya_items[pid]

        llm_res: PipelineExecutionResult = llm_item.pipeline_result
        laya_res: PipelineExecutionResult = laya_item.pipeline_result

        # Layer 1
        l1 = llm_res.layer1_result
        l1_count = len(l1.shortcomings) if l1 else 0
        l1_attrs = ", ".join(s.attribute.value for s in l1.shortcomings) if l1 else ""

        # Layer 2
        llm_l2 = llm_res.layer2_result
        laya_l2 = laya_res.layer2_result

        llm_kept = len(llm_l2.retained_defects) if llm_l2 else 0
        llm_disc = len(llm_l2.discarded_defects) if llm_l2 else 0
        laya_kept = len(laya_l2.retained_defects) if laya_l2 else 0
        laya_disc = len(laya_l2.discarded_defects) if laya_l2 else 0

        # L2 Agreement: Both kept same count of defects
        l2_agree = (llm_kept == laya_kept) and (llm_disc == laya_disc)
        if l2_agree:
            l2_agreement_count += 1

        # Layer 3
        llm_l3 = llm_res.layer3_result
        laya_l3 = laya_res.layer3_result
        llm_ref = llm_l3.refined_text if llm_l3 else pair.v_n_text
        laya_ref = laya_l3.refined_text if laya_l3 else pair.v_n_text

        # Layer 4
        llm_l4 = llm_res.layer4_result
        laya_l4 = laya_res.layer4_result
        llm_verd = llm_l4.verdict.value if (llm_l4 and llm_l4.verdict) else "N/A"
        laya_verd = laya_l4.verdict.value if (laya_l4 and laya_l4.verdict) else "N/A"

        l4_agree = (llm_verd == laya_verd)
        if l4_agree:
            l4_agreement_count += 1

        row = PairedComparisonRow(
            pair_id=pid,
            project_name=pair.project_name,
            v_n_original=pair.v_n_text,
            v_n1_ground_truth=pair.v_n1_text,
            l1_shortcomings_count=l1_count,
            l1_attributes=l1_attrs,
            llm_l2_retained=llm_kept,
            llm_l2_discarded=llm_disc,
            laya_l2_retained=laya_kept,
            laya_l2_discarded=laya_disc,
            l2_agreement=l2_agree,
            llm_l3_refined=llm_ref,
            laya_l3_refined=laya_ref,
            llm_l4_verdict=llm_verd,
            laya_l4_verdict=laya_verd,
            l4_agreement=l4_agree,
            llm_correspondence=llm_item.historical_correspondence.value,
            laya_correspondence=laya_item.historical_correspondence.value,
            llm_latency_sec=llm_res.execution_time_seconds,
            laya_latency_sec=laya_res.execution_time_seconds,
        )
        rows.append(row)

    total_pairs = len(pairs)
    stats = {
        "total_pairs": total_pairs,
        "llm_metrics": llm_eval["metrics"],
        "laya_metrics": laya_eval["metrics"],
        "llm_total_time": llm_total_time,
        "laya_total_time": laya_total_time,
        "l2_agreement_rate": (l2_agreement_count / total_pairs * 100.0) if total_pairs else 0.0,
        "l4_agreement_rate": (l4_agreement_count / total_pairs * 100.0) if total_pairs else 0.0,
    }

    return rows, stats


def export_csv(rows: List[PairedComparisonRow], output_path: str):
    fieldnames = [
        "pair_id", "project_name", "v_n_original", "v_n1_ground_truth",
        "l1_shortcomings_count", "l1_attributes",
        "llm_l2_retained", "llm_l2_discarded",
        "laya_l2_retained", "laya_l2_discarded", "l2_agreement",
        "llm_l3_refined", "laya_l3_refined",
        "llm_l4_verdict", "laya_l4_verdict", "l4_agreement",
        "llm_correspondence", "laya_correspondence",
        "llm_latency_sec", "laya_latency_sec"
    ]
    with open(output_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for r in rows:
            writer.writerow(asdict(r))


def export_markdown_report(
    rows: List[PairedComparisonRow],
    stats: Dict[str, Any],
    laya_threshold: float,
    output_path: str,
):
    llm_m = stats["llm_metrics"]
    laya_m = stats["laya_metrics"]

    md = []
    md.append("# Empirical Comparison Report: LLM vs LAYA in SQAM Pipeline\n")
    md.append(f"> **Evaluation Scope:** {stats['total_pairs']} Benchmark Requirements across Industrial SRS Projects  \n")
    md.append(f"> **LAYA Decision Probability Threshold:** $\\tau = {laya_threshold}$  \n")
    md.append(f"> **Standard:** ISO/IEC/IEEE 29148:2018 Compliant Architecture\n")
    md.append("\n---\n")

    md.append("## 1. Executive Summary & Aggregate Metrics\n")
    md.append("| Metric | Meaning / Formula | Pure LLM Pipeline | Hybrid LAYA Pipeline | Difference ($\\Delta$) |")
    md.append("| :--- | :--- | :---: | :---: | :---: |")

    def diff_str(val1, val2, unit="%"):
        d = val2 - val1
        sign = "+" if d > 0 else ""
        return f"{sign}{d:.1f}{unit}"

    md.append(f"| **L2 Discard Rate** | Discarded Candidate Defects / Total Flagged | {llm_m.layer2_discard_rate:.1f}% | {laya_m.layer2_discard_rate:.1f}% | {diff_str(llm_m.layer2_discard_rate, laya_m.layer2_discard_rate)} |")
    md.append(f"| **RRR** | Refinement Rejection Rate (L4 Rejections / Proposed) | {llm_m.rrr:.1f}% | {laya_m.rrr:.1f}% | {diff_str(llm_m.rrr, laya_m.rrr)} |")
    md.append(f"| **UAR** | User Acceptance Rate (Accepted / Presented) | {llm_m.uar:.1f}% | {laya_m.uar:.1f}% | {diff_str(llm_m.uar, laya_m.uar)} |")
    md.append(f"| **FSR** | Flawed Suggestion Rate (Spurious Flags / Total) | {llm_m.fsr:.1f}% | {laya_m.fsr:.1f}% | {diff_str(llm_m.fsr, laya_m.fsr)} |")
    md.append(f"| **IPR** | Intent Preservation Rate (Preserved / Evaluated) | {llm_m.ipr:.1f}% | {laya_m.ipr:.1f}% | {diff_str(llm_m.ipr, laya_m.ipr)} |")
    md.append(f"| **APL** | Average Pipeline Latency per Requirement | {llm_m.apl:.3f} s | {laya_m.apl:.3f} s | {diff_str(llm_m.apl, laya_m.apl, ' s')} |")

    md.append("\n---\n")
    md.append("## 2. Decision Concordance & Inter-Model Agreement\n")
    md.append(f"* **Layer 2 Defect Classification Agreement:** **{stats['l2_agreement_rate']:.1f}%**")
    md.append(f"* **Layer 4 Solution Auditor Agreement:** **{stats['l4_agreement_rate']:.1f}%**\n")

    md.append("\n---\n")
    md.append("## 3. Historical Version Correspondence Breakdown (vs Version N+1 Ground Truth)\n")
    md.append("| Classification Class | Pure LLM Pipeline | Hybrid LAYA Pipeline | Description |")
    md.append("| :--- | :---: | :---: | :--- |")
    md.append(f"| **Matched** | {llm_m.historical_matches} | {laya_m.historical_matches} | Anticipated exact human revision in release |")
    md.append(f"| **Partially Matched** | {llm_m.historical_partial_matches} | {laya_m.historical_partial_matches} | Addressed the flaw with alternative phrasing |")
    md.append(f"| **Not Matched** | {llm_m.historical_not_matches} | {laya_m.historical_not_matches} | No corresponding change in release |")

    md.append("\n---\n")
    md.append("## 4. Itemized Paired Requirement Comparison\n")
    md.append("| Req ID | Original (vN) | L1 Defects | L2 Retained (LLM / LAYA) | L4 Verdict (LLM / LAYA) | Correspondence (LLM / LAYA) |")
    md.append("| :--- | :--- | :---: | :---: | :---: | :---: |")
    for r in rows:
        md.append(f"| `{r.pair_id}` | {r.v_n_original[:50]}... | {r.l1_shortcomings_count} | {r.llm_l2_retained} / {r.laya_l2_retained} | `{r.llm_l4_verdict}` / `{r.laya_l4_verdict}` | `{r.llm_correspondence}` / `{r.laya_correspondence}` |")

    with open(output_path, "w", encoding="utf-8") as f:
        f.write("\n".join(md))


def display_console_summary(stats: Dict[str, Any], laya_threshold: float):
    llm_m = stats["llm_metrics"]
    laya_m = stats["laya_metrics"]

    table = Table(
        title=f"[bold yellow]LLM vs LAYA Head-to-Head Comparison (Threshold={laya_threshold})[/bold yellow]",
        show_header=True,
    )
    table.add_column("Metric", style="cyan", width=14)
    table.add_column("Description", width=36)
    table.add_column("Pure LLM", justify="right", style="bold green", width=14)
    table.add_column("Hybrid LAYA", justify="right", style="bold magenta", width=14)
    table.add_column("Concordance / Agree", justify="right", style="bold white", width=18)

    table.add_row(
        "L2 Discard Rate",
        "Candidate False-Positive Discard %",
        f"{llm_m.layer2_discard_rate:.1f}%",
        f"{laya_m.layer2_discard_rate:.1f}%",
        f"{stats['l2_agreement_rate']:.1f}% agree",
    )
    table.add_row(
        "RRR (Layer 4)",
        "Refinement Rejection Rate",
        f"{llm_m.rrr:.1f}%",
        f"{laya_m.rrr:.1f}%",
        f"{stats['l4_agreement_rate']:.1f}% agree",
    )
    table.add_row(
        "UAR",
        "User Acceptance Rate",
        f"{llm_m.uar:.1f}%",
        f"{laya_m.uar:.1f}%",
        "-",
    )
    table.add_row(
        "FSR",
        "Flawed Suggestion Rate",
        f"{llm_m.fsr:.1f}%",
        f"{laya_m.fsr:.1f}%",
        "-",
    )
    table.add_row(
        "IPR",
        "Intent Preservation Rate",
        f"{llm_m.ipr:.1f}%",
        f"{laya_m.ipr:.1f}%",
        "-",
    )
    table.add_row(
        "APL",
        "Average Pipeline Latency",
        f"{llm_m.apl:.3f} s/req",
        f"{laya_m.apl:.3f} s/req",
        f"LLM: {llm_m.apl:.2f}s | LAYA: {laya_m.apl:.2f}s",
    )

    console.print(table)


def main():
    parser = argparse.ArgumentParser(description="Head-to-head comparison between LLM and LAYA in SQAM pipeline")
    parser.add_argument(
        "--benchmark",
        type=str,
        default="sample_benchmark.json",
        help="Path to benchmark JSON (default: sample_benchmark.json)",
    )
    parser.add_argument(
        "--provider",
        choices=["mock", "openai", "gemini"],
        default="mock",
        help="LLM provider for Layer 1 & Layer 3 (default: mock)",
    )
    parser.add_argument(
        "--model",
        default="gpt-4o",
        help="Model name (e.g. gpt-4o, gemini-2.5-flash)",
    )
    parser.add_argument(
        "--laya-threshold",
        type=float,
        default=0.25,
        help="Probability threshold for LAYA decision layers (default: 0.25)",
    )
    parser.add_argument(
        "--output-csv",
        type=str,
        default="llm_vs_laya_comparison.csv",
        help="Output CSV file path",
    )
    parser.add_argument(
        "--output-report",
        type=str,
        default="llm_vs_laya_comparison_report.md",
        help="Output Markdown report path",
    )

    args = parser.parse_args()

    console.print(Panel.fit(
        f"[bold green]SQAM Framework: LLM vs LAYA Comparative Benchmarking Harness[/bold green]\n"
        f"Benchmark: [yellow]{args.benchmark}[/yellow] | LLM Provider: [yellow]{args.provider}[/yellow] | "
        f"LAYA Threshold: [yellow]{args.laya_threshold}[/yellow]",
        border_style="cyan"
    ))

    pairs = load_benchmark(args.benchmark)
    console.print(f"Loaded {len(pairs)} versioned requirement pairs for evaluation.\n")

    # Shared domain context
    srs_context = get_default_srs_context()

    # Build LLM Client
    if args.provider == "mock":
        llm_client = MockLLMClient()
    elif args.provider == "openai":
        llm_client = OpenAILLMClient(model_name=args.model)
    elif args.provider == "gemini":
        llm_client = GeminiLLMClient(model_name=args.model)
    else:
        raise ValueError(f"Unknown provider: {args.provider}")

    # Build pure LLM Pipeline
    llm_pipeline = RequirementQualityPipeline(default_llm=llm_client)

    # Build hybrid LAYA Pipeline
    console.print("[bold cyan]Initializing LAYA backend...[/bold cyan]")
    backend = LayaBackend()
    laya_pipeline = build_laya_pipeline(
        llm_client=llm_client,
        backend=backend,
        threshold=args.laya_threshold,
    )

    # Execute Paired Comparison
    rows, stats = run_paired_comparison(pairs, llm_pipeline, laya_pipeline, srs_context)

    # Display console summary
    display_console_summary(stats, args.laya_threshold)

    # Export CSV & Markdown
    export_csv(rows, args.output_csv)
    export_markdown_report(rows, stats, args.laya_threshold, args.output_report)

    console.print(f"\n[bold green]Exported paired CSV data to:[/bold green] [cyan]{args.output_csv}[/cyan]")
    console.print(f"[bold green]Exported comprehensive report to:[/bold green] [cyan]{args.output_report}[/cyan]\n")


if __name__ == "__main__":
    main()
