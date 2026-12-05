"""Title screen menu words (sprites).

ROM 0x7CBE2C holds two 72x16 words, 18 tiles each, laid out as the three
sprites that show them: 32x16 (tiles 0-7), 32x16 (8-15), 8x16 (16-17), 1D
tile order.  Palette 1: 0 transparent, 1 white, 2/3/4 grey ramp, 5/6 dark
outline.  The Korean is S-Core Dream (smooth like the original), antialiased
into the grey ramp, with a 1px dark outline.
"""
from __future__ import annotations

from PIL import Image, ImageDraw, ImageFont

BASE = 0x7CBE2C
WORDS = ["처음부터", "이어하기"]
FONT = "D:/Games/Kor Patch/CLude/폰트/S-Core_Dream_OTF/SCDream7.otf"
SIZE = 13
W, H = 72, 16
PARTS = ((0, 4), (8, 4), (16, 1))   # (first tile, width in tiles) per sprite


def word_pixels(text: str):
    font = ImageFont.truetype(FONT, SIZE)
    img = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(img)
    l, t, r, b = d.textbbox((0, 0), text, font=font)
    d.text((2 - l, (H - (b - t)) // 2 - t), text, fill=255, font=font)
    a = img.load()
    if r - l + 3 > W:
        raise ValueError(f"title word too wide: {text}")
    px = [[0] * W for _ in range(H)]
    for y in range(H):
        for x in range(W):
            v = a[x, y]
            px[y][x] = 1 if v >= 190 else 2 if v >= 130 else 3 if v >= 70 else 4 if v >= 35 else 0
    out = [row[:] for row in px]
    for y in range(H):
        for x in range(W):
            if px[y][x] == 0 and any(0 <= y + dy < H and 0 <= x + dx < W and px[y + dy][x + dx]
                                     for dy in (-1, 0, 1) for dx in (-1, 0, 1)):
                out[y][x] = 6
    return out


def build(rom: bytearray) -> dict:
    for w, text in enumerate(WORDS):
        px = word_pixels(text)
        for p, (t0, tw) in enumerate(PARTS):
            for k in range(tw * 2):
                ox, oy = p * 32 + (k % tw) * 8, (k // tw) * 8
                tile = bytes(px[oy + y][ox + x] | px[oy + y][ox + x + 1] << 4
                             for y in range(8) for x in range(0, 8, 2))
                off = BASE + (w * 18 + t0 + k) * 32
                rom[off:off + 32] = tile
    return {"words": len(WORDS)}


if __name__ == "__main__":
    import sys
    for t in WORDS:
        for row in word_pixels(t):
            print("".join(".1234 6"[v] for v in row))
        print()
