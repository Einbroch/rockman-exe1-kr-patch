"""Glyph banks for the Korean build.

  dialogue bank  128 B / syllable: Neo Dunggeunmo Pro at its native 16px,
                 left half then right half, each an 8x16 record in bank A's
                 format (two 8x8 4bpp tiles, top then bottom; bg 1, ink 3).
                 Ink rows end at row 14 like the original kana.
  small bank     64 B / syllable: one 8x16 record, bank A format.  Used by
                 the string blitter (chip names, descriptions, menus),
                 whose fields are a fixed number of 8px cells.
  bold bank      64 B / syllable: bank B format (bg 0, ink 3, outline 2),
                 for the battle chip-name strips.
  Both blitter banks take their Hangul from the 8x16 glyph sets in
  art/blitter_hangul_a.bin (bank A format) and art/blitter_hangul_b.bin
  (bank B format): 2,350 records of 64 bytes in KS X 1001 order.  A
  syllable outside KS X 1001 falls back to Galmuri7.
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

import bdf

NEO = "D:/Games/Kor Patch/CLude/폰트/Neo둥근모 Pro/NeoDunggeunmoPro-Regular.ttf"
G7 = str(bdf.GALMURI / "Galmuri7.bdf")

_neo = ImageFont.truetype(NEO, 16)


def encode_cell(px) -> bytes:
    """px[16][8] nibble values -> 64 bytes (tile top, tile bottom)."""
    out = bytearray()
    for t in range(2):
        for y in range(8):
            row = px[t * 8 + y]
            for x in range(0, 8, 2):
                out.append((row[x] & 15) | ((row[x + 1] & 15) << 4))
    return bytes(out)


def neo_bitmap(ch: str):
    img = Image.new("L", (24, 20), 0)
    ImageDraw.Draw(img).text((0, 0), ch, fill=255, font=_neo)
    p = img.load()
    return [[1 if p[x, y] >= 128 else 0 for x in range(24)] for y in range(20)]


NEO_SHIFT_Y = 1   # Neo ink sits on rows 1..13; +1 puts its bottom on row 14


def dialogue_glyph(ch: str) -> bytes:
    bm = neo_bitmap(ch)
    left = [[1] * 8 for _ in range(16)]
    right = [[1] * 8 for _ in range(16)]
    for y in range(20):
        yy = y + NEO_SHIFT_Y
        if not 0 <= yy < 16:
            if any(bm[y][:16]):
                raise ValueError(f"{ch}: ink outside the 16-row cell")
            continue
        for x in range(16):
            if bm[y][x]:
                (left if x < 8 else right)[yy][x % 8] = 3
    if any(bm[y][x] for y in range(20) for x in range(16, 24)):
        raise ValueError(f"{ch}: ink wider than 16px")
    return encode_cell(left) + encode_cell(right)


SMALL_TOP = 6     # Galmuri7 rows land on 6..12 (kana use 3..14)


def g7_bitmap(ch: str):
    px, asc, xo, yo, dw = bdf.bitmap(G7, ch)
    h = len(px)
    top = asc - (yo + h)        # rows from the ascent line
    return px, top


def small_px(ch: str):
    px, top = g7_bitmap(ch)
    cell = [[0] * 8 for _ in range(16)]
    w = len(px[0])
    # glyphs are 7 or 8 wide; keep column 7 blank when the glyph allows it
    for y, row in enumerate(px):
        for x in range(min(w, 8)):
            if row[x]:
                yy = SMALL_TOP + top - 1 + y
                cell[yy][x] = 1
    return cell


def small_glyph(ch: str) -> bytes:
    c = small_px(ch)
    return encode_cell([[3 if v else 1 for v in row] for row in c])


def bold_glyph(ch: str) -> bytes:
    c = small_px(ch)
    out = [[0] * 8 for _ in range(16)]
    for y in range(16):
        for x in range(8):
            if c[y][x]:
                out[y][x] = 3
            elif any(0 <= y + dy < 16 and 0 <= x + dx < 8 and c[y + dy][x + dx]
                     for dy in (-1, 0, 1) for dx in (-1, 0, 1)):
                out[y][x] = 2
    return encode_cell(out)


def comma_record_a() -> bytes:
    """Comma for bank A (one 8x16 cell), drawn like the original 、 position."""
    px = [[1] * 8 for _ in range(16)]
    for y, x in ((12, 2), (13, 2), (13, 1), (14, 1)):
        px[y][x] = 3
    px[12][3] = 3
    return encode_cell(px)


ART = Path(__file__).resolve().parent.parent / "art"
KS = {bytes([h, l]).decode("euc-kr"): i
      for i, (h, l) in enumerate((h, l) for h in range(0xB0, 0xC9) for l in range(0xA1, 0xFF))}


def load_set(name: str) -> bytes:
    data = (ART / name).read_bytes()
    if len(data) != len(KS) * 64:
        raise SystemExit(f"{name}: expected {len(KS) * 64} bytes, got {len(data)}")
    return data


def set_glyph(data: bytes, ch: str) -> bytes | None:
    i = KS.get(ch)
    return None if i is None else data[i * 64:i * 64 + 64]


def build_banks(syllables: list[str]):
    set_a, set_b = load_set("blitter_hangul_a.bin"), load_set("blitter_hangul_b.bin")
    dlg = b"".join(dialogue_glyph(s) for s in syllables)
    small, bold, fallback = [], [], []
    for s in syllables:
        a, b = set_glyph(set_a, s), set_glyph(set_b, s)
        if a is None:
            fallback.append(s)
            a, b = small_glyph(s), bold_glyph(s)
        small.append(a)
        bold.append(b)
    if fallback:
        print("blitter glyphs outside KS X 1001 (Galmuri7):", "".join(fallback))
    return dlg, b"".join(small), b"".join(bold)
