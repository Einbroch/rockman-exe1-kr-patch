"""Korean title logo (BG3, 256 colours).

Original data (all loaded by the title loader at 0x108C0):
  tiles   ROM 0x7CEE6C, 0x14E0 words (333 8bpp tiles) -> VRAM 0x06004040 (tile 1)
  map     ROM 0x7D4BEC, 32x20 entries -> BG3 screen block 0xF800
  palette ROM 0x7CCFEC, 240 colours (shared by BG1/BG2/BG3; BG0 uses bank 0)
Index 161 is the blue backdrop, index 0 lets the BG2 circuit pattern show
(inside the purple ring).

The user's 224x134 RGBA artwork replaces the logo box at (8,12).  Its
colours are quantised into the palette entries only the logo used (not
bank 0, not shared with BG1/BG2, not 0/161); transparent pixels become
backdrop or circuit hole, whichever the original had nearer.  Tiles are
rebuilt with flip de-duplication; if they outgrow the original slot they
move to TILES_NEW and the loader's source/size literals are patched.
"""
from __future__ import annotations

import struct
from collections import deque
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
ART = ROOT / "art" / "title_logo_ko.png"
TILES, TILE_WORDS = 0x7CEE6C, 0x14E0
MAP = 0x7D4BEC
PAL = 0x7CCFEC
LIT_SRC, LIT_SIZE = 0x1099C, 0x109A4      # loader literal pool entries
BG1_TILES = [(0x7CD1EC, 0x40), (0x7CD22C, 0x710 * 4)]
BOX = (8, 12)
BACKDROP, HOLE = 161, 0
MAX_ID = (0xE000 - 0x4000) // 64 - 1     # tiles must stay below the maps
TILES_NEW = 0x9C4000


def orig_image(rom):
    img = [[0] * 256 for _ in range(160)]
    for ty in range(20):
        for tx in range(32):
            e = struct.unpack_from("<H", rom, MAP + (ty * 32 + tx) * 2)[0]
            t, hf, vf = e & 1023, e >> 10 & 1, e >> 11 & 1
            for y in range(8):
                for x in range(8):
                    sx, sy = (7 - x if hf else x), (7 - y if vf else y)
                    img[ty * 8 + y][tx * 8 + x] = rom[TILES + (t - 1) * 64 + sy * 8 + sx] if t else 0
    return img


def distance(img, value):
    h, w = len(img), len(img[0])
    d = [[10 ** 6] * w for _ in range(h)]
    q = deque()
    for y in range(h):
        for x in range(w):
            if img[y][x] == value:
                d[y][x] = 0
                q.append((x, y))
    while q:
        x, y = q.popleft()
        for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if 0 <= nx < w and 0 <= ny < h and d[ny][nx] > d[y][x] + 1:
                d[ny][nx] = d[y][x] + 1
                q.append((nx, ny))
    return d


