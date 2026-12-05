"""Korean encoding for EXE1.

Byte stream rules of the game (dialogue engine 0x0801363E and the IWRAM
string blitter 0x030070E4):
  00..E4      one glyph (record index = byte)
  E5 t        glyph 229 + t
  E6 t        glyph 484 + t + 1
  E7..FF      commands

Korean adds:  L t  with L in LEADS  ->  syllable index (L - LEADS[0]) * 256 + t
L are hiragana codes, which no translated string uses any more.  The hooks
in hooks.py teach all three decoders (dialogue draw, dialogue layout, blitter)
the new pair, and nothing else in the ROM decodes text (all cmp #0xE5 sites
were enumerated: 0x1366E, 0x136E8, IWRAM 0x03007122).

Kanji records of bank A that Korean does not need are reused for
punctuation Korean needs and the game lacks (comma).
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASE_TBL = ROOT / "external/textpet-plugins/exe1-utf8.tbl"

LEAD_LO = 0xD0
LEAD_HI = 0xE4
LEADS = list(range(LEAD_LO, LEAD_HI + 1))
CAPACITY = len(LEADS) * 256

# extra punctuation drawn into a reused kanji record: char -> table code
EXTRA = {",": "E54E"}       # E54E was 止


def base_table() -> dict[str, str]:
    """code(hex str) -> char, from the TextPet table."""
    out = {}
    for ln in BASE_TBL.read_text(encoding="utf-8-sig").splitlines():
        if "=" not in ln:
            continue
        code, ch = ln.split("=", 1)
        out[code.strip()] = ch
    return out


def is_hangul(ch: str) -> bool:
    return "가" <= ch <= "힣"


def code_of_index(i: int) -> str:
    if i >= CAPACITY:
        raise ValueError(f"syllable index {i} exceeds capacity {CAPACITY}")
    return "%02X%02X" % (LEADS[0] + i // 256, i % 256)


def build_table(syllables: list[str], keep_kana: bool = False) -> list[str]:
    """TextPet table lines for the Korean build."""
    lines = []
    for code, ch in base_table().items():
        if len(code) == 2 and LEAD_LO <= int(code, 16) <= LEAD_HI and not keep_kana:
            continue            # these bytes are lead bytes now (dev builds keep
                                # them so untranslated text still encodes)
        if code in EXTRA.values():
            continue
        lines.append(f"{code}={ch}")
    for ch, code in EXTRA.items():
        lines.append(f"{code}={ch}")
    for i, s in enumerate(syllables):
        lines.append(f"{code_of_index(i)}={s}")
    return lines


def load_syllables(path: Path) -> list[str]:
    return json.loads(path.read_text(encoding="utf-8"))
