"""Dialogue box layout: measure, wrap and paginate script text.

The dialogue engine (0x0801363E) has 60 glyph slots and lays a page out as
3 lines of 20 cells (tilemap column = cell + 8).  Every cell is 8px; a Korean
syllable takes two cells (16x16 glyph), everything else one.

Only scripts of database `mmbn1` go through the dialogue engine.  `mmbn1s`
scripts are single strings drawn by the string blitter into a fixed number
of cells (one cell per character, Korean included); they are not wrapped
here, only measured by the gate.

The simulation walks a script's items in order.  It is linear (jumps are not
followed), which matches how pages are laid out in practice: each page is
opened by msgOpen/clearMsg and filled by the strings that follow.
"""
from __future__ import annotations

from charmap import is_hangul

COLS = 20
LINES = 3

RESET = {"clearMsg", "msgOpen", "msgOpenQuick", "msgClose", "msgCloseQuick", "end",
         "waitHold"}
MENU = {"option", "select", "passcodeStart"}

# printed widths of inline value commands (cells); names are measured by the
# caller and passed in name_width.
VALUE_WIDTH = {"printCode": 1, "printItemAmount": 2, "printChipCodeAmount": 2,
               "printZenny": 6}


def dlg_width(s: str) -> int:
    return sum(2 if is_hangul(c) else 1 for c in s)


def cmd_name(item) -> str:
    return item.lines[0].strip()


def cmd_param(item, key: str):
    for ln in item.lines[1:]:
        k, _, v = ln.strip().partition(" = ")
        if k == key:
            return v
    return None


HINT = None
NAMES = {"printItem": ([], 8), "printChip": ([], 8)}   # filled by the build


def set_names(kind: str, widths: list[int]):
    real = [w for w in widths if w > 0]
    NAMES[kind] = (widths, max(real) if real else 8)


def inline_width(item, name_width: int | None = None) -> int:
    n = cmd_name(item)
    if n in ("printItem", "printChip") and name_width is None:
        widths, mx = NAMES[n]
        buf = int(cmd_param(item, "buffer") or 0)
        idx = int(cmd_param(item, "item" if n == "printItem" else "chip") or 0)
        if buf == 0 and idx < len(widths):
            return widths[idx]
        if HINT and n == "printItem":
            return max(widths[i] for i in HINT)
        return mx
    if n == "space":
        return int(cmd_param(item, "count") or 0)
    if n in ("printItem", "printChip"):
        return name_width
    if n == "printBuffer":
        return int(cmd_param(item, "minLength") or 0) or 5
    return VALUE_WIDTH.get(n, 0)


class Page:
    def __init__(self):
        self.col = 0
        self.line = 0
        self.menu = False
        self.max_col = 0
        self.max_line = 0
        self.dead = False

    def reset(self):
        self.__init__()


def measure_script(script, width=dlg_width, name_width=16):
    """Yield (item_index, problem) for every overflow in the script."""
    p = Page()
    for i, it in enumerate(script.items):
        if it.kind == "cmd":
            n = cmd_name(it)
            if n in RESET or (n == "select" and cmd_param(it, "clear") == "true"):
                p.reset()
                if n in ("end", "waitHold"):
                    p.dead = True
            elif n in MENU:
                p.menu = True
            elif n == "spaceLeft":
                p.col = max(p.col, int(cmd_param(it, "count") or 0))
            else:
                p.col += inline_width(it, name_width)
                if p.col > COLS:
                    yield i, f"line {p.line + 1} reaches {p.col} cells after {n}"
            continue
        if p.dead and not it.text.strip():
            continue          # filler after end/waitHold is never printed
        for seg_i, seg in enumerate(it.text.split("\n")):
            if seg_i:
                p.line += 1
                p.col = 0
            p.col += width(seg)
            if p.col > COLS:
                yield i, f"line {p.line + 1} is {p.col} cells: {seg!r}"
            if p.line >= LINES and seg:
                yield i, f"text on line {p.line + 1} (box has {LINES})"


# ---------------------------------------------------------------- wrapping

def wrap_words(text: str, start_col: int, cols: int = COLS) -> list[str]:
    """Greedy word wrap of one paragraph; first line starts at start_col."""
    lines = []
    cur = ""
    col = start_col
    for word in text.split(" "):
        w = dlg_width(word)
        if cur == "" and col == start_col:
            sep = 0
        else:
            sep = 1
        if col + sep + w <= cols:
            cur += (" " if sep else "") + word
            col += sep + w
        else:
            lines.append(cur)
            if w > cols:
                raise ValueError(f"word wider than the box: {word!r}")
            cur, col = word, w
    lines.append(cur)
    return lines


def wrap_text(text: str, start_col: int = 0, cols: int = COLS) -> list[str]:
    """Wrap text keeping its explicit newlines; returns the list of lines."""
    out = []
    for k, para in enumerate(text.split("\n")):
        out += wrap_words(para, start_col if k == 0 else 0, cols)
    return out
