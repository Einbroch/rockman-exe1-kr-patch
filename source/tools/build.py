"""Build the Korean EXE1 ROM.

  python tools/build.py [--dev] [--out PATH]

Inputs (all under the project):
  Battle Network Rockman EXE (Japan).gba      source ROM (never modified)
  01/02/03 *.ips                              bug-fix patches, applied first
  translations/text/*.json                    {japanese string: korean string}
  translations/overrides.json                 {"ARCHIVE:script:item": korean}

Steps
  1  source + bug fixes -> base (refuses overlapping IPS records)
  2  TextPet extracts every archive of the base (exe1.tpi) -> work/tpl_base
  3  translations replace Japanese string items; dialogue scripts are
     re-wrapped to 20 cells (Korean = 2 cells) and pages longer than 3 lines
     are split with keyWait/clearMsg
  4  every Korean syllable used gets a code (lead D0..E4 + trail)
  5  hooks + glyph banks + comma glyph are written above 8 MiB
  6  TextPet writes the archives back; grown archives move to FREE_SPACE and
     the pointers listed in the index are repointed
  7  audits: no Japanese left (release), every pointer of the index points at
     an archive start, nothing else in the ROM points inside a moved archive
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import charmap  # noqa: E402
import custom_gfx  # noqa: E402
import fontgen  # noqa: E402
import hooks  # noqa: E402
import layout  # noqa: E402
import logo_gfx  # noqa: E402
import armor_gfx  # noqa: E402
import battle_gfx  # noqa: E402
import menu_gfx  # noqa: E402
import pet_menu  # noqa: E402
import result_gfx  # noqa: E402
import title_gfx  # noqa: E402
import tpl  # noqa: E402
from apply_ips import records  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "Battle Network Rockman EXE (Japan).gba"
SRC_SHA1 = "6e42dbd5cdee25851fb55dba060b28e28e4f4e5f"
IPS = sorted(ROOT.glob("0[123]*.ips"))
TEXTPET = ROOT / "external/TextPet-v1.0.0/TextPet.exe"
PLUGINS = ROOT / "external/textpet-plugins"
INDEX = ROOT / "external/textpet-indexes/exe1.tpi"
WORK = ROOT / "work"
TR_DIR = ROOT / "translations/text"
OVERRIDES = ROOT / "translations/overrides.json"
ROM_SIZE = 0x1000000

# archives with no pointer in the index; the game never reaches them
# (no word in the ROM points into them).  Left as they are.
UNREFERENCED = {"64015C", "6E941C", "6FCCB0", "7178CC"}


def textpet(*args):
    r = subprocess.run([str(TEXTPET), *map(str, args)], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if r.returncode != 0 or "FATAL" in r.stdout or "Error" in r.stdout or "rror" in r.stderr:
        raise SystemExit("TextPet failed:\n" + r.stdout + r.stderr)
    return r.stdout


def make_base() -> bytearray:
    src = SRC.read_bytes()
    if hashlib.sha1(src).hexdigest() != SRC_SHA1:
        raise SystemExit("source ROM hash mismatch")
    rom = bytearray(src)
    owner = {}
    for p in IPS:
        for off, payload in records(p.read_bytes()):
            for a in range(off, off + len(payload)):
                if owner.get(a, p) != p:
                    raise SystemExit(f"IPS overlap at {a:#x}")
                owner[a] = p
            rom[off:off + len(payload)] = payload
    if len(IPS) != 3:
        raise SystemExit("expected the three bug-fix IPS files")
    return rom


def extract(base_path: Path, out: Path):
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    textpet("load-plugins", PLUGINS, "game", "exe1", "load-file-index", INDEX,
            "load-file", base_path, "read-text-archives", base_path, "-f", "rom",
            "write-text-archives", out, "-f", "tpl")


# ------------------------------------------------------------- translation

STRINGS = ROOT / "translations/strings.json"


def load_translations():
    ids = {s["id"]: s["jp"] for s in json.loads(STRINGS.read_text(encoding="utf-8"))}
    tr = {}
    for f in sorted(TR_DIR.glob("*.json")):
        for sid, ko in json.loads(f.read_text(encoding="utf-8")).items():
            if sid not in ids:
                raise SystemExit(f"{f.name}: unknown string id {sid}")
            jp = ids[sid]
            if jp in tr and tr[jp] != ko:
                raise SystemExit(f"{f.name}: conflicting translation for {jp!r}")
            tr[jp] = ko
    ov = json.loads(OVERRIDES.read_text(encoding="utf-8")) if OVERRIDES.exists() else {}
    return tr, ov


def cmd(*lines):
    return tpl.Item("cmd", list(lines))


def reflow_dialogue(script, problems, where):
    """Wrap Korean strings of a dialogue script and split overflowing pages."""
    p = layout.Page()
    out = []
    prev_cmd = None
    items = script.items

    def page_ends_with_keywait(i):
        """Does the page holding item i end on a keyWait (player presses A)?
        Auto-advancing pages (wait/clearMsg with a delay, often under
        controlLock) must not get a keyWait: the player cannot press it and
        the game hangs."""
        for nxt in items[i + 1:]:
            if nxt.kind != "cmd":
                continue
            n = layout.cmd_name(nxt)
            if n == "keyWait":
                return True
            # wait/waitSkip only pause typing inside a page; keep looking
            if n in layout.RESET or n in ("jump", "option", "select"):
                return False
        return False

    for idx, it in enumerate(items):
        if it.kind == "cmd":
            n = layout.cmd_name(it)
            if n in layout.RESET or (n == "select" and layout.cmd_param(it, "clear") == "true"):
                p.reset()
                if n in ("end", "waitHold"):
                    p.dead = True
            elif n in layout.MENU:
                p.menu = True
            elif n == "spaceLeft":
                if p.col > int(layout.cmd_param(it, "count") or 0):
                    problems.append(f"{where}: text already past the spaceLeft column")
                p.col = max(p.col, int(layout.cmd_param(it, "count") or 0))
            else:
                p.col += layout.inline_width(it)
            out.append(it)
            prev_cmd = n if n != "mugshotAnimate" else f"mugshotAnimate:{layout.cmd_param(it, 'animation')}"
            continue
        if p.dead and not it.text.strip():
            out.append(it)
            continue
        if not any(charmap.is_hangul(c) for c in it.text):
            # untouched text: just account for it
            for k, seg in enumerate(it.text.split("\n")):
                if k:
                    p.line += 1
                    p.col = 0
                p.col += layout.dlg_width(seg)
            out.append(it)
            continue
        try:
            lines = layout.wrap_text(it.text, p.col)
        except ValueError as e:
            problems.append(f"{where}: {e}")
            out.append(it)
            continue
        # place lines, splitting pages when the box (3 lines) is full
        chunk = []
        for k, ln in enumerate(lines):
            if k:
                if p.line + 1 >= layout.LINES and not p.menu and ln != "":
                    # page break inside this string
                    if not page_ends_with_keywait(idx):
                        problems.append(f"{where}: auto-advancing page needs {len(lines)} lines; shorten the text | {it.orig!r}")
                    if any(chunk):         # TextPet cannot read an empty string
                        out.append(tpl.Item("str", [], "\n".join(chunk), None))
                    talking = prev_cmd == "mugshotAnimate:2"
                    if talking:
                        out.append(cmd("\tmugshotAnimate", "\t\tanimation = 1"))
                    out.append(cmd("\tkeyWait"))
                    out.append(cmd("\tclearMsg", "\t\tdelay = 0"))
                    if talking:
                        out.append(cmd("\tmugshotAnimate", "\t\tanimation = 2"))
                    p.reset()
                    chunk = [ln]
                    p.col = layout.dlg_width(ln)
                    continue
                p.line += 1
                p.col = 0
            chunk.append(ln)
            p.col += layout.dlg_width(ln)
        # a trailing newline that leaves an empty 4th line prints nothing
        if (p.line >= layout.LINES and p.col > 0) or p.col > layout.COLS:
            problems.append(f"{where}: menu page overflows ({p.line + 1} lines, {p.col} cells)")
        if any(chunk) or len(chunk) > 1:
            out.append(tpl.Item("str", [], "\n".join(chunk), None))
    script.items = out


def blit_limits(ar):
    """(max cells per line, max newlines) over the archive's original
    blitter strings: the field a string is drawn into is as wide and tall as
    the widest string the archive was written for."""
    w, r = 1, 0
    for sc in ar.scripts:
        if sc.db == "mmbn1":
            continue
        for it in sc.items:
            if it.kind == "str":
                w = max([w] + [len(x) for x in it.text.split("\n")])
                r = max(r, it.text.count("\n"))
    return w, r


# Command edits that Korean needs.  The armour menu puts two names per row
# with spaceLeft (absolute column) 11; Korean names are 2 cells a syllable,
# so the second column starts at 10 and armour names are at most 4 syllables.
COMMAND_EDITS = {("7BE828", "spaceLeft", "		count = 11"): "		count = 10"}


# what a buffered printItem can hold in a given archive (item ids)
BUFFER_HINT = {"7BE828": [66, 68, 69, 70]}      # the armour menu


def edit_commands(ar, name):
    for sc in ar.scripts:
        for it in sc.items:
            if it.kind != "cmd":
                continue
            for (arch, cmdname, old), new in COMMAND_EDITS.items():
                if arch == name and it.lines[0].strip() == cmdname:
                    it.lines = [new if ln == old else ln for ln in it.lines]


def align_columns(jp: str, ko: str, key: str, problems) -> str:
    """Blitter lines laid out as columns with a run of spaces (mail list:
    sender, then the subject at cell 10) must keep the column where the
    second field starts; the list draws the fields into separate cells, so
    starting early overprints the first glyphs."""
    if "\n" in jp:
        return ko
    m = re.search(r"\S( {3,})(?=\S)", jp)
    if not m:
        return ko
    col = m.end()
    mk = re.search(r"\S( {2,})(?=\S)", ko)
    if not mk:
        problems.append(f"{key}: column layout lost (needs field at cell {col}): {ko!r}")
        return ko
    head, tail = ko[:mk.start() + 1], ko[mk.end():]
    if len(head) >= col:
        problems.append(f"{key}: first field longer than {col - 1} cells: {ko!r}")
        return ko
    return head + " " * (col - len(head)) + tail


def apply_translations(ar: tpl.Archive, name: str, tr, ov, missing, problems):
    edit_commands(ar, name)
    layout.HINT = BUFFER_HINT.get(name)
    lim, rows = blit_limits(ar)
    for sc in ar.scripts:
        for k, it in enumerate(sc.items):
            if it.kind != "str" or not tpl.has_jp(it.text):
                continue
            key = f"{name}:{sc.num}:{k}"
            ko = ov.get(key, tr.get(it.text))
            if ko is None:
                missing.append((name, sc.num, it.text))
                continue
            if sc.db != "mmbn1":
                # blitter string: one cell per character, never re-wrapped
                ko = align_columns(it.text, ko, key, problems)
                for s in ko.split("\n"):
                    if len(s) > lim:
                        problems.append(f"{key}: blitter line {len(s)} > {lim} cells: {s!r}")
                if ko.count("\n") > rows:
                    problems.append(f"{key}: blitter text has too many lines")
            it.text = ko
        if sc.db == "mmbn1":
            reflow_dialogue(sc, problems, f"{name}:{sc.num}")


# ------------------------------------------------------------------ build

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dev", action="store_true", help="allow untranslated strings")
    ap.add_argument("--out", default=str(WORK / "exe1_ko.gba"))
    a = ap.parse_args()

    WORK.mkdir(exist_ok=True)
    base = make_base()
    base_path = WORK / "base" / "exe1_bugfix.gba"
    base_path.parent.mkdir(exist_ok=True)
    base_path.write_bytes(base)
    tpl_base = WORK / "tpl_base"
    stamp = tpl_base / ".sha1"
    sha = hashlib.sha1(base).hexdigest()
    if not stamp.exists() or stamp.read_text() != sha:
        extract(base_path, tpl_base)
        stamp.write_text(sha)

    tr, ov = load_translations()
    missing, problems = [], []
    tpl_ko = WORK / "tpl_ko"
    if tpl_ko.exists():
        shutil.rmtree(tpl_ko)
    tpl_ko.mkdir()
    # widths of the names printItem / printChip insert into dialogue
    for kind, arch in (("printItem", "69DEB4"), ("printChip", "69B6D4")):
        widths = []
        for sc in tpl.parse(tpl_base / f"{arch}.tpl").scripts:
            t = next((it.text for it in sc.items if it.kind == "str"), "")
            t = tr.get(t, t)
            widths.append(0 if (t.startswith("ITEM ") or not t.strip()) else layout.dlg_width(t))
        layout.set_names(kind, widths)
    used = collections.Counter()
    for f in sorted(tpl_base.glob("*.tpl")):
        name = f.stem
        ar = tpl.parse(f)
        if name not in UNREFERENCED:
            apply_translations(ar, name, tr, ov, missing, problems)
        for sc in ar.scripts:
            for it in sc.items:
                if it.kind == "str":
                    used.update(c for c in it.text if charmap.is_hangul(c))
        if name in UNREFERENCED:
            continue        # left byte-identical in the ROM: TextPet skips it
        (tpl_ko / f.name).write_text(tpl.dump(ar), encoding="utf-8")

    # untranslated Japanese left anywhere reachable?
    if missing and not a.dev:
        for m in missing[:20]:
            print("missing:", m)
        raise SystemExit(f"{len(missing)} untranslated strings")
    (WORK / "problems.txt").write_text("\n".join(problems), encoding="utf-8")
    if problems:
        if not a.dev:
            for p in problems[:30]:
                print("layout:", p)
            raise SystemExit(f"{len(problems)} layout problems (work/problems.txt)")

    syllables = [s for s, _ in sorted(used.items(), key=lambda kv: (-kv[1], kv[0]))]
    if len(syllables) > charmap.CAPACITY:
        raise SystemExit("too many syllables")
    (WORK / "syllables.json").write_text(json.dumps(syllables, ensure_ascii=False), encoding="utf-8")

    # TextPet plugins with the Korean table
    plug = WORK / "plugins_ko"
    if plug.exists():
        shutil.rmtree(plug)
    shutil.copytree(PLUGINS, plug)
    (plug / "exe1-utf8.tbl").write_text("\n".join(charmap.build_table(syllables, keep_kana=a.dev)) + "\n", encoding="utf-8")

    rom = bytearray(base) + b"\xff" * (ROM_SIZE - len(base))
    info = hooks.apply(rom)
    dlg, small, bold = fontgen.build_banks(syllables)
    for addr, blob in ((hooks.DLG_BANK, dlg), (hooks.SMALL_BANK, small), (hooks.BOLD_BANK, bold)):
        off = addr - 0x08000000
        rom[off:off + len(blob)] = blob
    assert hooks.DLG_BANK + len(dlg) <= hooks.SMALL_BANK
    assert hooks.SMALL_BANK + len(small) <= hooks.BOLD_BANK
    assert hooks.BOLD_BANK - 0x08000000 + len(bold) <= hooks.FREE_SPACE
    # comma into the record of an unused kanji (E5 4E -> 229 + 0x4E)
    rec = 229 + int(charmap.EXTRA[","][2:], 16)
    off = hooks.FONT_A - 0x08000000 + rec * 64
    rom[off:off + 64] = fontgen.comma_record_a()
    # graphics text
    assert hooks.BOLD_BANK - 0x08000000 + len(bold) <= menu_gfx.NEW_BLOCK < hooks.FREE_SPACE
    assert menu_gfx.NEW_BLOCK + 0x4000 <= logo_gfx.TILES_NEW and logo_gfx.TILES_NEW + 0x8000 <= hooks.FREE_SPACE
    gfx = {"pet_menu": pet_menu.build(rom), "menu_gfx": menu_gfx.build(rom),
           "armor": armor_gfx.build(rom), "title": title_gfx.build(rom),
           "custom": custom_gfx.build(rom), "battle": battle_gfx.build(rom),
           "result": result_gfx.build(rom),
           "logo": logo_gfx.build(rom)}

    out = Path(a.out)
    out.write_bytes(rom)
    textpet("load-plugins", plug, "game", "exe1", "load-file-index", INDEX,
            "load-file", out, "read-text-archives", tpl_ko, "-f", "tpl",
            "write-text-archives", out, "-f", "rom", "-o", hex(hooks.FREE_SPACE))
    rom = bytearray(out.read_bytes())

    audit(base, rom)
    end = max(i for i in range(len(rom) - 1, hooks.FREE_SPACE, -0x1000) if rom[i - 0x1000:i] != b"\xff" * 0x1000)
    end = (end + 0xFFFF) & ~0xFFFF
    rom = rom[:end]
    out.write_bytes(rom)
    print(f"syllables {len(syllables)}  missing {len(missing)}  problems {len(problems)}")
    print(f"hooks {info}")
    print(f"graphics {gfx}")
    print(f"{out}  {len(rom):#x} bytes  sha1 {hashlib.sha1(rom).hexdigest()}")


def audit(base: bytes, rom: bytes):
    """Every index pointer must point at an archive start whose offset table
    is sane; the original archive interiors must not be referenced from
    anywhere except the index slots we know about."""
    import struct
    entries = []
    for ln in INDEX.read_text(encoding="utf-8-sig").splitlines():
        if ln.startswith("//") or ":" not in ln:
            continue
        off, rest = ln.split(":", 1)
        size, _, ptrs = rest.partition("=")
        entries.append((int(off, 16), int(size, 16), [int(p, 16) for p in ptrs.split(",") if p]))
    slots = {p for _, _, ps in entries for p in ps}
    bad = []
    for off, size, ps in entries:
        for p in ps:
            v = struct.unpack_from("<I", rom, p)[0]
            if not 0x08000000 <= v < 0x08000000 + len(rom):
                bad.append(f"slot {p:#x} -> {v:#x}")
                continue
            a = v - 0x08000000
            first = struct.unpack_from("<H", rom, a)[0]
            if first % 2 or first == 0 or first > 0x4000:
                bad.append(f"slot {p:#x} -> {v:#x}: offset table starts with {first:#x}")
    if bad:
        raise SystemExit("pointer audit failed:\n" + "\n".join(bad[:20]))
    # a word anywhere in code/data that equals a script start of an archive
    # that moved would keep the game reading the old Japanese copy
    moved = []
    for off, size, ps in entries:
        if ps and struct.unpack_from("<I", rom, ps[0])[0] != 0x08000000 + off:
            n = struct.unpack_from("<H", base, off)[0] // 2
            starts = {off + struct.unpack_from("<H", base, off + 2 * k)[0] for k in range(n)}
            starts.discard(off)
            moved.append(starts)
    targets = set().union(*moved) if moved else set()
    hits = []
    # Code and its literal pools/tables live below 0x200000; above that are
    # graphics and the archives themselves.  A word whose two halves are both
    # 0x08xx is a halfword table (tile/offset entries), not a pointer.
    for i in range(0, 0x200000 - 3, 4):
        raw = struct.unpack_from("<I", base, i)[0]
        v = raw - 0x08000000
        if (raw & 0xFF00) == 0x0800:
            continue
        if v in targets and i not in slots:
            hits.append(f"{i:#x} -> script start {v:#x}")
    if hits:
        raise SystemExit("references to scripts inside moved archives:\n" + "\n".join(hits[:30]))


if __name__ == "__main__":
    main()
