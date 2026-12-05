"""Battle result screens (graphics text).

Three variants (normal, WINNER, LOSER), each a tile block DMA'd to VRAM
0x06008E00 (= tile 0x270 of char base 0x4000) plus a 30x20 map right after
it (table at 0x7CC2C: source, dest, size in words; maps at 0x7CCD0).
Labels:
  * "デリートタイム" / "バスティングレベル": white (1) italic kana on a dark
    bar (2) with a light background (14).  The bar is restored from a clean
    column right of the text, then Korean is drawn in 1 with a 2 outline.
  * LOSER: "チップデータをロストしました…" in 15 on the dark box (1).
Tiles freed by the kana are recycled inside the same block; the block never
grows (the build fails instead).
"""
from __future__ import annotations

import struct

import bdf

G9 = str(bdf.GALMURI / "Galmuri9.bdf")
W = 30
FIRST = 0x270

BAR_LABELS = [(4, 6, 4, 17, "딜리트 타임"), (7, 9, 4, 17, "버스팅 레벨")]
VARIANTS = [
    (0x640B44, 0x370, 0x641904, [("bar",) + l for l in BAR_LABELS]),
    (0x641DB4, 0x428, 0x642E54, [("bar",) + l for l in BAR_LABELS]),
    (0x643304, 0x438, 0x6443E4, [("box", 6, 8, 5, 25, "칩 데이터를 잃어버렸다…")]),
]


def mask(text, space=3):
    glyphs = []
    for ch in text:
        if ch == " ":
            glyphs.append(([], 0, space))
            continue
        px, asc, xo, yo, dw = bdf.bitmap(G9, ch)
        glyphs.append((px, asc - (yo + len(px)), len(px[0]) + 1))
    width = sum(g[2] for g in glyphs) - 1
    top0 = min(t for p, t, a in glyphs if p)
    h = max(t - top0 + len(p) for p, t, a in glyphs if p)
    m = [[0] * width for _ in range(h)]
    x = 0
    for px, top, adv in glyphs:
        for y, row in enumerate(px):
            for xx, b in enumerate(row):
                if b:
                    m[top - top0 + y][x + xx] = 1
        x += adv
    return m


def tile_px(t, hf, vf):
    px = [[t[y * 4 + x // 2] >> (4 * (x & 1)) & 15 for x in range(8)] for y in range(8)]
    if hf:
        px = [r[::-1] for r in px]
    if vf:
        px = px[::-1]
    return px


def enc(px):
    return bytes(px[y][x] | px[y][x + 1] << 4 for y in range(8) for x in range(0, 8, 2))


def render_bar(img, text):
    h, w = len(img), len(img[0])
    textcols = [x for x in range(w) if any(img[y][x] == 1 for y in range(h))]
    a, b = min(textcols), max(textcols)
    clean = b + 3
    profile = [img[y][clean] for y in range(h)]
    for x in range(a - 1, b + 2):
        for y in range(h):
            img[y][x] = profile[y]
    bar_rows = [y for y in range(h) if profile[y] == 2]
    m = mask(text)
    mh, mw = len(m), len(m[0])
    y0 = bar_rows[0] + (len(bar_rows) - mh) // 2
    x0 = a + 1
    if x0 + mw + 1 >= clean:
        raise ValueError(f"result label too wide: {text}")
    for y in range(mh):
        for x in range(mw):
            if m[y][x]:
                for dy in (-1, 0, 1):
                    for dx in (-1, 0, 1):
                        if img[y0 + y + dy][x0 + x + dx] != 1:
                            img[y0 + y + dy][x0 + x + dx] = 2
    for y in range(mh):
        for x in range(mw):
            if m[y][x]:
                img[y0 + y][x0 + x] = 1


def render_box(img, text):
    h, w = len(img), len(img[0])
    rows = [y for y in range(h) if any(v in (15, 13) for v in img[y])]
    for y in range(h):
        img[y] = [1 if v in (15, 13) else v for v in img[y]]
    m = mask(text)
    mh, mw = len(m), len(m[0])
    y0 = min(rows) + (max(rows) - min(rows) + 1 - mh) // 2
    x0 = (w - mw) // 2
    for y in range(mh):
        for x in range(mw):
            if m[y][x]:
                img[y0 + y][x0 + x] = 15


def build(rom: bytearray) -> dict:
    out = {}
    for blk, words, mp, labels in VARIANTS:
        n = words * 4 // 32
        tiles = {FIRST + i: bytes(rom[blk + i * 32:blk + i * 32 + 32]) for i in range(n)}
        m = [struct.unpack_from("<H", rom, mp + k * 2)[0] for k in range(W * 20)]
        inside = {(r * W + c) for _, r0, r1, c0, c1, _ in labels for r in range(r0, r1) for c in range(c0, c1)}
        outside = {m[k] & 1023 for k in range(len(m)) if k not in inside}
        free = sorted({m[k] & 1023 for k in inside} - outside)
        by_content = {v: t for t, v in tiles.items() if t in outside}
        new = {}
        for style, r0, r1, c0, c1, text in labels:
            pal = m[r0 * W + c0] >> 12
            img = [[0] * ((c1 - c0) * 8) for _ in range((r1 - r0) * 8)]
            for r in range(r0, r1):
                for c in range(c0, c1):
                    e = m[r * W + c]
                    px = tile_px(tiles[e & 1023], e >> 10 & 1, e >> 11 & 1)
                    for y in range(8):
                        img[(r - r0) * 8 + y][(c - c0) * 8:(c - c0) * 8 + 8] = px[y]
            (render_bar if style == "bar" else render_box)(img, text)
            for r in range(r0, r1):
                for c in range(c0, c1):
                    t = enc([row[(c - c0) * 8:(c - c0) * 8 + 8] for row in img[(r - r0) * 8:(r - r0) * 8 + 8]])
                    if t in by_content:
                        idx = by_content[t]
                    else:
                        if not free:
                            raise ValueError(f"result screen {blk:#x}: out of tiles")
                        idx = free.pop(0)
                        new[idx] = t
                        by_content[t] = idx
                    m[r * W + c] = pal << 12 | idx
        for idx, t in new.items():
            off = blk + (idx - FIRST) * 32
            rom[off:off + 32] = t
        struct.pack_into(f"<{len(m)}H", rom, mp, *m)
        out[hex(blk)] = {"new": len(new), "spare": len(free)}
    return out
