import csv
from collections import defaultdict

by_proj = defaultdict(lambda: {"total": 0, "l1": 0, "llm_kept": 0, "laya_kept": 0, "agree": 0})
with open("full_942_comparison_results.csv", encoding="utf-8") as f:
    for r in csv.DictReader(f):
        p = r["project_name"]
        by_proj[p]["total"] += 1
        by_proj[p]["l1"] += int(r["l1_shortcomings_count"])
        by_proj[p]["llm_kept"] += int(r["llm_l2_retained"])
        by_proj[p]["laya_kept"] += int(r["laya_l2_retained"])
        if r["l2_agreement"] == "True":
            by_proj[p]["agree"] += 1

print(f"{'Project':<35} | {'Reqs':>5} | {'L1 Def':>6} | {'LLM Kept':>8} | {'LAYA Kept':>9} | {'L2 Agree':>8}")
print("-" * 82)
tot_reqs = tot_l1 = tot_llm = tot_laya = tot_agr = 0
for p, s in by_proj.items():
    pct = (s["agree"] / s["total"]) * 100
    tot_reqs += s["total"]
    tot_l1 += s["l1"]
    tot_llm += s["llm_kept"]
    tot_laya += s["laya_kept"]
    tot_agr += s["agree"]
    print(f"{p:<35} | {s['total']:>5} | {s['l1']:>6} | {s['llm_kept']:>8} | {s['laya_kept']:>9} | {pct:>7.1f}%")

print("=" * 82)
overall_pct = (tot_agr / tot_reqs) * 100
print(f"{'OVERALL TOTAL / AVERAGE':<35} | {tot_reqs:>5} | {tot_l1:>6} | {tot_llm:>8} | {tot_laya:>9} | {overall_pct:>7.1f}%")
