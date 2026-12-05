"""PET menu labels (graphics text).

The PET menu's label column is a BG0 tile block (ROM 0x7B7518, 69 tiles loaded
to VRAM 0x0600C800 = tile 0x240) plus a 13x20 tilemap (ROM 0x7B7DB8).  Labels
sit at map columns 3..10, two tile rows per label (rows 2+2k, 3+2k).  The kana
are one tile wide each: fill colour 6, outline 3, background 14 (palette 13).

Korean: one syllable per tile column (fill 7px wide = Galmuri9 squeezed by
merging the most similar neighbouring columns, 9 rows tall), outline 1px.
Label tiles are rebuilt from scratch in the slots the original labels used;
frame tiles are untouched, so the block size and the loader stay the same.
"""
from __future__ import annotations

import struct

import bdf

TILE_ROM = 0x7B7518
TILE_BASE = 0x240          # VRAM tile index of TILE_ROM
N_TILES = 69
MAP_ROM = 0x7B7DB8
MAP_W, MAP_H = 13, 20
LABEL_COL, LABEL_COLS = 3, 8
LABEL_ROW0, N_LABELS = 2, 8
FRAME = {0x240, 0x241, 0x242, 0x243, 0x244, 0x245, 0x246, 0x24E, 0x255,
         0x281, 0x282, 0x283, 0x284}
BLANK = 0x245
BG, OUT, FILL = 14, 3, 6

LABELS = ["칩 폴더", "라이브러리", "록맨", "E메일", "아이템", "네트워크", "세이브", "돌아가기"]
G9 = str(bdf.GALMURI / "Galmuri9.bdf")
FILL_W = 7
TOP = 4                    # first fill row inside the 16-row cell


def squeeze(px: list[list[int]], width: int) -> list[list[int]]:
    cols = [[r[x] for r in px] for x in range(len(px[0]))]
    while len(cols) > width:
        best = min(range(len(cols) - 1),
                   key=lambda i: (sum(a != b for a, b in zip(cols[i], cols[i + 1])), -i))
        cols[best:best + 2] = [[a | b for a, b in zip(cols[best], cols[best + 1])]]
    return [[c[y] for c in cols] for y in range(len(px))]


def glyph_cols(ch: str) -> list[list[list[int]]]:
    """Fill mask(s) for one character: list of 8x16 column cells (1 = fill)."""
    if ch == " ":
        return []
    px, asc, xo, yo, dw = bdf.bitmap(G9, ch)
    top = asc - (yo + len(px))
    w = len(px[0])
    if w > FILL_W:
        px = squeeze(px, FILL_W)
    cell = [[0] * 8 for _ in range(16)]
    x0 = 1 + (FILL_W - len(px[0])) // 2 if ord(ch) >= 0xAC00 else 1
    for y, row in enumerate(px):
        for x, b in enumerate(row):
            if b:
                cell[TOP + top - (asc - 9) + y][x0 + x] = 1
    return [cell]


def label_pixels(text: str) -> list[list[int]]:
    """Fill mask for a whole label, LABEL_COLS*8 wide x 16 tall."""
    W = LABEL_COLS * 8
    img = [[0] * W for _ in range(16)]
    x = 0
    for ch in text:
        if ch == " ":
            x += 3
            continue
        for cell in glyph_cols(ch):
            for yy in range(16):
                for xx in range(8):
                    if cell[yy][xx] and x + xx < W:
                        img[yy][x + xx] = 1
            # narrow glyphs (Latin) advance by their ink width + 2
            ink = [xx for xx in range(8) if any(cell[yy][xx] for yy in range(16))]
            x += 8 if ord(ch) >= 0xAC00 else max(ink) + 2
    if x > W:
        raise ValueError(f"label too wide: {text}")
    return img


