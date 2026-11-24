import os, json, pandas as pd

base = os.path.dirname(__file__)
csv_path = os.path.join(base, 'full_942_comparison_results.csv')
df = pd.read_csv(csv_path)

# Find Vital Anomaly or REQ-ONEM-03
va = df[df['v_n_original'].astype(str).str.contains('Vital Anomaly|supervisor within 2 seconds', case=False)]
print("Vital anomaly search in full_942_comparison_results.csv:")
for idx, r in va.iterrows():
    print(r.to_dict())

# Find FROG-01 or quickly recalculate
fr = df[df['v_n_original'].astype(str).str.contains('quickly recalculate|obstacle is detected', case=False)]
print("\nQuickly recalculate search in full_942_comparison_results.csv:")
for idx, r in fr.iterrows():
    print(r.to_dict())

# Check sample benchmark json or benchmark_15_projects.json or others
for fname in ['sample_benchmark.json', 'benchmark_15_projects.json', 'benchmark_942_corpus.json', 'sample_comparison.csv', 'llm_vs_laya_comparison.csv']:
    fpath = os.path.join(base, fname)
    if not os.path.exists(fpath): continue
    try:
        with open(fpath, 'r', encoding='utf-8', errors='ignore') as f:
            content = f.read()
            print(f"\n{fname}: size={len(content)}")
            if 'Vital Anomaly' in content:
                print(f"  -> 'Vital Anomaly' FOUND in {fname}")
            if 'quickly recalculate' in content:
                print(f"  -> 'quickly recalculate' FOUND in {fname}")
    except Exception as e:
        print(f"Error reading {fname}: {e}")
