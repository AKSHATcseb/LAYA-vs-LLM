"""
test_report_metrics.py
~~~~~~~~~~~~~~~~~~~~~~~
Unit tests for report metrics and statistical functions:
1. Agreement on flagged-only candidates vs. all-requirements
2. Cohen's Kappa implementation
3. Bootstrap confidence intervals
4. Automated case-study consistency checks against raw data records
"""

import os
import unittest
import numpy as np
import pandas as pd
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
from generate_rigorous_report import cohen_kappa, bootstrap_ci


class TestReportMetrics(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.raw_942_path = BASE_DIR / "full_942_comparison_results_with_probs.csv"
        if not cls.raw_942_path.exists():
            cls.raw_942_path = BASE_DIR / "full_942_comparison_results.csv"
        cls.df_942 = pd.read_csv(cls.raw_942_path)

        cls.sample_path = BASE_DIR / "sample_comparison.csv"
        cls.df_sample = pd.read_csv(cls.sample_path)

    def test_total_and_clean_counts(self):
        """Verify total rows, clean rows, and flagged rows exactly match the dataset."""
        total = len(self.df_942)
        clean = int((self.df_942["l1_shortcomings_count"] == 0).sum())
        flagged = int((self.df_942["l1_shortcomings_count"] > 0).sum())

        self.assertEqual(total, 942)
        self.assertEqual(clean, 823)
        self.assertEqual(flagged, 119)
        self.assertEqual(clean + flagged, 942)

    def test_flagged_only_agreement_and_confusion_matrix(self):
        """Verify agreement on flagged-only candidates matches 3/119 (2.52%)."""
        flagged_df = self.df_942[self.df_942["l1_shortcomings_count"] > 0]
        y_llm = (flagged_df["llm_l2_retained"] > 0).astype(int)
        y_laya = (flagged_df["laya_l2_retained"] > 0).astype(int)

        both_kept = int(((y_llm == 1) & (y_laya == 1)).sum())
        llm_kept_laya_disc = int(((y_llm == 1) & (y_laya == 0)).sum())
        llm_disc_laya_kept = int(((y_llm == 0) & (y_laya == 1)).sum())
        both_disc = int(((y_llm == 0) & (y_laya == 0)).sum())

        self.assertEqual(both_kept, 3)
        self.assertEqual(llm_kept_laya_disc, 116)
        self.assertEqual(llm_disc_laya_kept, 0)
        self.assertEqual(both_disc, 0)

        flagged_agree = both_kept + both_disc
        self.assertEqual(flagged_agree, 3)
        self.assertAlmostEqual(flagged_agree / len(flagged_df), 3 / 119, places=4)

    def test_cohen_kappa_computation(self):
        """Verify Cohen's kappa computation behaves correctly."""
        # Perfectly aligned arrays
        k_perfect = cohen_kappa([1, 0, 1, 0], [1, 0, 1, 0])
        self.assertAlmostEqual(k_perfect, 1.0, places=4)

        # Baseline with zero variance on one side
        flagged_df = self.df_942[self.df_942["l1_shortcomings_count"] > 0]
        y_llm = (flagged_df["llm_l2_retained"] > 0).astype(int)
        y_laya = (flagged_df["laya_l2_retained"] > 0).astype(int)
        k_flagged = cohen_kappa(y_llm, y_laya)
        self.assertAlmostEqual(k_flagged, 0.0, places=4)

    def test_bootstrap_confidence_interval(self):
        """Verify bootstrap confidence interval produces sensible bounds."""
        flagged_df = self.df_942[self.df_942["l1_shortcomings_count"] > 0]
        low, high = bootstrap_ci(
            lambda d: np.mean((d["llm_l2_retained"] > 0) == (d["laya_l2_retained"] > 0)),
            flagged_df,
            n_boot=500,
            seed=42,
        )
        self.assertGreaterEqual(low, 0.0)
        self.assertLessEqual(high, 0.10)
        self.assertLessEqual(low, high)

    def test_case_study_consistency_req_onem_03(self):
        """Case 5.1 (REQ-ONEM-03): Check exact consistency in sample_comparison.csv."""
        matches = self.df_sample[self.df_sample["pair_id"] == "REQ-ONEM-03"]
        self.assertEqual(len(matches), 1, "REQ-ONEM-03 must exist in sample_comparison.csv")
        row = matches.iloc[0]

        # LLM discarded the flaw, LAYA retained it
        self.assertEqual(row["llm_l2_retained"], 0)
        self.assertEqual(row["llm_l2_discarded"], 1)
        self.assertEqual(row["laya_l2_retained"], 1)
        self.assertEqual(row["laya_l2_discarded"], 0)
        self.assertFalse(row["l2_agreement"])

    def test_case_study_consistency_req_frog_01(self):
        """Case 5.2 (REQ-FROG-01): Check exact consistency in sample_comparison.csv."""
        matches = self.df_sample[self.df_sample["pair_id"] == "REQ-FROG-01"]
        self.assertEqual(len(matches), 1, "REQ-FROG-01 must exist in sample_comparison.csv")
        row = matches.iloc[0]

        # LLM retained and matched release; LAYA discarded and did not match
        self.assertEqual(row["llm_l2_retained"], 1)
        self.assertEqual(row["laya_l2_retained"], 0)
        self.assertEqual(row["llm_correspondence"], "Matched")
        self.assertEqual(row["laya_correspondence"], "Not Matched")

    def test_layer4_mutually_retained_agreement(self):
        """Verify that L4 agreement on mutually retained candidates is 0 of 3 (0.0%)."""
        retained_both = self.df_942[(self.df_942["llm_l2_retained"] > 0) & (self.df_942["laya_l2_retained"] > 0)]
        self.assertEqual(len(retained_both), 3)

        for idx, r in retained_both.iterrows():
            self.assertEqual(r["llm_l4_verdict"], "validated")
            self.assertEqual(r["laya_l4_verdict"], "rejected")
            self.assertFalse(r["l4_agreement"])


if __name__ == "__main__":
    unittest.main()
