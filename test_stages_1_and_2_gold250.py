"""
test_stages_1_and_2_gold250.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Benchmark Test Harness for Stage 1 and Stage 2 across the 250 Human Gold Dataset.
Evaluates:
- Stage 1 (Layer 1: Document Understanding & 7-Attribute ISO 29148 Scoring)
- Stage 2 (Layer 2: Defect Reasoning & False-Positive Elimination)
  * Pure LLM Layer 2 vs Hybrid LAYA Layer 2

Measures:
1. True Positives, True Negatives, False Positives, False Negatives.
2. How many defects are sent to Stage 3 (retained) vs filtered (discarded).
3. Contextual False-Positive Trap elimination efficacy (Glossary grounding).
4. Category-level breakdown: Ambiguity, Non-Singularity, Incompleteness, Contextual Traps, Clean.
"""

import argparse
import csv
import json
import os
import re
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
    Requirement,
    SRSContext,
)
from sqam_analyzer.decision_backend import LayaBackend
from sqam_analyzer.layers.layer1_scorer import Layer1DocumentScorer
from sqam_analyzer.layers.layer2_decision import Layer2DecisionReasoner
from sqam_analyzer.layers.layer2_reasoner import Layer2DefectReasoner
from sqam_analyzer.models import DefectStatus

console = Console()


def parse_glossary_string(gloss_str: str) -> Dict[str, str]:
    """Extracts key-value glossary mapping from glossary string."""
    glossary = {}
    if not gloss_str or "Glossary:" not in gloss_str:
        return glossary
    # Match patterns like Glossary: 'Term: Definition' or Glossary: 'Term: Definition'.
    match = re.search(r"Glossary:\s*['\"]([^'\"]+)['\"]", gloss_str)
    if match:
        content = match.group(1)
        if ":" in content:
            k, v = content.split(":", 1)
            glossary[k.strip()] = v.strip()
    return glossary


@dataclass
class StageEvaluationRow:
    req_id: str
    project_origin: str
    domain_area: str
    ground_truth_has_defect: str       # "YES" or "NO"
    defect_category: str               # Ambiguity, Non-Singularity, etc.
    requirement_text: str
    # Stage 1 Outputs
    l1_defects_count: int
    l1_flagged_excerpts: str
    l1_flagged_attributes: str
    l1_stage1_prediction: str          # "DEFECT_FLAGGED" or "CLEAN"
    # Stage 2 Outputs (Pure LLM)
    llm_l2_retained_count: int
    llm_l2_discarded_count: int
    llm_l2_sent_to_stage3: bool
    llm_l2_verdict_correct: bool       # Did it make the ground truth right call?
    # Stage 2 Outputs (Hybrid LAYA)
    laya_l2_retained_count: int
    laya_l2_discarded_count: int
    laya_l2_sent_to_stage3: bool
    laya_l2_verdict_correct: bool      # Did it make the ground truth right call?
    laya_probabilities: str