def build(rom: bytearray) -> dict:
    art = Image.open(ART).convert("RGBA")
    aw, ah = art.size
    bx, by = BOX
    if bx + aw > 240 or by + ah > 160:
        raise ValueError("logo artwork does not fit the screen")
    logo_used = set(rom[TILES:TILES + TILE_WORDS * 4])
    shared = set()
    for off, size in BG1_TILES:
        shared |= set(rom[off:off + size])
    free = sorted(i for i in logo_used if i >= 16 and i not in shared and i not in (BACKDROP, HOLE))

    # quantise the opaque pixels into len(free) colours
    a = art.load()
    opaque = [(x, y) for y in range(ah) for x in range(aw) if a[x, y][3] >= 128]
    strip = Image.new("RGB", (len(opaque), 1))
    strip.putdata([a[x, y][:3] for x, y in opaque])
    q = strip.quantize(colors=len(free), method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    qpal = q.getpalette()
    qidx = list(q.get_flattened_data()) if hasattr(q, "get_flattened_data") else list(q.getdata())

    img = orig_image(rom)
    d_hole, d_back = distance(img, HOLE), distance(img, BACKDROP)
    new = [row[:] for row in img]
    for y in range(ah):
        for x in range(aw):
            o = img[by + y][bx + x]
            new[by + y][bx + x] = HOLE if o == HOLE else BACKDROP if o == BACKDROP else (
                HOLE if d_hole[by + y][bx + x] < d_back[by + y][bx + x] else BACKDROP)
    for (x, y), k in zip(opaque, qidx):
        new[by + y][bx + x] = free[k]
    for k, i in enumerate(free):
        r, g, b = qpal[k * 3:k * 3 + 3] if k * 3 + 2 < len(qpal) else (0, 0, 0)
        struct.pack_into("<H", rom, PAL + i * 2, (r >> 3) | (g >> 3) << 5 | (b >> 3) << 10)

    # tiles with flip de-duplication
    tiles, seen, entries = [], {}, []
    for ty in range(20):
        for tx in range(32):
            px = [new[ty * 8 + y][tx * 8:tx * 8 + 8] for y in range(8)]
            found = None
            for hf in (0, 1):
                for vf in (0, 1):
                    v = [r[::-1] if hf else r for r in (px[::-1] if vf else px)]
                    key = bytes(sum(v, []))
                    if key in seen:
                        found = seen[key] | hf << 10 | vf << 11
                        break
                if found is not None:
                    break
            if found is None:
                key = bytes(sum(px, []))
                tiles.append(key)
                seen[key] = len(tiles)
                found = len(tiles)
            entries.append(found)
    if len(tiles) > MAX_ID:
        raise ValueError(f"title logo needs {len(tiles)} tiles (max {MAX_ID})")
    blob = b"".join(tiles)
    where = TILES
    if len(blob) > TILE_WORDS * 4:
        where = TILES_NEW
        if any(b != 0xFF for b in rom[where:where + len(blob)]):
            raise ValueError("title logo target is not free")
        if struct.unpack_from("<I", rom, LIT_SRC)[0] != 0x08000000 + TILES or \
                struct.unpack_from("<I", rom, LIT_SIZE)[0] != TILE_WORDS:
            raise ValueError("title loader literals not as expected")
        struct.pack_into("<I", rom, LIT_SRC, 0x08000000 + where)
        struct.pack_into("<I", rom, LIT_SIZE, len(blob) // 4)
    rom[where:where + len(blob)] = blob
    struct.pack_into("<640H", rom, MAP, *entries)
    return {"tiles": len(tiles), "colours": len(free), "at": hex(where)}


if __name__ == "__main__":
    import sys
    rom = bytearray(open(sys.argv[1], "rb").read())
    rom += b"\xff" * (0x1000000 - len(rom))
    print(build(rom))
    img = orig_image(rom) if False else None
    # preview through the patched data
    pal = [struct.unpack_from("<H", rom, PAL + i * 2)[0] for i in range(240)]
    src = struct.unpack_from("<I", rom, LIT_SRC)[0] - 0x08000000
    out = Image.new("RGB", (240, 160))
    for ty in range(20):
        for tx in range(30):
            e = struct.unpack_from("<H", rom, MAP + (ty * 32 + tx) * 2)[0]
            t, hf, vf = e & 1023, e >> 10 & 1, e >> 11 & 1
            for y in range(8):
                for x in range(8):
                    sx, sy = (7 - x if hf else x), (7 - y if vf else y)
                    n = rom[src + (t - 1) * 64 + sy * 8 + sx]
                    c = pal[n] if n else 0x1084
                    out.putpixel((tx * 8 + x, ty * 8 + y), ((c & 31) * 255 // 31, (c >> 5 & 31) * 255 // 31, (c >> 10 & 31) * 255 // 31))
    out.resize((720, 480), Image.NEAREST).save(sys.argv[2])
