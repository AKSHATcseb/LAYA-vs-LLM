import glob
import json

files = glob.glob(r"E:\sem 7\SQAM_Project_Code\results\raw\pilot\*.json")
for f in files[:5]:
    with open(f, "r", encoding="utf-8") as fp:
        d = json.load(fp)
    l1 = d.get("layer1") or {}
    scs = l1.get("shortcomings", [])
    print(f"{d['req_id']} ({d['project']}): {len(scs)} shortcomings")
    for sc in scs:
        print(f"   [{sc.get('attribute')}] excerpt: '{sc.get('problematic_excerpt')}' | explanation: {sc.get('explanation')[:60]}")
