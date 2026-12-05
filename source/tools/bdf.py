"""Tiny BDF reader: returns {codepoint: (bbx_w, bbx_h, xoff, yoff, dwidth, rows)}.

rows is a list of ints, MSB-first per row, width bbx_w.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

GALMURI = Path("D:/Games/Kor Patch/CLude/폰트/Galmuri-v2.24.29")


@lru_cache(maxsize=None)
def load(path: str):
    glyphs = {}
    ascent = None
    cur = None
    lines = Path(path).read_text(encoding="utf-8", errors="replace").splitlines()
    i = 0
    while i < len(lines):
        ln = lines[i]
        if ln.startswith("FONT_ASCENT"):
            ascent = int(ln.split()[1])
        elif ln.startswith("STARTCHAR"):
            cur = {}
        elif ln.startswith("ENCODING") and cur is not None:
            cur["cp"] = int(ln.split()[1])
        elif ln.startswith("DWIDTH") and cur is not None:
            cur["dw"] = int(ln.split()[1])
        elif ln.startswith("BBX") and cur is not None:
            w, h, xo, yo = map(int, ln.split()[1:5])
            cur["bbx"] = (w, h, xo, yo)
        elif ln == "BITMAP" and cur is not None:
            w, h, xo, yo = cur["bbx"]
            rows = []
            for k in range(h):
                hexs = lines[i + 1 + k].strip()
                v = int(hexs, 16) if hexs else 0
                nbits = len(hexs) * 4
                rows.append(v >> (nbits - w) if nbits >= w else v << (w - nbits))
            glyphs[cur["cp"]] = (w, h, xo, yo, cur.get("dw", w), rows)
            i += h
            cur = None
        i += 1
    return glyphs, ascent


def bitmap(path: str, ch: str):
    """Return (pixels[y][x], ascent, xoff, yoff, dwidth) for ch."""
    g, asc = load(path)
    w, h, xo, yo, dw, rows = g[ord(ch)]
    px = [[(r >> (w - 1 - x)) & 1 for x in range(w)] for r in rows]
    return px, asc, xo, yo, dw
