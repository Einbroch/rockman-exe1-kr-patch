"""Thumb hooks that teach EXE1's three text decoders the Korean lead bytes.

Sites (all verified by enumerating every `cmp rX, #0xE5` in code):
  A  dialogue draw pass    0x0801366E  (blits one glyph per tick, slot buffer)
  B  dialogue layout pass  0x080136E2  (writes tilemap cells for the page)
  C  string blitter        ROM 0x00180922 = IWRAM 0x03007122 (menus, chip
                           names, descriptions; r6 = font bank given by caller)

Dialogue draws a Korean syllable as TWO cells (16x16, Neo Dunggeunmo Pro):
the left and right halves are consecutive bank records, drawn by the game's
own glyph routine 0x08013744 (r1 = record index relative to 0x08613AF0), so
colour handling and slot bookkeeping stay the game's.

The blitter draws a syllable as ONE cell (Galmuri7, small text): the hook
swaps r6 for the small bank (or the bold bank when the caller passed bank B
0x0861BB50) and calls the game's cell routine 0x03007170, then restores r6
itself (the callee pops back the substituted value).

Calls from ROM hook code into the game use `mov lr, pc; bx rX` (no bl: the
hooks live 8 MiB away, beyond bl range, and keystone mis-encodes far bl).
"""
from __future__ import annotations

import struct

from keystone import KS_ARCH_ARM, KS_MODE_THUMB, Ks

from charmap import LEAD_HI, LEAD_LO

FONT_A = 0x08613AF0
FONT_B = 0x0861BB50

HOOK_BASE = 0x08800000
DLG_BANK = 0x08810030       # (DLG_BANK - FONT_A) % 64 == 0 is required
SMALL_BANK = 0x088C0000
BOLD_BANK = 0x08920000
FREE_SPACE = 0x00A00000     # TextPet relocates grown archives from here

assert (DLG_BANK - FONT_A) % 64 == 0
DLG_INDEX = (DLG_BANK - FONT_A) // 64

ASM = f"""
hook_draw:
    cmp r1, #0xE5
    beq d_e5
    cmp r1, #0xE6
    beq d_e6
    cmp r1, #{LEAD_LO}
    blt d_single
    cmp r1, #{LEAD_HI}
    bgt d_single
    subs r1, #{LEAD_LO}
    lsls r1, r1, #8
    ldrb r0, [r4, #1]
    adds r1, r1, r0
    lsls r1, r1, #1
    ldr r0, d_index
    adds r1, r1, r0
    push {{r1}}
    ldr r2, d_glyph
    mov lr, pc
    bx r2
    pop {{r1}}
    adds r1, #1
    ldr r2, d_glyph
    mov lr, pc
    bx r2
    adds r4, #2
    b d_done
d_e5:
    ldrb r1, [r4, #1]
    adds r1, #0xE5
    b d_two
d_e6:
    ldrb r1, [r4, #1]
    adds r1, #0xE6
    adds r1, #0xFF
d_two:
    ldr r2, d_glyph
    mov lr, pc
    bx r2
    adds r4, #2
    b d_done
d_single:
    ldr r2, d_glyph
    mov lr, pc
    bx r2
    adds r4, #1
d_done:
    movs r0, #0
    ldr r2, d_ret
    bx r2
    .align 2
d_index: .word {DLG_INDEX}
d_glyph: .word 0x08013745
d_ret:   .word 0x080136A7

hook_layout:
    ldrb r1, [r4]
    cmp r1, #0xE7
    bge l_cmd
    cmp r1, #0xE5
    beq l_two
    cmp r1, #0xE6
    beq l_two
    cmp r1, #{LEAD_LO}
    blt l_single
    cmp r1, #{LEAD_HI}
    bgt l_single
    ldr r0, l_cell
    mov lr, pc
    bx r0
    adds r3, #1
    ldr r0, l_cell
    mov lr, pc
    bx r0
    adds r3, #1
    adds r4, #2
    b l_done
l_two:
    ldr r0, l_cell
    mov lr, pc
    bx r0
    adds r3, #1
    adds r4, #2
    b l_done
l_single:
    ldr r0, l_cell
    mov lr, pc
    bx r0
    adds r3, #1
    adds r4, #1
l_done:
    ldr r0, l_loop
    bx r0
l_cmd:
    ldr r0, l_cmdaddr
    bx r0
    .align 2
l_cell:    .word 0x08013789
l_loop:    .word 0x080136DD
l_cmdaddr: .word 0x080136F3

hook_blit:
    cmp r1, #0xE5
    beq b_e5
    cmp r1, #0xE6
    beq b_e6
    cmp r1, #{LEAD_LO}
    blt b_single
    cmp r1, #{LEAD_HI}
    bgt b_single
    subs r1, #{LEAD_LO}
    lsls r1, r1, #8
    ldrb r7, [r0, #1]
    adds r1, r1, r7
    push {{r6}}
    ldr r7, b_bankb
    cmp r6, r7
    bne b_small
    ldr r6, b_bold
    b b_go
b_small:
    ldr r6, b_smallbank
b_go:
    ldr r7, b_cellfn
    mov lr, pc
    bx r7
    pop {{r6}}
    adds r0, #2
    b b_count
b_e5:
    ldrb r1, [r0, #1]
    adds r1, #0xE5
    b b_two
b_e6:
    ldrb r1, [r0, #1]
    adds r1, #0xE6
    adds r1, #0xFF
b_two:
    ldr r7, b_cellfn
    mov lr, pc
    bx r7
    adds r0, #2
    b b_count
b_single:
    ldr r7, b_cellfn
    mov lr, pc
    bx r7
    adds r0, #1
b_count:
    mov r7, sb
    adds r7, #1
    mov sb, r7
    ldr r7, b_loop
    bx r7
    .align 2
b_bankb:     .word {FONT_B}
b_bold:      .word {BOLD_BANK}
b_smallbank: .word {SMALL_BANK}
b_cellfn:    .word 0x03007171
b_loop:      .word 0x03007109
"""


