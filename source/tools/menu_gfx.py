"""Sub-screen graphics text (chip folder, library, mail, item, network, trade,
save headers and the small labels inside those windows).

All of it lives in one BG tile block (ROM 0x7B8628, 235 tiles, DMA'd to VRAM
0x06000020 = tile 1 by a dozen screen loaders, size literal 0x758 words) and
in 32-wide tilemaps that reference it.  Each label below is a map rectangle:
it is recomposed into pixels, the kana are erased, Korean is drawn, and the
rectangle is cut back into tiles.  Tiles that only ever appeared inside label
rectangles are recycled; if more are needed the block grows past tile 235 and
every loader's size literal is raised (VRAM up to TILE_LIMIT is unused on all
of those screens; see the dump check in the notes).
"""
from __future__ import annotations

import struct

import bdf
import fontgen

BLOCK = 0x7B8628
FIRST_ID = 1               # VRAM tile id of the block's first tile
N_ORIG = 235
SIZE_WORDS = 0x758
N_LOADERS = 12              # screens that DMA the block (all with the same triple)
NEW_BLOCK = 0x9C0000       # used when the block outgrows its slot
TILE_LIMIT = 0x1FF         # last VRAM id the block may grow to (0x3FE0)
MAPS = {0x7BA628: 20, 0x7BAB28: 20, 0x7BB208: 20, 0x7BB708: 12, 0x7BBA08: 12,
        0x7BBD08: 12, 0x7BC008: 12, 0x7BC308: 20, 0x7BC808: 12, 0x7BCBB8: 12,
        0x7BCEB8: 20}
OTHER_MAPS = [(0x7BD3B8, 260)]   # 13-wide window, no text; its tiles stay

G9 = str(bdf.GALMURI / "Galmuri9.bdf")
G7 = str(bdf.GALMURI / "Galmuri7.bdf")

# (map, row0, row1, col0, col1, text, style, extra)
LABELS = [
    (0x7BA628, 0, 2, 12, 20, "칩 폴더", "header", {}),
    (0x7BA628, 0, 2, 24, 31, "배낭", "tab", {"box": (14, 40)}),
    # after the tab: shares column 24 with it; the count digits end at col 22
    (0x7BA628, 0, 2, 23, 25, "장", "header", {"x": 1, "keep": True}),
    (0x7BAB28, 0, 2, 0, 6, "칩 폴더", "tab", {"box": (12, 46)}),
    (0x7BAB28, 0, 2, 10, 19, "배낭 안", "header", {}),
    (0x7BCEB8, 0, 2, 17, 26, "배낭 안", "header", {}),
    (0x7BCEB8, 0, 2, 0, 7, "넣을 칩", "header", {}),
    (0x7BB208, 0, 2, 13, 28, "데이터 라이브러리", "header", {}),
    (0x7BBA08, 0, 2, 12, 18, "E메일", "header", {}),
    (0x7BBD08, 0, 2, 12, 18, "아이템", "header", {}),
    (0x7BC008, 0, 2, 11, 19, "네트워크", "header", {}),
    (0x7BC008, 4, 5, 18, 26, "가진 칩", "small", {}),
    (0x7BC008, 5, 7, 27, 29, "장", "big", {}),
    (0x7BC008, 8, 9, 18, 27, "대전 성적", "small", {}),
    (0x7BC008, 9, 11, 22, 24, "전", "big", {}),
    (0x7BC008, 9, 11, 27, 29, "승", "big", {}),
    (0x7BC308, 0, 2, 17, 26, "트레이드", "header", {}),
    (0x7BC808, 5, 6, 21, 29, "선택 중…", "small", {}),
    (0x7BCBB8, 0, 2, 12, 17, "세이브", "header", {}),
]


