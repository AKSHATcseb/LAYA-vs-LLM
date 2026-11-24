# CHANGELOG: Report Metric Definitions & Consistency Corrections

This document tracks all empirical metric corrections, consistency updates, and wording fixes made between the previous report and the regenerated academic evaluation report ([`LLM_vs_LAYA_FINAL_EVALUATION_REPORT.md`](file:///e:/LLM%20vs%20LAYA%20PROJECT%20CODE/LLM-Based-Software-Requirement-Quality-Analyser/LLM_vs_LAYA_FINAL_EVALUATION_REPORT.md)).

---

## 1. Summary of Changes Side-by-Side

| Dimension / Metric | Previous Report Formulation | Regenerated Corrected Formulation | Reason & Evidence Base |
| :--- | :--- | :--- | :--- |
| **Evaluated System (LLM)** | "Generative Large Language Models (LLMs) (GPT-4o / Gemini 2.5 Flash)" | **Mock LLM Baseline (`MockLLMClient`, 100% Defect Retention)** | Real LLMs were never invoked on the 942 corpus; execution used `MockLLMClient`. Live LLM evaluation claims removed from title block, summary, and conclusion. |
| **Clean Requirements Count** | 817 clean requirements | **823 clean requirements** | Total corpus is 942. Exactly 119 requirement rows had $L_1 > 0$ ($125$ candidate flaws), and $942 - 119 = \mathbf{823}$ had 0 candidate flaws. |
| **Layer 2 Agreement Rate** | "87.7% L2 Agreement" | **(a) Flagged Candidates Only: 3 / 119 (2.5%)** [95% CI: 0.0%, 5.9%], Cohen's $\kappa = 0.0000$<br>**(b) All Requirements: 826 / 942 (87.7%)** [95% CI: 85.6%, 89.7%] | The 87.7% figure was inflated by 823 unflagged clean requirements where neither model acted. On candidate flaws, agreement was only 3 of 119. |
| **Layer 4 Audit Concordance** | "99.7% Layer 4 audit concordance" | **0 / 3 (0.0%) on mutually retained proposals**;<br>939 / 942 (99.7%) on corpus pass-throughs | L4 only ran for items retained by L2. LAYA retained only 3 items; on those 3, LLM validated all 3, but LAYA rejected all 3. Agreement on audited items was 0%. |
| **Intent Preservation Rate (IPR)** | "100.0% LLM vs 99.7% LAYA (-0.3% Delta)" | **Reported with explicit denominator:**<br>100.0% (mock default pass) vs 99.7% (939/942 unrejected pass-throughs) | 99.7% concordance is an artifact of 823 clean pass-throughs and 116 single-pipeline passes that never reached Layer 4. |
| **Execution Latency & Speedup** | "0.001 s/req (mock) / 2.1 s (live) vs 0.301 s/req (-1.8 s vs live, 4x faster)" | **Mock LLM: 0.0005 s mean ($p_{95} = 0.001$ s)**<br>**LAYA CPU: 0.301 s mean ($p_{95} = 2.102$ s)**<br>*Clean reqs:* 0.0000 s mean; *Flagged reqs:* 2.381 s mean | Removed mixed mock-vs-live comparisons and ungrounded "4x faster" claim. Disclosed the latency bifurcation between clean pass-throughs ($0.0$ s) and candidate evaluations ($2.381$ s). |
| **Token Cost Footprint** | "~1,200 tokens/req vs 0 tokens (-65% Token Load, 65% cheaper)" | **Live LLM tokens: "Not measured in 942 run"**;<br>LAYA: 0 tokens (local execution) | Live LLM tokens were not logged in the 942 CSV. Speculative cost claims ("65% cheaper") removed. |
| **LAYA Defect Discards** | Characterized as "False Negatives" | **Characterized neutrally as "Discards" (>97% discarded)** | Without human ground truth on the 942 corpus, whether discarded candidates were genuine defects or false alarms is unknown. |
| **Threshold Sweep Analysis** | "Calibrating $\tau \approx 0.20$ is mathematically required" | **"Exploratory Sweep, Not Validated"** over the 125 candidate defects ($\tau \in [0.10, 0.50]$) | Persisted exact LAYA probabilities into `full_942_comparison_results_with_probs.csv`. Stated that $\tau$ was exploratory on a single run without cross-validation splits. |
| **Case Study 5.1 (`REQ-ONEM-03`)** | Contradicted 942 table (case said LLM discarded 1 flaw, table said LLM discarded 0) | **Source clarified as `sample_comparison.csv`** (a dedicated contextual run with glossary); reconciled table and case | Table and text now match raw CSV records identically. Automated unit test added to verify consistency. |
| **Case Study 5.2 (`REQ-FROG-01`)** | Presented without noting LAYA failure to detect flaw | **Explicitly documented as an unrefined pass / missed defect for LAYA** | LAYA assigned $P = 0.184 < 0.25$, filtering out "quickly" and failing to match historical human revision in release. |
| **Provenance of 250 Dataset** | Referred to as "Human Gold" | **Identified as Synthesized Balanced Evaluation Set** | Fully disclosed provenance: created via `build_gold_250_dataset.py` with hand-crafted ISO violations, not pre-existing multi-annotator external gold standard. |
| **Report Tone & Conclusions** | Assertive / promotional ("conclusively proves", "never hallucinate", "absolute 100%") | **Neutral, academic, hedged statements** | Removed non-empirical absolutes; added formal "Threats to Validity & Study Limitations" section. |

---

## 2. Checks Executed & Verification Status

| Check Description | Target Files | Verification Method | Status |
| :--- | :--- | :--- | :---: |
| Clean vs. Flagged Count Split | `full_942_comparison_results.csv` | Exact count of rows with `l1_shortcomings_count == 0` vs `> 0` | **PASS (823 Clean, 119 Flagged)** |
| Flagged Candidate Confusion Matrix | `full_942_comparison_results.csv` | Cross-tabulation of LLM retained vs LAYA retained on $n=119$ | **PASS (3 Both, 116 LLM-only, 0 LAYA-only, 0 Both-disc)** |
| Cohen's Kappa Implementation | `generate_rigorous_report.py` | Unit test vs standard definition formula | **PASS ($\kappa = 0.0000$)** |
| Layer 4 Mutually Retained Concordance | `full_942_comparison_results.csv` | Filter for rows where both retained defects ($k=3$) and verify L4 verdicts | **PASS (0 of 3 agreed, 0.0%)** |
| Latency Distribution & $p_{95}$ Analysis | `full_942_comparison_results.csv` | Compute mean, median, 95th-percentile, and clean vs. flagged breakdown | **PASS (Clean: 0.0000s, Flagged: 2.381s, $p_{95} = 2.102$s)** |
| Probability Persistence | `full_942_comparison_results_with_probs.csv` | Verified exact probabilities persisted for all 125 candidate defects | **PASS (Persisted)** |
| Case Study Automated Consistency Check | `sample_comparison.csv` | Assert statements in `test_report_metrics.py` matching exact row values | **PASS (Both REQ-ONEM-03 and REQ-FROG-01 verified)** |
| Unit Test Suite Execution | `test_report_metrics.py` | Ran 7 automated unit tests via `unittest` runner | **PASS (7/7 tests passed in 0.171s)** |
