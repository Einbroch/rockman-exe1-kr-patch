"""Custom screen chip-window pictures (graphics text).

Three 64x56 pictures (8x7 tiles, row-major, 0x700 bytes each) shown in the
chip window of the custom screen: NO DATA SELECTED / CHIP DATA TRANSMISSION /
ADDITIONAL CHIP DATA.  The English title stays; the Japanese lines below it
(colour 3 or 4 on background 1, one 8px band per line) are replaced with
Galmuri9 Korean (one row higher than the kana band), centred like the original.
"""
from __future__ import annotations

import bdf

G9 = str(bdf.GALMURI / "Galmuri9.bdf")   # 9-row Hangul; bands are 10px apart
PANELS = [
    (0x693A54, ["칩이", "선택되지", "않았습니다"]),
    (0x694154, ["칩 데이터를", "송신합니다"]),
    (0x694854, ["1턴 후에", "칩 데이터를", "5장 추가"]),
]
TEXT_TOP = 22          # rows above this hold the English title
BG = 1


def load(rom, base):
    return [[rom[base + ((y // 8) * 8 + x // 8) * 32 + (y % 8) * 4 + (x % 8) // 2] >> (4 * (x & 1)) & 15
             for x in range(64)] for y in range(56)]


def store(rom, base, img):
    for n in range(56):
        ty, tx = divmod(n, 8)
        rom[base + n * 32:base + n * 32 + 32] = bytes(
            img[ty * 8 + y][tx * 8 + x] | img[ty * 8 + y][tx * 8 + x + 1] << 4
            for y in range(8) for x in range(0, 8, 2))


def line_mask(text: str):
    glyphs = []
    for ch in text:
        if ch == " ":
            glyphs.append(([], 0, 3))
            continue
        px, asc, xo, yo, dw = bdf.bitmap(G9, ch)
        glyphs.append((px, asc - (yo + len(px)), len(px[0]) + 1))
    width = sum(g[2] for g in glyphs) - 1
    top0 = min(t for p, t, a in glyphs if p)
    m = [[0] * width for _ in range(9)]
    x = 0
    for px, top, adv in glyphs:
        for y, row in enumerate(px):
            for xx, b in enumerate(row):
                if b:
                    m[top - top0 + y][x + xx] = 1
        x += adv
    return m


def build(rom: bytearray) -> dict:
    for base, lines in PANELS:
        img = load(rom, base)
        text_rows = [y for y in range(TEXT_TOP, 56) if any(v in (3, 4) for v in img[y][:48])]
        bands = []
        for y in text_rows:
            if bands and y <= bands[-1][1] + 1:
                bands[-1][1] = y
            else:
                bands.append([y, y])
        if len(bands) != len(lines):
            raise ValueError(f"{base:#x}: {len(bands)} text bands, {len(lines)} lines")
        colours = []
        for y0, y1 in bands:
            cnt = {}
            for y in range(y0, y1 + 1):
                for x in range(64):
                    if img[y][x] in (3, 4):
                        cnt[img[y][x]] = cnt.get(img[y][x], 0) + 1
                        img[y][x] = BG
            colours.append(max(cnt, key=cnt.get))
        for (y0, y1), text, col in zip(bands, lines, colours):
            m = line_mask(text)
            x0 = (64 - len(m[0])) // 2
            for y in range(9):
                for x, b in enumerate(m[y]):
                    if b:
                        img[y0 - 1 + y][x0 + x] = col
        store(rom, base, img)
    return {"panels": len(PANELS)}
