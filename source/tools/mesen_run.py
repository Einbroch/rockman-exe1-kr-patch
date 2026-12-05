"""Run Mesen 2 headless and muted (--testRunner --noAudio) on a ROM with a
scripted input timeline, capturing screenshots / RAM / savestates.

Timeline file, one command per line (frames are 60 Hz):
  wait N                 idle N frames
  press KEYS N [GAP]     hold KEYS (a+b, start, up ...) N frames, then GAP idle (default 6)
  repeat K press KEYS N [GAP]
  shot NAME              screenshot -> NAME.png
  dump NAME              IWRAM/EWRAM/VRAM/palette/OAM -> NAME_*.bin
  state NAME             savestate -> NAME.mss
  poke ADDR HEX          write bytes to the CPU bus (debug only)
  # comment

usage: mesen_run.py ROM TIMELINE OUTDIR [--load-state FILE] [--timeout S]
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
from pathlib import Path

MESEN = Path("C:/Users/<사용자>/AppData/Local/emucap/mesen2/47801/portable/Mesen.exe")
KEYS = {"a", "b", "l", "r", "start", "select", "up", "down", "left", "right"}

LUA = r'''
local root=ROOT
local ev=EVENTS
local total=TOTAL
local loadpath=LOADSTATE
local frame=0
local loaded=(loadpath==nil)
local held={}
local function write(name,data) local f=assert(io.open(root..'/'..name,'wb')); f:write(data); f:close() end
local REG={{'gbaIntWorkRam',0x8000},{'gbaExtWorkRam',0x40000},{'gbaVideoRam',0x18000},{'gbaPaletteRam',0x400},{'gbaSpriteRam',0x400}}
local function dump(name)
 for _,r in ipairs(REG) do
  local mt=emu.memType[r[1]]
  local t={}
  for i=0,r[2]-1 do t[#t+1]=string.char(emu.read(i,mt)) end
  write(name..'_'..r[1]..'.bin',table.concat(t))
 end
 local io={}
 for i=0,0x5F do io[#io+1]=string.char(emu.read(0x04000000+i,emu.memType.gbaMemory)) end
 write(name..'_io.bin',table.concat(io))
end
local pending={}
emu.addEventCallback(function()
 local keys={a=false,b=false,l=false,r=false,start=false,select=false,up=false,down=false,left=false,right=false}
 for k,_ in pairs(held) do keys[k]=true end
 emu.setInput(keys,0)
end,emu.eventType.inputPolled)
if loadpath~=nil then
 local id
 id=emu.addMemoryCallback(function()
  emu.removeMemoryCallback(id,emu.callbackType.exec,0,0x0fffffff)
  local f=assert(io.open(loadpath,'rb')); local d=f:read('*a'); f:close()
  emu.loadSavestate(d); loaded=true
 end,emu.callbackType.exec,0,0x0fffffff)
end
local function runStateLater(name)
 local id
 id=emu.addMemoryCallback(function()
  emu.removeMemoryCallback(id,emu.callbackType.exec,0,0x0fffffff)
  write(name..'.mss',emu.createSavestate())
 end,emu.callbackType.exec,0,0x0fffffff)
end
emu.addEventCallback(function()
 if not loaded then return end
 frame=frame+1
 local list=ev[frame]
 if list then
  for _,e in ipairs(list) do
   if e[1]=='down' then held[e[2]]=true
   elseif e[1]=='up' then held[e[2]]=nil
   elseif e[1]=='shot' then write(e[2]..'.png',emu.takeScreenshot())
   elseif e[1]=='dump' then dump(e[2])
   elseif e[1]=='state' then runStateLater(e[2])
   elseif e[1]=='poke' then for i,b in ipairs(e[3]) do emu.write(e[2]+i-1,b,emu.memType.gbaMemory) end
   end
  end
 end
 if frame>=total then write('done.txt',tostring(frame)); emu.stop(0) end
end,emu.eventType.endFrame)
'''


def parse(timeline: str):
    events = {}
    f = 0

    def add(at, e):
        events.setdefault(at, []).append(e)

    def press(keys, n, gap):
        nonlocal f
        ks = keys.split("+")
        for k in ks:
            if k not in KEYS:
                raise SystemExit(f"unknown key {k}")
            add(f + 1, ("down", k))
            add(f + 1 + n, ("up", k))
        f += n + gap

    for raw in timeline.splitlines():
        t = raw.split("#")[0].split()
        if not t:
            continue
        if t[0] == "wait":
            f += int(t[1])
        elif t[0] == "press":
            press(t[1], int(t[2]), int(t[3]) if len(t) > 3 else 6)
        elif t[0] == "repeat":
            for _ in range(int(t[1])):
                press(t[3], int(t[4]), int(t[5]) if len(t) > 5 else 6)
        elif t[0] in ("shot", "dump", "state"):
            add(f + 1, (t[0], t[1]))
            f += 1
        elif t[0] == "poke":
            add(f + 1, ("poke", int(t[1], 16), list(bytes.fromhex(t[2]))))
            f += 1
        else:
            raise SystemExit(f"bad line {raw!r}")
    return events, f + 2


def lua_events(events):
    parts = []
    for fr, lst in sorted(events.items()):
        items = []
        for e in lst:
            if e[0] == "poke":
                items.append("{'poke',%d,{%s}}" % (e[1], ",".join(map(str, e[2]))))
            else:
                items.append("{%s,%s}" % (json.dumps(e[0]), json.dumps(e[1])))
        parts.append("[%d]={%s}" % (fr, ",".join(items)))
    return "{" + ",".join(parts) + "}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("rom")
    ap.add_argument("timeline")
    ap.add_argument("out")
    ap.add_argument("--load-state")
    ap.add_argument("--timeout", type=int, default=300)
    a = ap.parse_args()
    out = Path(a.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    for old in out.iterdir():
        if old.is_dir():
            shutil.rmtree(old)
        else:
            old.unlink()
    events, total = parse(Path(a.timeline).read_text(encoding="utf-8"))
    load = None
    if a.load_state:
        load = out / "load.mss"
        shutil.copy2(a.load_state, load)
    lua = (LUA.replace("ROOT", json.dumps(out.as_posix()))
           .replace("EVENTS", lua_events(events))
           .replace("TOTAL", str(total))
           .replace("LOADSTATE", json.dumps(load.as_posix()) if load else "nil"))
    script = out / "run.lua"
    script.write_text(lua, encoding="utf-8")
    rom = out / "rom.gba"
    shutil.copy2(a.rom, rom)       # Mesen keeps its own save next to it
    cmd = [str(MESEN), "--testRunner", "--noAudio", "--enableStdout",
           f"--timeout={a.timeout}", str(script), str(rom)]
    r = subprocess.run(cmd, cwd=MESEN.parent, capture_output=True, timeout=a.timeout + 30)
    (out / "stdout.txt").write_bytes(r.stdout + r.stderr)
    rom.unlink(missing_ok=True)
    print("exit", r.returncode, "done" if (out / "done.txt").exists() else "INCOMPLETE")


if __name__ == "__main__":
    main()
