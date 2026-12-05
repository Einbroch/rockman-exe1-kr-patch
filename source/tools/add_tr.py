"""Add or revise translations.

  python tools/add_tr.py FILE [INPUT]

INPUT (or stdin) has one "sid korean" per line; ⏎ stands for a newline.
An id that already lives in another batch file is revised there, so every id
keeps exactly one owner file.
"""
import json
import sys
from pathlib import Path

out = Path(sys.argv[1])
src = (Path(sys.argv[2]).read_text(encoding="utf-8") if len(sys.argv) > 2
       else sys.stdin.buffer.read().decode("utf-8"))
new = {}
for ln in src.splitlines():
    if not ln.strip():
        continue
    sid, ko = ln.split("\t", 1) if "\t" in ln else ln.split(" ", 1)
    new[sid.strip()] = ko.replace("⏎", "\n")

files = {p: json.loads(p.read_text(encoding="utf-8")) for p in out.parent.glob("*.json")}
files.setdefault(out, {})
revised = 0
for sid, ko in new.items():
    owner = next((p for p, d in files.items() if sid in d), out)
    revised += owner != out or sid in files[out]
    files[owner][sid] = ko
for p, d in files.items():
    p.write_text(json.dumps(d, ensure_ascii=False, indent=0), encoding="utf-8")
print(out.name, len(files[out]), "entries;", len(new), "given,", revised, "revisions")
