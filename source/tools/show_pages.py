"""Print pages (text items between page resets) of the scripts that hold the
given string ids, with ids and current Korean, so a page can be rewritten
to fit 3 lines.   usage: show_pages.py sid [sid...]"""
import glob, json, sys
from pathlib import Path
sys.path.insert(0, "tools")
import tpl, layout
strings = json.load(open("translations/strings.json", encoding="utf-8"))
ids = {s["jp"]: s["id"] for s in strings}
ctx = {s["id"]: s["ctx"] for s in strings}
tr = {}
for f in glob.glob("translations/text/*.json"):
    tr.update(json.load(open(f, encoding="utf-8")))
want = set(sys.argv[1:])
done = set()
for sid in sys.argv[1:]:
    arch = ctx[sid].split(":")[0]
    for sc in tpl.parse(Path(f"work/tpl_base/{arch}.tpl")).scripts:
        jps = [it.text for it in sc.items if it.kind == "str"]
        if not any(ids.get(t) == sid for t in jps) or (arch, sc.num) in done:
            continue
        done.add((arch, sc.num))
        print(f"== {arch}:{sc.num}")
        page = []
        for it in sc.items:
            if it.kind == "cmd":
                n = it.lines[0].strip()
                if n in layout.RESET or n == "keyWait":
                    if page: print("   " + " ".join(page))
                    page = []
                    if n != "end": page.append(f"<{n}>")
                elif n in ("printItem", "printChip", "printItemAmount", "option", "space", "wait", "waitSkip", "select"):
                    page.append(f"<{n}>")
                continue
            i = ids.get(it.text)
            if i:
                page.append(f"{i}[{tr.get(i,'').replace(chr(10),'⏎')}]")
        if page: print("   " + " ".join(page))
        break
