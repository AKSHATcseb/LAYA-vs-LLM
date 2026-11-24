import pandas as pd
import os

csv_path = os.path.join(os.path.dirname(__file__), 'full_942_comparison_results.csv')
df = pd.read_csv(csv_path)
print("Total rows:", len(df))

# Search for REQ-ONEM-03 or similar
onem3 = df[df['pair_id'].astype(str).str.contains('ONEM', case=False)]
print("ONEM items count:", len(onem3))
for idx, r in onem3.iterrows():
    if '3' in str(r['pair_id']) or r['l1_shortcomings_count'] > 0:
        print(f"ID={r['pair_id']} | L1={r['l1_shortcomings_count']} | LLM_ret={r['llm_l2_retained']} | LAYA_ret={r['laya_l2_retained']} | Text={r['v_n_original'][:50]}")

# Search for REQ-FROG-01 or similar
frog1 = df[df['pair_id'].astype(str).str.contains('FROG', case=False)]
print("\nFROG items count:", len(frog1))
for idx, r in frog1.iterrows():
    if '1' in str(r['pair_id']) or r['l1_shortcomings_count'] > 0:
        print(f"ID={r['pair_id']} | L1={r['l1_shortcomings_count']} | LLM_ret={r['llm_l2_retained']} | LAYA_ret={r['laya_l2_retained']} | Text={r['v_n_original'][:50]}")

print("\n--- Correspondence ---")
print("LLM Correspondence:\n", df['llm_correspondence'].value_counts(dropna=False))
print("LAYA Correspondence:\n", df['laya_correspondence'].value_counts(dropna=False))

print("\n--- Latency summary ---")
print("LLM latency (s):", df['llm_latency_sec'].describe().to_dict())
print("LAYA latency (s):", df['laya_latency_sec'].describe().to_dict())
