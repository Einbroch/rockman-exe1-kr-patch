"""Build 8x16-cell Hangul glyphs from a 16px pixel TTF in the fonts folder.

The game draws every character into one 8x16 cell (dialogue 20 cells/line,
chip names 8 cells, descriptions 10 cells x 3 lines), so a syllable must fit
7 ink columns plus one blank column, like the original kana.

The source font is rendered at its native 16px size (crisp 1px strokes) and
then narrowed column by column: the adjacent pair of columns that differ the
least is OR-merged until the ink fits.  Horizontal-only columns are identical
and merge first, so vertical strokes keep their spacing as long as possible.
Rows are kept as rendered (13-14 ink rows, like the original 12-13).
"""
from __future__ import annotations

from functools import lru_cache

from PIL import Image, ImageDraw, ImageFont

FONT_DIR = "D:/Games/Kor Patch/CLude/폰트/"
FONTS = {
    "neo": FONT_DIR + "Neo둥근모 Pro/NeoDunggeunmoPro-Regular.ttf",
    "hbios": FONT_DIR + "HBIOS-SYS/HBIOS-SYS.ttf",
}

INK_W = 7      # ink columns; column 7 stays blank as letter spacing
CELL_H = 16


@lru_cache(maxsize=None)
def _font(name: str, size: int):
    return ImageFont.truetype(FONTS[name], size)


def render_bitmap(ch: str, name: str = "neo", size: int = 16) -> list[list[int]]:
    """Return rows x cols bitmap (1=ink) of ch rendered at native size, 16 rows."""
    f = _font(name, size)
    img = Image.new("L", (size * 2, size + 4), 0)
    ImageDraw.Draw(img).text((0, 0), ch, fill=255, font=f)
    w, h = img.size
    px = img.load()
    bm = [[1 if px[x, y] >= 128 else 0 for x in range(w)] for y in range(h)]
    return bm


def columns(bm):
    return [tuple(row[x] for row in bm) for x in range(len(bm[0]))]


def squeeze(cols: list[tuple], target: int) -> list[tuple]:
    cols = list(cols)
    while len(cols) > target:
        best = None
        for i in range(len(cols) - 1):
            a, b = cols[i], cols[i + 1]
            diff = sum(x != y for x, y in zip(a, b))
            # prefer merging columns that are both sparse (horizontal strokes)
            key = (diff, sum(a) + sum(b))
            if best is None or key < best[0]:
                best = (key, i)
        i = best[1]
        merged = tuple(x | y for x, y in zip(cols[i], cols[i + 1]))
        cols[i:i + 2] = [merged]
    return cols


def hangul_cell(ch: str, name: str = "neo", size: int = 16, top: int = 1) -> list[list[int]]:
    """8x16 cell, 1=ink.  Ink trimmed to its horizontal extent, squeezed to INK_W."""
    bm = render_bitmap(ch, name, size)
    cols = columns(bm)
    xs = [i for i, c in enumerate(cols) if any(c)]
    ys = [y for y in range(len(bm)) if any(bm[y])]
    cell = [[0] * 8 for _ in range(CELL_H)]
    if not xs:
        return cell
    cols = cols[xs[0]:xs[-1] + 1]
    if len(cols) > INK_W:
        cols = squeeze(cols, INK_W)
    # vertical placement: keep the font's own baseline, shifted so the
    # font's em box (rows 0..15) lands at cell rows top..
    y0 = ys[0]
    for x, col in enumerate(cols):
        for y, v in enumerate(col):
            if v:
                yy = y - (1 if size == 16 else 0) + top
                if 0 <= yy < CELL_H:
                    cell[yy][x] = 1
    return cell
