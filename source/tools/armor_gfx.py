"""Armour name on the MegaMan status screen (graphics text).

The four names are 8x2 tilemaps at ROM 0x7BE7A8 (+0x20 each) over 23 tiles
at ROM 0x7BE4C8 (DMA'd to VRAM 0x06003800 = tile 0x1C0, palette 8).  Colours
are the header style: background 15, outline 3, fill 6.  Each Korean syllable
takes one tile column (same glyphs as the PET menu), so the shared "아머"
tiles are stored once.
"""
from __future__ import annotations

import struct

import pet_menu

TILES_ROM = 0x7BE4C8
N_TILES = 23
FIRST_ID = 0x1C0
PAL = 8
NAMES = [(0x7BE7A8, "노멀아머"), (0x7BE7C8, "히트아머"), (0x7BE7E8, "워터아머"), (0x7BE808, "우드아머")]
START_COL = 2


def colourise(fill):
    h, w = len(fill), len(fill[0])
    out = [[15] * w for _ in range(h)]
    for y in range(h):
        for x in range(w):
            if fill[y][x]:
                out[y][x] = 6
            elif any(0 <= y + dy < h and 0 <= x + dx < w and fill[y + dy][x + dx]
                     for dy in (-1, 0, 1) for dx in (-1, 0, 1)):
                out[y][x] = 3
    return out


def build(rom: bytearray) -> dict:
    slots = {}
    for addr, name in NAMES:
        # outline each syllable inside its own tile column so that the
        # shared "아머" tiles do not depend on the syllable before them
        img = [[15] * 64 for _ in range(16)]
        for i, ch in enumerate(name):
            cell = colourise(pet_menu.glyph_cols(ch)[0])
            for y in range(16):
                img[y][(START_COL + i) * 8:(START_COL + i) * 8 + 8] = cell[y]
        entries = []
        for r in range(2):
            for c in range(8):
                t = pet_menu.enc([row[c * 8:c * 8 + 8] for row in img[r * 8:r * 8 + 8]])
                if t not in slots:
                    if len(slots) >= N_TILES:
                        raise ValueError("armour names need more than 23 tiles")
                    slots[t] = FIRST_ID + len(slots)
                entries.append(PAL << 12 | slots[t])
        struct.pack_into("<16H", rom, addr, *entries)
    blob = b"".join(t for t, _ in sorted(slots.items(), key=lambda kv: kv[1]))
    rom[TILES_ROM:TILES_ROM + len(blob)] = blob
    return {"tiles": len(slots)}