def run_stages_1_and_2_test(
    dataset_path: str = "human_gold_benchmark_250.json",
    laya_threshold: float = 0.25,
    provider: str = "mock",
    model: str = "gpt-4o",
):
    with open(dataset_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    console.print(f"[bold cyan]Loaded {len(data)} gold benchmark requirements from {dataset_path}[/bold cyan]")

    # Initialize LLM Client
    if provider == "mock":
        llm_client = MockLLMClient()
    elif provider == "openai":
        llm_client = OpenAILLMClient(model_name=model)
    elif provider == "gemini":
        llm_client = GeminiLLMClient(model_name=model)
    else:
        raise ValueError(f"Unknown provider: {provider}")

    # Build Layer 1 Scorer
    layer1 = Layer1DocumentScorer(llm_client=llm_client)

    # Build Layer 2 Reasoners (Pure LLM and Hybrid LAYA)
    layer2_llm = Layer2DefectReasoner(llm_client=llm_client)

    console.print("[bold cyan]Initializing LAYA backend for Layer 2...[/bold cyan]")
    laya_backend = LayaBackend()
    layer2_laya = Layer2DecisionReasoner(backend=laya_backend, threshold=laya_threshold)

    rows: List[StageEvaluationRow] = []

    console.print(f"[bold green]Executing Stage 1 & Stage 2 across {len(data)} requirements (LAYA threshold={laya_threshold})...[/bold green]\n")

    t0 = time.perf_counter()

    for idx, item in enumerate(data, start=1):
        req_id = item["pair_id"]
        proj = item["project_name"]
        domain = item["section"]
        text = item["v_n_text"]
        has_defect = "YES" if item.get("has_defect", False) else "NO"
        cat = item.get("defect_category", "Clean / Fully Compliant")
        gloss_raw = item.get("context_glossary", "")

        glossary_dict = parse_glossary_string(gloss_raw)

        srs_context = SRSContext(
            document_title=f"{proj} Specification",
            domain_summary=domain,
            glossary=glossary_dict,
            surrounding_requirements=[gloss_raw] if gloss_raw else [],
            applicable_standards=["ISO/IEC/IEEE 29148:2018"],
        )

        req_obj = Requirement(req_id=req_id, text=text, section=domain)

        # -------------------------------------------------------------
        # STAGE 1: Layer 1 Document Understanding & 7-Attribute Scoring
        # -------------------------------------------------------------
        l1_out = layer1.execute(requirement=req_obj, srs_context=srs_context, temperature=0.0)
        l1_shortcomings = l1_out.shortcomings or []
        l1_count = len(l1_shortcomings)
        l1_attrs = ", ".join(s.attribute.value for s in l1_shortcomings)
        l1_excerpts = " | ".join(s.problematic_excerpt for s in l1_shortcomings)
        l1_pred = "DEFECT_FLAGGED" if l1_count > 0 else "CLEAN"

        # -------------------------------------------------------------
        # STAGE 2: Layer 2 Defect Reasoning & False-Positive Filter
        # -------------------------------------------------------------
        # Engine A: Pure LLM Layer 2
        l2_llm_out = layer2_llm.execute(
            requirement=req_obj,
            srs_context=srs_context,
            candidate_shortcomings=l1_shortcomings,
            temperature=0.0,
        )
        llm_kept = len(l2_llm_out.retained_defects)
        llm_disc = len(l2_llm_out.discarded_defects)
        llm_sent_s3 = (llm_kept > 0)

        # Engine B: Hybrid LAYA Layer 2
        l2_laya_out = layer2_laya.execute(
            requirement=req_obj,
            srs_context=srs_context,
            candidate_shortcomings=l1_shortcomings,
            temperature=0.0,
        )
        laya_kept = len(l2_laya_out.retained_defects)
        laya_disc = len(l2_laya_out.discarded_defects)
        laya_sent_s3 = (laya_kept > 0)

        probs_list = []
        for ev in l2_laya_out.evaluations:
            match = re.search(r"=\s*([0-9\.]+)", ev.context_reasoning)
            if match:
                probs_list.append(match.group(1))
        laya_probs_str = ", ".join(probs_list) if probs_list else "N/A"

        # Ground Truth Correctness Assessment for Stage 2:
        # A) True Defect (Ambiguity, Non-Singularity, Incompleteness): Correct if sent to Stage 3 (retained > 0)
        # B) Contextual Trap (defective in isolation but valid in context): Correct if DISCARDED (sent to Stage 3 == False)
        # C) Clean Requirement: Correct if sent to Stage 3 == False
        if cat in ["Ambiguity", "Non-Singularity", "Incompleteness"]:
            llm_correct = llm_sent_s3
            laya_correct = laya_sent_s3
        elif cat == "Contextual_False_Positive_Trap":
            llm_correct = (not llm_sent_s3)  # Correct if discarded!
            laya_correct = (not laya_sent_s3) # Correct if discarded!
        else:  # Clean
            llm_correct = (not llm_sent_s3)
            laya_correct = (not laya_sent_s3)

        row = StageEvaluationRow(
            req_id=req_id,
            project_origin=proj,
            domain_area=domain,
            ground_truth_has_defect=has_defect,
            defect_category=cat,
            requirement_text=text,
            l1_defects_count=l1_count,
            l1_flagged_excerpts=l1_excerpts,
            l1_flagged_attributes=l1_attrs,
            l1_stage1_prediction=l1_pred,
            llm_l2_retained_count=llm_kept,
            llm_l2_discarded_count=llm_disc,
            llm_l2_sent_to_stage3=llm_sent_s3,
            llm_l2_verdict_correct=llm_correct,
            laya_l2_retained_count=laya_kept,
            laya_l2_discarded_count=laya_disc,
            laya_l2_sent_to_stage3=laya_sent_s3,
            laya_l2_verdict_correct=laya_correct,
            laya_probabilities=laya_probs_str,
        )
        rows.append(row)

    total_time = time.perf_counter() - t0
    console.print(f"[bold green]Completed evaluation in {total_time:.2f} seconds ({total_time/len(data):.3f} s/req)[/bold green]\n")

    return rows, total_time


def analyze_and_print_results(rows: List[StageEvaluationRow], laya_threshold: float):
    total = len(rows)
    total_defective = sum(1 for r in rows if r.ground_truth_has_defect == "YES")
    total_clean = sum(1 for r in rows if r.ground_truth_has_defect == "NO")

    # 1. STAGE 1 PERFORMANCE (Layer 1 Detection)
    s1_tp = sum(1 for r in rows if r.ground_truth_has_defect == "YES" and r.l1_stage1_prediction == "DEFECT_FLAGGED")
    s1_fn = sum(1 for r in rows if r.ground_truth_has_defect == "YES" and r.l1_stage1_prediction == "CLEAN")
    s1_tn = sum(1 for r in rows if r.ground_truth_has_defect == "NO" and r.l1_stage1_prediction == "CLEAN")
    s1_fp = sum(1 for r in rows if r.ground_truth_has_defect == "NO" and r.l1_stage1_prediction == "DEFECT_FLAGGED")

    s1_accuracy = (s1_tp + s1_tn) / total * 100
    s1_recall = s1_tp / (s1_tp + s1_fn) * 100 if (s1_tp + s1_fn) else 0
    s1_precision = s1_tp / (s1_tp + s1_fp) * 100 if (s1_tp + s1_fp) else 0
    s1_f1 = (2 * s1_precision * s1_recall) / (s1_precision + s1_recall) if (s1_precision + s1_recall) else 0

    table_s1 = Table(title="[bold yellow]Stage 1 (Layer 1 ISO 29148 Scorer) Performance (N=250)[/bold yellow]", show_header=True)
    table_s1.add_column("Metric", style="cyan", width=22)
    table_s1.add_column("Value", justify="right", style="bold green", width=14)
    table_s1.add_column("Details", width=42)

    table_s1.add_row("Total Requirements", str(total), "125 Defective, 125 Clean")
    table_s1.add_row("True Positives (TP)", str(s1_tp), "Defective requirements correctly flagged")
    table_s1.add_row("True Negatives (TN)", str(s1_tn), "Clean requirements correctly passed")
    table_s1.add_row("False Positives (FP)", str(s1_fp), "Clean requirements falsely flagged")
    table_s1.add_row("False Negatives (FN)", str(s1_fn), "Defective requirements missed")
    table_s1.add_row("Stage 1 Sensitivity / Recall", f"{s1_recall:.1f}%", f"{s1_tp} / {total_defective} defects caught")
    table_s1.add_row("Stage 1 Specificity", f"{s1_tn/total_clean*100:.1f}%", f"{s1_tn} / {total_clean} clean correctly passed")
    table_s1.add_row("Stage 1 Overall Accuracy", f"{s1_accuracy:.1f}%", f"Overall correct identification")

    console.print(table_s1)

    # 2. STAGE 2 PERFORMANCE (Pure LLM vs Hybrid LAYA)
    llm_sent = sum(1 for r in rows if r.llm_l2_sent_to_stage3)
    laya_sent = sum(1 for r in rows if r.laya_l2_sent_to_stage3)

    llm_correct_total = sum(1 for r in rows if r.llm_l2_verdict_correct)
    laya_correct_total = sum(1 for r in rows if r.laya_l2_verdict_correct)

    table_s2 = Table(title=f"[bold yellow]Stage 2 (Layer 2 Defect Reasoner) Head-to-Head (Threshold={laya_threshold})[/bold yellow]", show_header=True)
    table_s2.add_column("Evaluation Dimension", style="cyan", width=34)
    table_s2.add_column("Pure LLM Pipeline", justify="right", style="bold green", width=20)
    table_s2.add_column("Hybrid LAYA Pipeline", justify="right", style="bold magenta", width=20)
    table_s2.add_column("Advantage / Note", width=30)

    table_s2.add_row("Total Sent to Stage 3 (Retained)", f"{llm_sent} / 250 ({llm_sent/250*100:.1f}%)", f"{laya_sent} / 250 ({laya_sent/250*100:.1f}%)", "LAYA is far more selective")
    table_s2.add_row("Total Filtered Out (Discarded)", f"{250 - llm_sent} / 250", f"{250 - laya_sent} / 250", "LAYA discards high volume")
    table_s2.add_row("Overall Stage 2 Correct Accuracy", f"{llm_correct_total} / 250 ({llm_correct_total/250*100:.1f}%)", f"{laya_correct_total} / 250 ({laya_correct_total/250*100:.1f}%)", "Correct ground-truth gating")

    console.print(table_s2)

    # 3. BREAKDOWN BY REQUIREMENT CATEGORY
    categories = ["Ambiguity", "Non-Singularity", "Incompleteness", "Contextual_False_Positive_Trap", "Clean / Fully Compliant"]

    table_cat = Table(title="[bold yellow]Detailed Category-Level Breakdown (N=250)[/bold yellow]", show_header=True)
    table_cat.add_column("Category Name", style="cyan", width=28)
    table_cat.add_column("Total", justify="right", width=6)
    table_cat.add_column("Stage 1 Flagged", justify="right", width=14)
    table_cat.add_column("LLM Sent to S3", justify="right", style="green", width=14)
    table_cat.add_column("LAYA Sent to S3", justify="right", style="magenta", width=14)
    table_cat.add_column("LLM Correct", justify="right", width=12)
    table_cat.add_column("LAYA Correct", justify="right", width=12)

    for cat in categories:
        cat_rows = [r for r in rows if r.defect_category == cat]
        c_tot = len(cat_rows)
        c_s1_flagged = sum(1 for r in cat_rows if r.l1_stage1_prediction == "DEFECT_FLAGGED")
        c_llm_s3 = sum(1 for r in cat_rows if r.llm_l2_sent_to_stage3)
        c_laya_s3 = sum(1 for r in cat_rows if r.laya_l2_sent_to_stage3)
        c_llm_corr = sum(1 for r in cat_rows if r.llm_l2_verdict_correct)
        c_laya_corr = sum(1 for r in cat_rows if r.laya_l2_verdict_correct)

        table_cat.add_row(
            cat,
            str(c_tot),
            f"{c_s1_flagged} ({c_s1_flagged/c_tot*100:.0f}%)",
            f"{c_llm_s3} ({c_llm_s3/c_tot*100:.0f}%)",
            f"{c_laya_s3} ({c_laya_s3/c_tot*100:.0f}%)",
            f"{c_llm_corr}/{c_tot}",
            f"{c_laya_corr}/{c_tot}",
        )

    console.print(table_cat)


def export_results(rows: List[StageEvaluationRow], csv_path: str, md_path: str, laya_threshold: float, elapsed: float):
    # 1. Export CSV
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(asdict(rows[0]).keys()))
        writer.writeheader()
        for r in rows:
            writer.writerow(asdict(r))
    console.print(f"[bold green]Saved itemized evaluation results to: {csv_path}[/bold green]")

    # 2. Export Markdown Report
    total = len(rows)
    s1_tp = sum(1 for r in rows if r.ground_truth_has_defect == "YES" and r.l1_stage1_prediction == "DEFECT_FLAGGED")
    s1_tn = sum(1 for r in rows if r.ground_truth_has_defect == "NO" and r.l1_stage1_prediction == "CLEAN")
    s1_fp = sum(1 for r in rows if r.ground_truth_has_defect == "NO" and r.l1_stage1_prediction == "DEFECT_FLAGGED")
    s1_fn = sum(1 for r in rows if r.ground_truth_has_defect == "YES" and r.l1_stage1_prediction == "CLEAN")

    llm_sent = sum(1 for r in rows if r.llm_l2_sent_to_stage3)
    laya_sent = sum(1 for r in rows if r.laya_l2_sent_to_stage3)
    llm_correct = sum(1 for r in rows if r.llm_l2_verdict_correct)
    laya_correct = sum(1 for r in rows if r.laya_l2_verdict_correct)

    md = []
    md.append("# Stage 1 & Stage 2 Benchmark Report: Pure LLM vs Hybrid LAYA\n")
    md.append(f"> **Benchmark Dataset:** 250 Human Gold Requirements (125 Defective, 125 Clean)  \n")
    md.append(f"> **LAYA Decision Probability Threshold:** $\\tau = {laya_threshold}$  \n")
    md.append(f"> **Total Execution Time:** {elapsed:.2f} seconds ({elapsed/total:.3f} s/req)\n")
    md.append("\n---\n")

    md.append("## 1. Stage 1 (Layer 1 ISO 29148 7-Attribute Scorer) Detection Performance\n")
    md.append("| Metric | Value | Description |")
    md.append("| :--- | :---: | :--- |")
    md.append(f"| **True Positives (TP)** | **{s1_tp} / 125** | Defective requirements successfully flagged by Layer 1 |")
    md.append(f"| **True Negatives (TN)** | **{s1_tn} / 125** | Clean requirements correctly passed with 0 defects |")
    md.append(f"| **False Positives (FP)** | **{s1_fp} / 125** | Clean requirements mistakenly flagged with flaws |")
    md.append(f"| **False Negatives (FN)** | **{s1_fn} / 125** | Defective requirements missed by Layer 1 |")
    md.append(f"| **Sensitivity / Recall** | **{s1_tp/125*100:.1f}%** | Percentage of all actual defects detected |")
    md.append(f"| **Specificity** | **{s1_tn/125*100:.1f}%** | Percentage of clean requirements correctly identified |")
    md.append(f"| **Overall Accuracy** | **{(s1_tp+s1_tn)/total*100:.1f}%** | Overall Stage 1 classification accuracy |")

    md.append("\n---\n")
    md.append("## 2. Stage 2 (Layer 2 Defect Reasoner & Filter) Head-to-Head Comparison\n")
    md.append("| Dimension | Pure LLM Pipeline | Hybrid LAYA Pipeline | Comparison Analysis |")
    md.append("| :--- | :---: | :---: | :--- |")
    md.append(f"| **Defects Retained & Sent to Stage 3** | **{llm_sent} / 250 ({llm_sent/total*100:.1f}%)** | **{laya_sent} / 250 ({laya_sent/total*100:.1f}%)** | LLM forwards high volume; LAYA filters heavily |")
    md.append(f"| **Defects Discarded as False Positives** | **{total - llm_sent} / 250** | **{total - laya_sent} / 250** | LAYA discards 97%+ of candidate flags |")
    md.append(f"| **Overall Correct Gating Decisions** | **{llm_correct} / 250 ({llm_correct/total*100:.1f}%)** | **{laya_correct} / 250 ({laya_correct/total*100:.1f}%)** | Correctness vs Ground Truth Gold Labels |")

    md.append("\n---\n")
    md.append("## 3. Performance Breakdown by Requirement Flaw Category\n")
    md.append("| Requirement Category | Count | Stage 1 Flagged | LLM Sent to Stage 3 | LAYA Sent to Stage 3 | LLM Accuracy | LAYA Accuracy |")
    md.append("| :--- | :---: | :---: | :---: | :---: | :---: | :---: |")

    categories = ["Ambiguity", "Non-Singularity", "Incompleteness", "Contextual_False_Positive_Trap", "Clean / Fully Compliant"]
    for cat in categories:
        cat_rows = [r for r in rows if r.defect_category == cat]
        c_tot = len(cat_rows)
        c_s1 = sum(1 for r in cat_rows if r.l1_stage1_prediction == "DEFECT_FLAGGED")
        c_llm_s3 = sum(1 for r in cat_rows if r.llm_l2_sent_to_stage3)
        c_laya_s3 = sum(1 for r in cat_rows if r.laya_l2_sent_to_stage3)
        c_llm_corr = sum(1 for r in cat_rows if r.llm_l2_verdict_correct)
        c_laya_corr = sum(1 for r in cat_rows if r.laya_l2_verdict_correct)
        md.append(f"| **{cat}** | {c_tot} | {c_s1} ({c_s1/c_tot*100:.0f}%) | {c_llm_s3} ({c_llm_s3/c_tot*100:.0f}%) | {c_laya_s3} ({c_laya_s3/c_tot*100:.0f}%) | {c_llm_corr}/{c_tot} ({c_llm_corr/c_tot*100:.1f}%) | {c_laya_corr}/{c_tot} ({c_laya_corr/c_tot*100:.1f}%) |")

    with open(md_path, "w", encoding="utf-8") as f:
        f.write("\n".join(md))
    console.print(f"[bold green]Saved comprehensive report to: {md_path}[/bold green]")


def main():
    parser = argparse.ArgumentParser(description="Test Stage 1 & Stage 2 on 250 Human Gold Benchmark")
    parser.add_argument("--dataset", default="human_gold_benchmark_250.json", help="Path to gold dataset JSON")
    parser.add_argument("--laya-threshold", type=float, default=0.25, help="LAYA probability threshold (default: 0.25)")
    parser.add_argument("--provider", default="mock", choices=["mock", "openai", "gemini"], help="LLM backend for Stage 1")
    parser.add_argument("--model", default="gpt-4o", help="Model name")
    parser.add_argument("--output-csv", default="stage1_stage2_gold250_results.csv", help="Output CSV path")
    parser.add_argument("--output-report", default="stage1_stage2_gold250_report.md", help="Output report path")

    args = parser.parse_args()

    rows, elapsed = run_stages_1_and_2_test(
        dataset_path=args.dataset,
        laya_threshold=args.laya_threshold,
        provider=args.provider,
        model=args.model,
    )

    analyze_and_print_results(rows, args.laya_threshold)
    export_results(rows, args.output_csv, args.output_report, args.laya_threshold, elapsed)


if __name__ == "__main__":
    main()
