"""Disassemble Thumb code from a ROM: dis.py rom start end"""
import sys, struct, capstone
rom = open(sys.argv[1], "rb").read()
a, b = int(sys.argv[2], 16) & 0x1FFFFFF, int(sys.argv[3], 16) & 0x1FFFFFF
md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_THUMB)
md.skipdata = True
for i in md.disasm(rom[a:b], 0x08000000 + a):
    extra = ""
    if i.mnemonic == "ldr" and "pc" in i.op_str:
        try:
            imm = int(i.op_str.split("#")[1].rstrip("]"), 16)
            lit = ((i.address + 4) & ~3) + imm
            extra = "  ; =%08x" % struct.unpack_from("<I", rom, lit & 0x1FFFFFF)[0]
        except Exception:
            pass
    print("%08x: %-8s %s%s" % (i.address, i.mnemonic, i.op_str, extra))
