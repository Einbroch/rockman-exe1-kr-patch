"""Find Thumb `ldr rX, [pc, #imm]` instructions that load a 32-bit literal value.

usage: litrefs.py rom value [value...]   -> prints literal location and loader address
"""
import sys, struct

def loaders(rom, lit_off):
    out = []
    for pc in range(max(0, lit_off - 1024) & ~1, lit_off, 2):
        h = struct.unpack_from("<H", rom, pc)[0]
        if h >> 11 == 0b01001:
            imm = (h & 0xFF) * 4
            if ((pc + 4) & ~3) + imm == lit_off:
                out.append((pc, (h >> 8) & 7))
    return out

def literal_sites(rom, value):
    b = struct.pack("<I", value)
    i = rom.find(b)
    while i != -1:
        if i % 4 == 0:
            yield i
        i = rom.find(b, i + 1)

if __name__ == "__main__":
    rom = open(sys.argv[1], "rb").read()
    for v in sys.argv[2:]:
        v = int(v, 16)
        for site in literal_sites(rom, v):
            ld = loaders(rom, site)
            print("%08x lit@%06x  loaders: %s" % (v, site, ", ".join("%06x(r%d)" % x for x in ld) or "-"))
