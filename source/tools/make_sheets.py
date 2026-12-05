"""Freeze the source string list and print translation worksheets.

  python tools/make_sheets.py freeze     -> translations/strings.json (once)
  python tools/make_sheets.py sheet N M  -> worksheet for ids N..M (stdout)
  python tools/make_sheets.py todo       -> ids still untranslated

strings.json is the stable id -> Japanese map; translation files in
translations/text/*.json are {id: korean}.  Order: name tables first, then
system/menu archives, then all other archives by address, so a batch is a
contiguous stretch of the game's own data.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tpl  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
TPL = ROOT / "work/tpl_base"
STRINGS = ROOT / "translations/strings.json"
TR_DIR = ROOT / "translations/text"

FIRST = ["69B6D4", "69DEB4", "69C3D8", "7BE828", "7C3C10", "7BF3DC", "7C42B4", "640014"]
SKIP = {"64015C", "6E941C", "6FCCB0", "7178CC"}


def freeze():
    if STRINGS.exists():
        raise SystemExit("strings.json already frozen")
    names = [p.stem for p in sorted(TPL.glob("*.tpl"))]
    order = FIRST + [n for n in names if n not in FIRST and n not in SKIP]
    seen = {}
    out = []
    for name in order:
        ar = tpl.parse(TPL / f"{name}.tpl")
        for sc in ar.scripts:
            speaker = "-"
            for k, it in enumerate(sc.items):
                if it.kind == "cmd":
                    n = it.lines[0].strip()
                    if n == "mugshotShow":
                        for ln in it.lines[1:]:
                            if ln.strip().startswith("mugshot ="):
                                speaker = ln.split("=", 1)[1].strip()
                    elif n == "mugshotHide":
                        speaker = "-"
                    continue
                if not tpl.has_jp(it.text):
                    continue
                ctx = f"{name}:{sc.num}"
                if it.text in seen:
                    out[seen[it.text]]["n"] += 1
                    continue
                seen[it.text] = len(out)
                width = max(len(s) for s in it.text.split("\n"))
                out.append({"id": "s%05d" % (len(out) + 1), "jp": it.text, "ctx": ctx,
                            "db": "dlg" if sc.db == "mmbn1" else f"blit{width}",
                            "who": speaker, "n": 1})
    STRINGS.write_text(json.dumps(out, ensure_ascii=False, indent=0), encoding="utf-8")
    print(len(out), "strings")


def done_ids():
    d = set()
    for f in TR_DIR.glob("*.json"):
        d |= set(json.loads(f.read_text(encoding="utf-8")))
    return d


def sheet(lo, hi):
    strings = json.loads(STRINGS.read_text(encoding="utf-8"))
    done = done_ids()
    for s in strings[lo - 1:hi]:
        mark = "" if s["id"] not in done else "(done) "
        t = s["jp"].replace("\n", "⏎")
        print(f'{s["id"]} [{s["ctx"]} {s["db"]} {s["who"]}] {mark}{t}')


def todo():
    strings = json.loads(STRINGS.read_text(encoding="utf-8"))
    done = done_ids()
    left = [s for s in strings if s["id"] not in done]
    print(len(left), "untranslated of", len(strings),
          "chars", sum(len(s["jp"]) for s in left))
    if left:
        print("first:", left[0]["id"])


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "freeze":
        freeze()
    elif cmd == "sheet":
        sheet(int(sys.argv[2]), int(sys.argv[3]))
    elif cmd == "todo":
        todo()
