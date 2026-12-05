"""Locate the ROM source of what is on screen.

  python tools/findtiles.py ROM DUMPPREFIX [x0 y0 x1 y1]

For every enabled text BG and every OAM sprite, take the 4bpp tiles that touch
the screen rectangle (default: whole screen, scroll from the IO dump is not
trustworthy so BG maps are read at 0,0) and search their bytes in the ROM.
Prints, per layer, the ROM runs the tiles were found in.
"""
from __future__ import annotations

import collections
import struct
import sys

rom = open(sys.argv[1], "rb").read()
pre = sys.argv[2]
rect = tuple(map(int, sys.argv[3:7])) if len(sys.argv) > 6 else (0, 0, 240, 160)
v = open(pre + "_gbaVideoRam.bin", "rb").read()
io = open(pre + "_io.bin", "rb").read()
oam = open(pre + "_gbaSpriteRam.bin", "rb").read()
disp = struct.unpack_from("<H", io, 0)[0]


def interesting(t: bytes) -> bool:
    return len({b & 15 for b in t} | {b >> 4 for b in t}) >= 3


def find_all(t: bytes):
    out, i = [], rom.find(t)
    while i >= 0 and len(out) < 4:
        out.append(i)
        i = rom.find(t, i + 1)
    return out


def report(name, tiles):
    hits = collections.Counter()
    miss = 0
    for t in tiles:
        f = find_all(t)
        if not f:
            miss += 1
        for o in f:
            hits[o & ~0xFFF] += 1
    print(f"{name}: {len(tiles)} tiles, {miss} not in ROM; pages",
          ", ".join(f"{k:#x}:{n}" for k, n in sorted(hits.items())))


x0, y0, x1, y1 = rect
for b in range(4):
    if not disp >> (8 + b) & 1:
        continue
    cnt = struct.unpack_from("<H", io, 8 + 2 * b)[0]
    cb, sb = (cnt >> 2 & 3) * 0x4000, (cnt >> 8 & 31) * 0x800
    seen = []
    for ty in range(y0 // 8, (y1 + 7) // 8):
        for tx in range(x0 // 8, (x1 + 7) // 8):
            e = struct.unpack_from("<H", v, sb + (ty * 32 + tx) * 2)[0]
            t = bytes(v[cb + (e & 1023) * 32:][:32])
            if interesting(t) and t not in seen:
                seen.append(t)
    report(f"BG{b} cb={cb:#x} sb={sb:#x}", seen)

one_d = disp >> 6 & 1
SIZES = {(0, 0): (8, 8), (0, 1): (16, 16), (0, 2): (32, 32), (0, 3): (64, 64),
         (1, 0): (16, 8), (1, 1): (32, 8), (1, 2): (32, 16), (1, 3): (64, 32),
         (2, 0): (8, 16), (2, 1): (8, 32), (2, 2): (16, 32), (2, 3): (32, 64)}
spr = []
for i in range(128):
    a0, a1, a2 = struct.unpack_from("<HHH", oam, i * 8)
    if a0 >> 8 & 3 == 2:      # hidden
        continue
    y, x = a0 & 255, a1 & 511
    if y >= 160 and y < 256 - 64:
        continue
    w, h = SIZES.get((a0 >> 14, a1 >> 14), (8, 8))
    if x >= 240 and x < 512 - 64:
        continue
    if not (x < x1 and x + w > x0 and y < y1 and y + h > y0):
        continue
    tile = a2 & 1023
    ts = []
    for r in range(h // 8):
        for c in range(w // 8):
            n = tile + (r * (w // 8) + c if one_d else r * 32 + c)
            t = bytes(v[0x10000 + (n & 1023) * 32:][:32])
            if interesting(t):
                ts.append(t)
    if ts:
        spr.append((i, x, y, w, h, tile, ts))
for i, x, y, w, h, tile, ts in spr:
    report(f"OBJ{i} ({x},{y}) {w}x{h} tile {tile:#x}", ts)
