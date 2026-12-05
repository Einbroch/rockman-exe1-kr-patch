"""Render raw 4bpp tiles: tilesheet.py rom start ntiles out [per_row] [palette.bin palidx]"""
import sys
from PIL import Image
rom = open(sys.argv[1], "rb").read()
start, n, out = int(sys.argv[2], 0), int(sys.argv[3], 0), sys.argv[4]
per = int(sys.argv[5]) if len(sys.argv) > 5 else 16
pal = None
if len(sys.argv) > 7:
    p = open(sys.argv[6], "rb").read()
    k = int(sys.argv[7])
    pal = []
    for c in range(16):
        v = p[k*32 + c*2] | p[k*32 + c*2 + 1] << 8
        pal.append(((v & 31) * 8, (v >> 5 & 31) * 8, (v >> 10 & 31) * 8))
img = Image.new("RGB", (per * 9, ((n + per - 1) // per) * 9), (255, 0, 255))
for t in range(n):
    for y in range(8):
        for x in range(8):
            b = rom[start + t * 32 + y * 4 + x // 2]
            v = (b >> 4) if x & 1 else (b & 15)
            col = pal[v] if pal else (v * 17, v * 17, v * 17)
            img.putpixel(((t % per) * 9 + x, (t // per) * 9 + y), col)
img.resize((img.width * 3, img.height * 3), Image.NEAREST).save(out)
