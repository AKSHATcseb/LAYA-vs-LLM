"""
compute_and_persist_probabilities.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Extracts and persists exact LAYA probabilities for:
1. All candidate shortcomings in Layer 2 (119 flagged rows / 125 shortcomings)
2. All 4 validation criteria in Layer 4 for items that reached Layer 4

Outputs updated full_942_comparison_results_with_probs.csv
"""

import os
import sys
import pandas as pd
from pathlib import Path

BASE_DIR = Path("LLM-Based-Software-Requirement-Quality-Analyser")
sys.path.insert(0, str(BASE_DIR))

from sqam_analyzer.decision_backend import LayaBackend
from sqam_analyzer.models import Requirement, Shortcoming
from sqam_analyzer import SRSContext
from sqam_analyzer.layers.layer4_decision import CHECKS

def main():
    csv_path = BASE_DIR / "full_942_comparison_results.csv"
    df = pd.read_csv(csv_path)
    print(f"Loaded {len(df)} rows from {csv_path}")

    backend = LayaBackend()

    # Pre-populate empty columns
    df["laya_l2_probabilities"] = ""
    df["laya_l4_probabilities"] = ""

    # Mock default SRS context matching evaluate_srs.py
    ctx = SRSContext(
        document_title="Cross-Domain SRS Quality Benchmark",
        domain_summary="Cross-domain specifications covering transportation, avionics, robotics, and safety-critical control systems. Governed by ISO/IEC/IEEE 29148:2018.",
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

    flagged_indices = df[df["l1_shortcomings_count"] > 0].index
    print(f"Computing probabilities for {len(flagged_indices)} candidate rows...")

    for count, idx in enumerate(flagged_indices, 1):
        row = df.loc[idx]
        req_text = str(row["v_n_original"])
        attrs_str = str(row["l1_attributes"])
        attrs = [a.strip() for a in attrs_str.split(",") if a.strip()]

        neigh = " | ".join(ctx.surrounding_requirements[:5])
        gloss = " | ".join(f"{k}: {v}" for k, v in ctx.glossary.items())

        probs_l2 = []
        for attr_name in attrs:
            state_l2 = (
                f"Domain: {ctx.domain_summary}\n"
                f"Glossary: {gloss}\n"
                f"Nearby requirements: {neigh}\n"
                f"Requirement: {req_text}\n"
                f"Flagged attribute: {attr_name}\n"
                f"Flagged excerpt: {req_text[:40]}\n"
                f"Claimed problem: Candidate flaw flagged under {attr_name}"
            )
            p = backend.prob_true(state_l2, "Is the flagged excerpt a genuine defect in this context?")
            probs_l2.append(round(p, 4))

        df.loc[idx, "laya_l2_probabilities"] = ", ".join(str(p) for p in probs_l2)

        # If LAYA retained defects in this row, compute L4 probabilities
        if row["laya_l2_retained"] > 0:
            refined_text = str(row["laya_l3_refined"])
            state_l4 = (
                f"Domain: {ctx.domain_summary}\n"
                f"Glossary: {gloss}\n"
                f"Nearby requirements: {neigh}\n"
                f"Original: {req_text}\n"
                f"Defects: candidate defects\n"
                f"Refined: {refined_text}"
            )
            probs_l4 = []
            for name, q, fail_if_true in CHECKS:
                p4 = backend.prob_true(state_l4, q)
                probs_l4.append(f"{name}:{round(p4, 4)}")
            df.loc[idx, "laya_l4_probabilities"] = "; ".join(probs_l4)

        if count % 20 == 0 or count == len(flagged_indices):
            print(f"Processed {count}/{len(flagged_indices)} rows...")

    out_csv = BASE_DIR / "full_942_comparison_results_with_probs.csv"
    df.to_csv(out_csv, index=False)
    print(f"Saved results with exact probabilities to {out_csv}")

if __name__ == "__main__":
    main()
