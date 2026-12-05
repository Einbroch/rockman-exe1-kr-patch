"""List string ids whose Korean overflows an auto-advancing page (work/problems.txt)."""
import ast, glob, json
ids = {s["jp"]: s["id"] for s in json.load(open("translations/strings.json", encoding="utf-8"))}
tr = {}
for f in glob.glob("translations/text/*.json"):
    tr.update(json.load(open(f, encoding="utf-8")))
seen = set()
for ln in open("work/problems.txt", encoding="utf-8"):
    if " | " not in ln:
        print("OTHER", ln.strip()); continue
    jp = ast.literal_eval(ln.split(" | ", 1)[1].strip())
    sid = ids.get(jp)
    if sid in seen:
        continue
    seen.add(sid)
    print(sid, ln.split(":")[0], "KO:", tr.get(sid, "").replace("\n", "⏎"), "| JP:", jp.replace("\n", "⏎"))