def colourise(fill: list[list[int]]) -> list[list[int]]:
    h, w = len(fill), len(fill[0])
    out = [[BG] * w for _ in range(h)]
    for y in range(h):
        for x in range(w):
            if fill[y][x]:
                out[y][x] = FILL
            elif any(0 <= y + dy < h and 0 <= x + dx < w and fill[y + dy][x + dx]
                     for dy in (-1, 0, 1) for dx in (-1, 0, 1)):
                out[y][x] = OUT
    return out


def enc(tile: list[list[int]]) -> bytes:
    return bytes(tile[y][x] | tile[y][x + 1] << 4 for y in range(8) for x in range(0, 8, 2))


def build(rom: bytearray) -> dict:
    tiles = bytearray(rom[TILE_ROM:TILE_ROM + N_TILES * 32])
    mp = bytearray(rom[MAP_ROM:MAP_ROM + MAP_W * MAP_H * 2])
    blank = bytes(tiles[(BLANK - TILE_BASE) * 32:(BLANK - TILE_BASE + 1) * 32])
    # slots used by the original labels (anything but the frame and the blank)
    free = []
    for r in range(LABEL_ROW0, LABEL_ROW0 + 2 * N_LABELS):
        for c in range(LABEL_COL, LABEL_COL + LABEL_COLS):
            e = struct.unpack_from("<H", mp, (r * MAP_W + c) * 2)[0]
            t = e & 1023
            if t not in FRAME and t not in free:
                free.append(t)
    pal = struct.unpack_from("<H", mp, (LABEL_ROW0 * MAP_W + LABEL_COL) * 2)[0] & 0xF000
    pool = {}
    nxt = iter(sorted(free))
    used = 0
    for k, text in enumerate(LABELS):
        img = colourise(label_pixels(text))
        for half in range(2):
            r = LABEL_ROW0 + 2 * k + half
            for c in range(LABEL_COLS):
                t = enc([row[c * 8:c * 8 + 8] for row in img[half * 8:half * 8 + 8]])
                if t == blank:
                    idx = BLANK
                elif t in pool:
                    idx = pool[t]
                else:
                    try:
                        idx = next(nxt)
                    except StopIteration:
                        raise ValueError("PET menu labels need more tiles than the original")
                    pool[t] = idx
                    tiles[(idx - TILE_BASE) * 32:(idx - TILE_BASE + 1) * 32] = t
                    used += 1
                struct.pack_into("<H", mp, (r * MAP_W + LABEL_COL + c) * 2, pal | idx)
    rom[TILE_ROM:TILE_ROM + len(tiles)] = tiles
    rom[MAP_ROM:MAP_ROM + len(mp)] = mp
    return {"tiles": used, "slots": len(free)}


if __name__ == "__main__":
    import sys
    from PIL import Image
    # preview: python tools/pet_menu.py ROM VRAMDUMP_PREFIX out.png
    rom = bytearray(open(sys.argv[1], "rb").read())
    print(build(rom))
    p = open(sys.argv[2] + "_gbaPaletteRam.bin", "rb").read()

    def col(i):
        c = p[i * 2] | p[i * 2 + 1] << 8
        return ((c & 31) * 8, (c >> 5 & 31) * 8, (c >> 10 & 31) * 8)
    img = Image.new("RGB", (MAP_W * 8, MAP_H * 8))
    for r in range(MAP_H):
        for c in range(MAP_W):
            e = struct.unpack_from("<H", rom, MAP_ROM + (r * MAP_W + c) * 2)[0]
            t, pl = e & 1023, e >> 12
            if not TILE_BASE <= t < TILE_BASE + N_TILES:
                continue
            b = rom[TILE_ROM + (t - TILE_BASE) * 32:][:32]
            for y in range(8):
                for x in range(8):
                    n = b[y * 4 + x // 2] >> (4 * (x & 1)) & 15
                    img.putpixel((c * 8 + x, r * 8 + y), col(pl * 16 + n))
    img.resize((MAP_W * 32, MAP_H * 32), Image.NEAREST).save(sys.argv[3])
