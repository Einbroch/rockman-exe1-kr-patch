"""Minimal reader/writer for TextPet .tpl files (EXE1).

A tpl file is a list of scripts; each script is a list of elements that are
either commands (name + indented parameters) or strings ("..." or triple-quoted
blocks).  We keep every line verbatim and only expose the string elements so
that translation can replace them without touching commands.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

SCRIPT_RE = re.compile(r"^script (\d+) (\S+) \{$")


@dataclass
class Item:
    kind: str            # "cmd" or "str"
    lines: list[str]     # raw lines (cmd) ; for str: decoded text value
    text: str = ""       # for str
    orig: str = ""       # text as parsed
    raw: list[str] = field(default_factory=list)  # original lines for str


@dataclass
class Script:
    num: int
    db: str
    items: list[Item] = field(default_factory=list)


@dataclass
class Archive:
    header: list[str]
    scripts: list[Script]


def unescape(s: str) -> str:
    out = []
    i = 0
    while i < len(s):
        c = s[i]
        if c == "\\" and i + 1 < len(s):
            n = s[i + 1]
            out.append({"n": "\n", '"': '"', "\\": "\\"}.get(n, "\\" + n))
            i += 2
        else:
            out.append(c)
            i += 1
    return "".join(out)


def escape(s: str) -> str:
    return s.replace("\\", "\\\\").replace('"', '\\"')


def parse(path: Path) -> Archive:
    lines = path.read_text(encoding="utf-8-sig").split("\n")
    header = []
    i = 0
    while i < len(lines) and not SCRIPT_RE.match(lines[i]):
        header.append(lines[i])
        i += 1
    scripts = []
    while i < len(lines):
        m = SCRIPT_RE.match(lines[i])
        if not m:
            if lines[i].strip():
                raise ValueError(f"{path}:{i+1}: unexpected {lines[i]!r}")
            i += 1
            continue
        sc = Script(int(m.group(1)), m.group(2))
        i += 1
        while lines[i] != "}":
            ln = lines[i]
            if ln == '\t"""':
                j = i + 1
                body = []
                while lines[j] != '\t"""':
                    body.append(lines[j][1:] if lines[j].startswith("\t") else lines[j])
                    j += 1
                t = unescape("\n".join(body))
                sc.items.append(Item("str", [], t, t, lines[i:j + 1]))
                i = j + 1
            elif ln.startswith('\t"'):
                assert ln.endswith('"'), (path, i, ln)
                t = unescape(ln[2:-1])
                sc.items.append(Item("str", [], t, t, [ln]))
                i += 1
            elif ln.startswith("\t\t"):
                sc.items[-1].lines.append(ln)
                i += 1
            elif ln.startswith("\t"):
                sc.items.append(Item("cmd", [ln]))
                i += 1
            else:
                raise ValueError(f"{path}:{i+1}: bad line {ln!r}")
        scripts.append(sc)
        i += 1
    return Archive(header, scripts)


def dump(ar: Archive) -> str:
    out = list(ar.header)
    for sc in ar.scripts:
        out.append(f"script {sc.num} {sc.db} {{")
        for it in sc.items:
            if it.kind == "cmd":
                out.extend(it.lines)
            elif it.text == it.orig and it.raw:
                out.extend(it.raw)
            elif "\n" in it.text:
                out.append('\t"""')
                for ln in it.text.split("\n"):
                    out.append("\t" + escape(ln))
                out.append('\t"""')
            else:
                out.append('\t"' + escape(it.text) + '"')
        out.append("}")
    out.append("")
    return "\n".join(out)


JP_RE = re.compile(r"[぀-ヿ一-鿿]")


def has_jp(s: str) -> bool:
    return bool(JP_RE.search(s))
