"""Apply IPS patches in order to a ROM, refusing overlaps between patches."""
import sys, hashlib
from pathlib import Path

def records(data):
    assert data[:5] == b"PATCH", "not IPS"
    i = 5
    while True:
        if data[i:i+3] == b"EOF":
            return
        off = int.from_bytes(data[i:i+3], "big"); i += 3
        size = int.from_bytes(data[i:i+2], "big"); i += 2
        if size == 0:
            n = int.from_bytes(data[i:i+2], "big"); val = data[i+2]; i += 3
            yield off, bytes([val]) * n
        else:
            yield off, data[i:i+size]; i += size

def main():
    src, out, *patches = sys.argv[1:]
    rom = bytearray(Path(src).read_bytes())
    owner = {}
    for p in patches:
        for off, payload in records(Path(p).read_bytes()):
            for a in range(off, off + len(payload)):
                if a in owner and owner[a] != p:
                    sys.exit(f"overlap at {a:#x}: {owner[a]} vs {p}")
                owner[a] = p
            rom[off:off+len(payload)] = payload
            print(f"{Path(p).name}: {off:#08x} +{len(payload)}")
    Path(out).write_bytes(rom)
    print("sha1", hashlib.sha1(rom).hexdigest())

if __name__ == "__main__":
    main()
