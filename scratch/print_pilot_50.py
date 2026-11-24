import json
from pathlib import Path

manifest_path = Path(r"E:\sem 7\SQAM_Project_Code\results\sample_manifest.json")
with open(manifest_path, "r", encoding="utf-8") as f:
    manifest = json.load(f)

pilot = [r for r in manifest["requirements"] if r.get("is_pilot_sample")]
print(f"Total pilot requirements: {len(pilot)}")
for i, r in enumerate(pilot, 1):
    txt = r["requirement_text"].replace("\n", " ").strip()
    if len(txt) > 80:
        txt = txt[:77] + "..."
    print(f"{i:2d}. [{r['project']}] {r['req_id']}: \"{txt}\"")
