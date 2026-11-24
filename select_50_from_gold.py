"""
select_50_from_gold.py
~~~~~~~~~~~~~~~~~~~~~~~
Applies the exact same stratified sampling algorithm used in SQAM_Project_Code:
- Across all 15 projects (4 from top 5 projects, 3 from the other 10 projects = 50 total)
- Balanced: 25 Defective requirements, 25 Clean / Fully Compliant requirements
- Defective items represent all 4 flaw categories proportionally:
  * Ambiguity (7 items)
  * Non-Singularity (7 items)
  * Incompleteness (6 items)
  * Contextual False-Positive Traps (5 items)
"""

import json
from pathlib import Path
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent
GOLD_CSV = BASE_DIR / "human_gold_benchmark_250.csv"

df = pd.read_csv(GOLD_CSV)
print(f"Loaded {len(df)} requirements from {GOLD_CSV}")

project_counts = df["Project_Origin"].value_counts()
top_5_projects = set(project_counts.head(5).index)

other_projects = sorted([p for p in project_counts.index if p not in top_5_projects])
def_favored_others = set(other_projects[:5])  # 5 get 2 Def, 1 Cln
cln_favored_others = set(other_projects[5:])  # 5 get 1 Def, 2 Cln

selected_indices = set()

# Target category distribution for the 25 defective items:
# Cycle across: 'Ambiguity', 'Non-Singularity', 'Incompleteness', 'Contextual_False_Positive_Trap'
target_cats = ['Ambiguity', 'Non-Singularity', 'Incompleteness', 'Contextual_False_Positive_Trap']
cat_cycle_idx = 0

for p in sorted(df["Project_Origin"].unique()):
    proj_df = df[df["Project_Origin"] == p]
    
    if p in top_5_projects:
        n_def, n_cln = 2, 2
    elif p in def_favored_others:
        n_def, n_cln = 2, 1
    else:
        n_def, n_cln = 1, 2
        
    # Clean selection
    cln_indices = proj_df[proj_df["Has_Defect"] == "NO"].index.tolist()
    step_cln = (len(cln_indices) - 1) / (n_cln - 1) if n_cln > 1 else 0
    chosen_cln = [cln_indices[int(round(i * step_cln))] for i in range(n_cln)] if n_cln > 1 else [cln_indices[0]]
    selected_indices.update(chosen_cln)
    
    # Defective selection cycling across all categories
    def_sub = proj_df[proj_df["Has_Defect"] == "YES"]
    chosen_def = []
    
    for _ in range(n_def):
        desired_cat = target_cats[cat_cycle_idx % len(target_cats)]
        cat_cycle_idx += 1
        
        matches = def_sub[def_sub["Defect_Category"] == desired_cat].index.tolist()
        avail = [m for m in matches if m not in chosen_def]
        if avail:
            chosen_def.append(avail[0])
        else:
            # fallback to any available defective item
            avail_any = [idx for idx in def_sub.index.tolist() if idx not in chosen_def]
            if avail_any:
                chosen_def.append(avail_any[0])
                
    selected_indices.update(chosen_def)

selected_df = df.loc[sorted(list(selected_indices))].copy().reset_index(drop=True)

print(f"\nSuccessfully selected {len(selected_df)} requirements.")
print("Has_Defect distribution:")
print(selected_df["Has_Defect"].value_counts())
print("\nDefect_Category distribution:")
print(selected_df["Defect_Category"].value_counts())
print("\nProject distribution:")
print(selected_df["Project_Origin"].value_counts())

out_csv = BASE_DIR / "gold_sample_50.csv"
out_json = BASE_DIR / "gold_sample_50.json"

selected_df.to_csv(out_csv, index=False)
selected_df.to_json(out_json, orient="records", indent=2)

print(f"\nSaved 50 sample files to:")
print(f"  {out_csv}")
print(f"  {out_json}")
