import glob
import json

files = glob.glob(r"E:\sem 7\SQAM_Project_Code\results\raw\pilot\*.json")
for f in files:
    with open(f, "r", encoding="utf-8") as fp:
        d = json.load(fp)
    l2 = d.get("layer2") or {}
    evals = l2.get("evaluations", [])
    if evals:
        print(f"{d['req_id']}: evals={len(evals)}")
        for ev in evals[:2]:
            print(f"   status: {ev.get('status')} | reasoning: {ev.get('context_reasoning')[:80]}")
        break