def tile_px(t: bytes, hf=0, vf=0):
    px = [[t[y * 4 + x // 2] >> (4 * (x & 1)) & 15 for x in range(8)] for y in range(8)]
    if hf:
        px = [r[::-1] for r in px]
    if vf:
        px = px[::-1]
    return px


def enc(px) -> bytes:
    return bytes(px[y][x] | px[y][x + 1] << 4 for y in range(8) for x in range(0, 8, 2))


def bdf_glyph(path: str, ch: str):
    """-> (rows of 0/1, top row relative to the font's ascent line, advance)."""
    if ch == " ":
        return [], 0, 3
    px, asc, xo, yo, dw = bdf.bitmap(path, ch)
    top = asc - (yo + len(px))
    return px, top, len(px[0]) + 1


def text_mask(path: str, text: str, height: int, ink_top: int):
    """Mask (height rows) of the text with its highest ink pixel on row ink_top."""
    glyphs = [bdf_glyph(path, ch) for ch in text]
    width = sum(g[2] for g in glyphs) - 1
    tops = [top for px, top, adv in glyphs if px]
    shift = ink_top - min(tops)
    m = [[0] * width for _ in range(height)]
    x = 0
    for px, top, adv in glyphs:
        for y, row in enumerate(px):
            for xx, b in enumerate(row):
                if b:
                    yy = shift + top + y
                    if not 0 <= yy < height:
                        raise ValueError(f"glyph {y} outside rows")
                    m[yy][x + xx] = 1
        x += adv
    return m


def ink_extent(img, bg_set):
    xs = [x for row in img for x, v in enumerate(row) if v not in bg_set]
    return (min(xs), max(xs)) if xs else (0, len(img[0]) - 1)


def paint(img, mask, x0, colour, outline=None):
    h, w = len(img), len(img[0])
    mw = len(mask[0]) if mask else 0
    if x0 < (1 if outline is not None else 0) or x0 + mw > w - (1 if outline is not None else 0):
        raise ValueError("text does not fit its rectangle")
    if outline is not None:
        for y in range(h):
            for x in range(mw):
                if mask[y][x]:
                    for dy in (-1, 0, 1):
                        for dx in (-1, 0, 1):
                            yy, xx = y + dy, x0 + x + dx
                            if 0 <= yy < h and 0 <= xx < w:
                                img[yy][xx] = outline
    for y in range(h):
        for x in range(mw):
            if mask[y][x]:
                img[y][x0 + x] = colour


def render_label(img, text, style, extra):
    h, w = len(img), len(img[0])
    if style == "header":
        a, b = ink_extent(img, {15})
        centre = (a + b) / 2 if b - a < w - 1 else w / 2
        for row in img:
            row[:] = [15 if v in (3, 6, 13) else v for v in row] if extra.get("keep") else [15] * w
        m = text_mask(G9, text, h, 3)
        x0 = extra.get("x", round(centre - len(m[0]) / 2))
        x0 = max(1, min(x0, w - 1 - len(m[0])))
        paint(img, m, x0, 6, 3)
    elif style == "tab":
        # header-text colours left over from a neighbour -> header background
        for row in img:
            row[:] = [15 if v in (3, 6, 13) else v for v in row]
        # erase the old text inside the tab body (rows 7..14 between its edges)
        edges = {}
        for y in range(7, 15):
            cs = [x for x, v in enumerate(img[y]) if v == 12]
            edges[y] = (cs[0], cs[-1])
            for x in range(cs[0], cs[-1] + 1):
                img[y][x] = 12
        # one row taller so the 7-row Hangul gets a margin
        l7, r7 = edges[7]
        for x in range(l7 + 1, r7):
            img[6][x] = 12
        l, r = extra["box"]
        m = text_mask(G7, text, h, 7)
        x0 = l + (r - l - len(m[0])) // 2
        paint(img, m, x0, 15)
    elif style == "small":
        a, _ = ink_extent(img, {1})
        for row in img:
            row[:] = [1] * w
        m = text_mask(G7, text, h, 0)
        paint(img, m, a, 3)
    elif style == "big":
        for row in img:
            row[:] = [1] * w
        bm = fontgen.neo_bitmap(text)
        for y in range(20):
            yy = y + fontgen.NEO_SHIFT_Y
            for x in range(16):
                if bm[y][x] and 0 <= yy < 16:
                    img[yy][x] = 3
    else:
        raise ValueError(style)


def build(rom: bytearray) -> dict:
    tiles = {FIRST_ID + i: bytes(rom[BLOCK + i * 32:BLOCK + i * 32 + 32]) for i in range(N_ORIG)}
    maps = {a: [struct.unpack_from("<H", rom, a + k * 2)[0] for k in range(32 * h)]
            for a, h in MAPS.items()}
    in_label = set()
    for a, r0, r1, c0, c1, *_ in LABELS:
        for r in range(r0, r1):
            for c in range(c0, c1):
                in_label.add((a, r * 32 + c))
    outside = set()
    for a, m in maps.items():
        for k, e in enumerate(m):
            if (a, k) not in in_label:
                outside.add(e & 1023)
    for a, n in OTHER_MAPS:
        for k in range(n):
            outside.add(struct.unpack_from("<H", rom, a + k * 2)[0] & 1023)
    label_ids = {maps[a][k] & 1023 for a, k in in_label}
    free = sorted(t for t in label_ids if t in tiles and t not in outside)
    keep = {t: tiles[t] for t in tiles if t in outside}
    by_content = {v: t for t, v in sorted(keep.items(), reverse=True)}

    new_tiles = {}
    rewritten = set()          # cells already given a new tile by an earlier label
    for a, r0, r1, c0, c1, text, style, extra in LABELS:
        m = maps[a]
        pal = {m[r * 32 + c] >> 12 for r in range(r0, r1) for c in range(c0, c1)}
        if len(pal) != 1:
            raise ValueError(f"{a:#x} {text}: mixed palettes")
        pal = pal.pop()
        img = [[0] * ((c1 - c0) * 8) for _ in range((r1 - r0) * 8)]
        for r in range(r0, r1):
            for c in range(c0, c1):
                e = m[r * 32 + c]
                # an untouched cell shows the original tile even if its id was
                # recycled by an earlier label
                t = new_tiles[e & 1023] if (a, r * 32 + c) in rewritten else tiles.get(e & 1023)
                if t is None:
                    raise ValueError(f"{a:#x} {text}: tile {e & 1023:#x} outside the block")
                px = tile_px(t, e >> 10 & 1, e >> 11 & 1)
                for y in range(8):
                    img[(r - r0) * 8 + y][(c - c0) * 8:(c - c0) * 8 + 8] = px[y]
        try:
            render_label(img, text, style, extra)
        except ValueError as e:
            raise ValueError(f"{a:#x} {text}: {e}") from None
        for r in range(r0, r1):
            for c in range(c0, c1):
                px = [row[(c - c0) * 8:(c - c0) * 8 + 8] for row in img[(r - r0) * 8:(r - r0) * 8 + 8]]
                t = enc(px)
                if t in by_content:
                    idx = by_content[t]
                else:
                    if free:
                        idx = free.pop(0)
                    else:
                        idx = FIRST_ID + N_ORIG + len([i for i in new_tiles if i >= FIRST_ID + N_ORIG])
                        if idx > TILE_LIMIT:
                            raise ValueError("menu graphics text: out of tiles")
                    new_tiles[idx] = t
                    by_content[t] = idx
                m[r * 32 + c] = pal << 12 | idx
                if idx in new_tiles:
                    rewritten.add((a, r * 32 + c))
    tiles.update(new_tiles)
    n = max(tiles) - FIRST_ID + 1
    blob = b"".join(tiles.get(FIRST_ID + i, bytes(32)) for i in range(n))
    where = BLOCK
    if n > N_ORIG:
        # the block is followed by other data: move it and point every loader
        # (literal triple: source, VRAM 0x06000020, size in words) at the copy
        where = NEW_BLOCK
        if any(b != 0xFF for b in rom[where:where + len(blob)]):
            raise ValueError("menu graphics block target is not free")
        sites = 0
        for i in range(0, 0x200000, 4):
            if struct.unpack_from("<III", rom, i) == (0x08000000 + BLOCK, 0x06000020, SIZE_WORDS):
                struct.pack_into("<II", rom, i, 0x08000000 + where, 0x06000020)
                struct.pack_into("<I", rom, i + 8, n * 8)
                sites += 1
        if sites != N_LOADERS:
            raise ValueError(f"menu graphics loaders: found {sites}, expected {N_LOADERS}")
    rom[where:where + len(blob)] = blob
    for a, m in maps.items():
        struct.pack_into(f"<{len(m)}H", rom, a, *m)
    return {"tiles_written": len(new_tiles), "recycled_left": len(free), "block_tiles": n, "at": hex(where)}


if __name__ == "__main__":
    import sys
    from PIL import Image
    # preview: python tools/menu_gfx.py ROM PALDUMP out.png
    rom = bytearray(open(sys.argv[1], "rb").read())
    info = build(rom)
    print(info)
    base, count = int(info["at"], 16), info["block_tiles"]
    p = open(sys.argv[2], "rb").read()
    pals = [[((c & 31) * 8, (c >> 5 & 31) * 8, (c >> 10 & 31) * 8)
             for c in struct.unpack_from("<16H", p, k * 32)] for k in range(16)]
    ims = []
    for a, h in MAPS.items():
        im = Image.new("RGB", (256, h * 8), (40, 0, 40))
        for k in range(32 * h):
            e = struct.unpack_from("<H", rom, a + k * 2)[0]
            t = (e & 1023) - FIRST_ID
            if not 0 <= t < count:
                continue
            px = tile_px(rom[base + t * 32:base + t * 32 + 32], e >> 10 & 1, e >> 11 & 1)
            for y in range(8):
                for x in range(8):
                    if px[y][x]:
                        im.putpixel(((k % 32) * 8 + x, (k // 32) * 8 + y), pals[e >> 12][px[y][x]])
        ims.append(im)
    W = Image.new("RGB", (256 * 3 + 8, sum(i.height + 4 for i in ims[::3]) + 200))
    ys = [0, 0, 0]
    for k, im in enumerate(ims):
        W.paste(im, ((k % 3) * 260, ys[k % 3]))
        ys[k % 3] += im.height + 4
    W.resize((W.width * 2, W.height * 2), Image.NEAREST).save(sys.argv[3])
