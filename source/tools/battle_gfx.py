"""Battle sprite text (graphics text).

ROM 0x6333FC: "プログラムアドバンス" banner, four 32x16 sprites (1D, 8 tiles
each); the text sits in the first three (96px).  Fill 6, dark outline and
drop shadow 2, transparent 0.
ROM 0x6343FC: "カスタム中…" button (net battle: the other side is choosing
chips), two 32x16 sprites; text 3 on 15 inside a frame.
Both are redrawn in place with Galmuri.
"""
from __future__ import annotations

import bdf

G9 = str(bdf.GALMURI / "Galmuri9.bdf")
G7 = str(bdf.GALMURI / "Galmuri7.bdf")
PA_ROM, PA_SPRITES, PA_TEXT_W = 0x6333FC, 4, 96
CUSTOM_ROM, CUSTOM_SPRITES = 0x6343FC, 2


def load(rom, base, nspr):
    w = nspr * 32
    img = [[0] * w for _ in range(16)]
    for sp in range(nspr):
        for t in range(8):
            ty, tx = divmod(t, 4)
            off = base + (sp * 8 + t) * 32
            for y in range(8):
                for x in range(8):
                    img[ty * 8 + y][sp * 32 + tx * 8 + x] = rom[off + y * 4 + x // 2] >> (4 * (x & 1)) & 15
    return img


def store(rom, base, nspr, img):
    for sp in range(nspr):
        for t in range(8):
            ty, tx = divmod(t, 4)
            off = base + (sp * 8 + t) * 32
            rom[off:off + 32] = bytes(
                img[ty * 8 + y][sp * 32 + tx * 8 + x] | img[ty * 8 + y][sp * 32 + tx * 8 + x + 1] << 4
                for y in range(8) for x in range(0, 8, 2))


def mask(path, text, space=3):
    glyphs = []
    for ch in text:
        if ch == " ":
            glyphs.append(([], 0, space))
            continue
        px, asc, xo, yo, dw = bdf.bitmap(path, ch)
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


def program_advance(rom):
    m = mask(G9, "프로그램 어드밴스")
    w = PA_SPRITES * 32
    img = [[0] * w for _ in range(16)]
    mw, mh = len(m[0]), len(m)
    x0 = 2
    y0 = (16 - mh) // 2
    if x0 + mw + 2 > PA_TEXT_W:
        raise ValueError("program advance banner too wide")
    for y in range(mh):
        for x in range(mw):
            if m[y][x]:
                for dy in (-1, 0, 1, 2):
                    for dx in (-1, 0, 1, 2):
                        yy, xx = y0 + y + dy, x0 + x + dx
                        if 0 <= yy < 16 and 0 <= xx < w and img[yy][xx] == 0:
                            img[yy][xx] = 2
    for y in range(mh):
        for x in range(mw):
            if m[y][x]:
                img[y0 + y][x0 + x] = 6
    store(rom, PA_ROM, PA_SPRITES, img)


def custom_button(rom):
    img = load(rom, CUSTOM_ROM, CUSTOM_SPRITES)
    inner = [(y, x) for y in range(16) for x in range(64) if img[y][x] in (15, 3)]
    ys = [y for y, x in inner]
    xs = [x for y, x in inner]
    y_lo, y_hi, x_lo, x_hi = min(ys), max(ys), min(xs), max(xs)
    for y, x in inner:
        img[y][x] = 15
    m = mask(G7, "커스텀 중…", space=2)
    mw, mh = len(m[0]), len(m)
    if mw > x_hi - x_lo - 1 or mh > y_hi - y_lo + 1:
        raise ValueError("custom button text too big")
    x0 = x_lo + (x_hi - x_lo + 1 - mw) // 2
    y0 = y_lo + (y_hi - y_lo + 1 - mh + 1) // 2
    for y in range(mh):
        for x in range(mw):
            if m[y][x]:
                img[y0 + y][x0 + x] = 3
    store(rom, CUSTOM_ROM, CUSTOM_SPRITES, img)


def build(rom: bytearray) -> dict:
    program_advance(rom)
    custom_button(rom)
    return {"sprites": 2}


if __name__ == "__main__":
    rom = bytearray(open(__import__("sys").argv[1], "rb").read())
    build(rom)
    for base, n in ((PA_ROM, PA_SPRITES), (CUSTOM_ROM, CUSTOM_SPRITES)):
        for row in load(rom, base, n):
            print("".join(".123456789abcdef"[v] if v else "." for v in row))
        print()
