"""Render 4bpp glyph records from a ROM to a PNG sheet for inspection."""
import sys
from PIL import Image

PAL = {0: (255, 0, 255), 1: (255, 255, 255), 2: (160, 160, 160), 3: (0, 0, 0)}

def tile(data, off):
    px = []
    for y in range(8):
        row = []
        for x in range(4):
            b = data[off + y * 4 + x]
            row += [b & 15, b >> 4]
        px.append(row)
    return px

def glyph(data, off, w_tiles=1, h_tiles=2, order="col"):
    rows = []
    for ty in range(h_tiles):
        band = [[] for _ in range(8)]
        for tx in range(w_tiles):
            idx = ty * w_tiles + tx if order == "row" else tx * h_tiles + ty
            t = tile(data, off + idx * 32)
            for y in range(8):
                band[y] += t[y]
        rows += band
    return rows

def sheet(data, start, count, per_row=32, w=1, h=2, scale=3, labels=True):
    gw, gh = 8 * w, 8 * h
    img = Image.new("RGB", (per_row * (gw + 1), ((count + per_row - 1) // per_row) * (gh + 1)), (40, 40, 40))
    for n in range(count):
        g = glyph(data, start + n * 32 * w * h, w, h)
        ox, oy = (n % per_row) * (gw + 1), (n // per_row) * (gh + 1)
        for y in range(gh):
            for x in range(gw):
                v = g[y][x]
                img.putpixel((ox + x, oy + y), PAL.get(v, (255, 0, 0)))
    return img.resize((img.width * scale, img.height * scale), Image.NEAREST)

if __name__ == "__main__":
    rom, start, count, out = sys.argv[1], int(sys.argv[2], 0), int(sys.argv[3], 0), sys.argv[4]
    sheet(open(rom, "rb").read(), start, count).save(out)
