"""List the string ids involved in each layout problem (work/problems.txt)."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import tpl
ROOT = Path(__file__).resolve().parent.parent
ids = {s["jp"]: s["id"] for s in json.loads((ROOT/"translations/strings.json").read_text(encoding="utf-8"))}
tr = {}
for f in (ROOT/"translations/text").glob("*.json"):
    tr.update(json.loads(f.read_text(encoding="utf-8")))
seen = set()
for ln in (ROOT/"work/problems.txt").read_text(encoding="utf-8").splitlines():
    arch, num = ln.split(":")[0], int(ln.split(":")[1])
    if (arch, num) in seen: continue
    seen.add((arch, num))
    sc = next(s for s in tpl.parse(ROOT/f"work/tpl_base/{arch}.tpl").scripts if s.num == num)
    out = []
    for it in sc.items:
        if it.kind == "str" and it.text in ids:
            sid = ids[it.text]
            out.append(f"{sid}={tr.get(sid,'?')!r}")
        elif it.kind == "cmd" and it.lines[0].strip() in ("option","printItem","printChip","printItemAmount","space","spaceLeft","select"):
            out.append("<"+it.lines[0].strip()+">")
    print(f"{arch}:{num} | " + " ".join(out))