def assemble():
    ks = Ks(KS_ARCH_ARM, KS_MODE_THUMB)
    code = bytes(ks.asm(ASM, HOOK_BASE)[0])
    labels = {}
    for name in ("hook_draw", "hook_layout", "hook_blit"):
        pre = ASM.split(name + ":")[0]
        off = len(bytes(ks.asm(pre, HOOK_BASE)[0])) if pre.strip() else 0
        labels[name] = HOOK_BASE + off
    # ARMv4T runs Thumb-1 only: every instruction must be a 16-bit encoding.
    # Branches to labels are checked by assembling them against a nearby
    # dummy label; everything else on its own.
    for ln in ASM.splitlines():
        t = ln.strip()
        if not t or t.endswith(":") or t.startswith(".") or ".word" in t:
            continue
        op = t.split()[0]
        if op.startswith("b") and op not in ("bx",):
            continue          # label branches: b/bcc are always 16-bit here
        if op == "ldr" and "[" not in t:
            continue          # pc-relative literal loads (ldr rN, label)
        n = len(bytes(ks.asm(t, HOOK_BASE)[0]))
        if n != 2:
            raise SystemExit(f"not a 16-bit Thumb-1 instruction: {t}")
    return code, labels


def site_patch(site_addr: int, target: int, reg: int) -> bytes:
    """`ldr rN,[pc,#k]; bx rN; (nop); .word target|1` at site_addr.

    The literal is placed at the first word-aligned address >= site+4.
    """
    lit = (site_addr + 4 + 3) & ~3
    k = lit - ((site_addr + 4) & ~3)
    out = struct.pack("<HH", 0x4800 | (reg << 8) | (k // 4), 0x4700 | (reg << 3))
    while site_addr + len(out) < lit:
        out += struct.pack("<H", 0x46C0)       # nop (mov r8, r8)
    return out + struct.pack("<I", target | 1)


def apply(rom: bytearray) -> dict:
    code, labels = assemble()
    off = HOOK_BASE - 0x08000000
    rom[off:off + len(code)] = code
    patches = {
        0x0001366E: site_patch(0x0801366E, labels["hook_draw"], 0),
        0x000136E2: site_patch(0x080136E2, labels["hook_layout"], 0),
        # IWRAM copy source: ROM 0x180000 -> 0x03006800
        0x00180922: site_patch(0x03007122, labels["hook_blit"], 7),
    }
    expect = {
        0x0001366E: bytes.fromhex("e52906d0e629"),
        0x000136E2: bytes.fromhex("2178e72904da"),
        0x00180922: bytes.fromhex("e52908d0e629"),
    }
    for a, b in patches.items():
        if rom[a:a + 6] != expect[a]:
            raise SystemExit(f"hook site {a:#x} does not hold the expected code")
        rom[a:a + len(b)] = b
    return {"labels": {k: hex(v) for k, v in labels.items()}, "code_size": len(code)}
