"""Render a BG layer from a VRAM/palette dump: bgrender.py dumpprefix charbase sb out"""
import struct, sys
from PIL import Image
pre, cb, sb, out = sys.argv[1], int(sys.argv[2], 0), int(sys.argv[3], 0), sys.argv[4]
v = open(pre + "_gbaVideoRam.bin", "rb").read()
p = open(pre + "_gbaPaletteRam.bin", "rb").read()
def col(i):
    c = p[i*2] | p[i*2+1] << 8
    return ((c & 31) * 8, (c >> 5 & 31) * 8, (c >> 10 & 31) * 8)
img = Image.new("RGB", (256, 256), (255, 0, 255))
for ty in range(32):
    for tx in range(32):
        e = struct.unpack_from("<H", v, sb + (ty*32+tx)*2)[0]
        t, hf, vf, pal = e & 1023, e >> 10 & 1, e >> 11 & 1, e >> 12
        for y in range(8):
            for x in range(8):
                sx, sy = (7-x if hf else x), (7-y if vf else y)
                b = v[cb + t*32 + sy*4 + sx//2]
                n = (b >> 4) if sx & 1 else b & 15
                if n:
                    img.putpixel((tx*8+x, ty*8+y), col(pal*16+n))
img.resize((768, 768), Image.NEAREST).save(out)
