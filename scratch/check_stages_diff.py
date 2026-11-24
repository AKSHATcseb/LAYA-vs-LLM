import pandas as pd

df = pd.read_csv("results_50_llm_vs_laya.csv")
print("Top 10 rows:")
print(df[["req_id", "l1_shortcomings_count", "llm_retained_count", "laya_retained_count_tau25", "llm_l4_verdict", "laya_l4_verdict"]].head(10).to_string())

print("\nLayer 4 comparison on items where LLM produced a rewrite:")
llm_rewritten = df[df["llm_sent_to_stage3"] == True]
print(f"Total requirements rewritten by LLM: {len(llm_rewritten)}")
print(pd.crosstab(llm_rewritten["llm_l4_verdict"], llm_rewritten["laya_l4_verdict"]))
