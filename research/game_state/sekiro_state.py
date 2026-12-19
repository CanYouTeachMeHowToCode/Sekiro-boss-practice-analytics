"""Read Sekiro's fight state from the running game, read-only (feasibility test, 2026-11-29).

Usage (Sekiro 1.06 running; any Python 3.10+, standard library only):
    python -I sekiro_state.py probe                      Wolf's HP and posture, the loaded enemies near him, the lock-on target
    python -I sekiro_state.py discover <seconds>         waits for a lock-on on Genichiro, then finds the animation ID field
    python -I sekiro_state.py log <out.csv> [--anim <slot>:<offset>]   60 times a second until the game exits
    python -I sekiro_state.py fights <out.csv>          the fight log (log_fights()), 60 times a second until the game exits;
                                                         refuses another game version than 1.06 (plan item 30)
    python -I sekiro_state.py ident                      where a loaded Genichiro holds his entity / NpcParam / AI IDs
    python -I sekiro_state.py modules                    the modules the game has loaded (for mod detection)

Read-only: the process is opened with PROCESS_VM_READ | PROCESS_QUERY_LIMITED_INFORMATION and only ReadProcessMemory is
called. Nothing is written to the game, nothing is injected, the game files are not touched.

Memory layout (Sekiro 1.06; offsets relative to the sekiro.exe module) as GrigLog's SekiroNumbersMod reads it
(github.com/GrigLog/SekiroNumbersMod, NumbersModDll/data.h; only these offsets are used, no code):
    Wolf          [base+0x3D5AAC0] -> +0x8 -> HP +0x18, max +0x1C, posture +0x34, max +0x38
    Wolf position [[[[base+0x3D94970]+0x10]+0x5E8]+0xD8] -> x, y, z at +0x40, +0x44, +0x48
    enemies       [base+0x3D7A1E0] + 0x518: 19 areas; an area holds a count (+0) and an array (+0x8) of 0x38-byte entries
                  whose first field is the character (ChrIns)
    a character   modules [ChrIns+0x1FF8]; data module [modules+0x18]: HP +0x130, max +0x134, posture +0x148, max
                  +0x14C; position [ChrIns+0x98] -> x, y, z at +0xC, +0x1C, +0x2C
    lock-on point chain base+0x3D92828, 0x8, 0x0, 0x28, 0x0, 0x28 (Wolf's ChrIns), 0x1FF8, 0x108, 0x60 -> x, y, z at
                  +0x13C, +0x14C, +0x15C
The current animation ID is not in that list. `discover` looks for it in the locked-on character's module structs:
the int32 fields whose every sampled value is one of Genichiro's TAE animation IDs (research/ground_truth/engine/
c7100_tae_ids.txt, c7110_tae_ids.txt; a000_003076 is 3076) and that change often.
"""
import csv
import ctypes
import ctypes.wintypes as wt
import hashlib
import json
import struct
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
TAE = REPO / "research/ground_truth/engine"
EXE_106_SHA256 = "637ACA527538C0EC6E1F136C8ED66046E95DFBDBB1F51926E134D9916398B856"   # the owner's 1.06 sekiro.exe
EXE_NAME = "sekiro.exe"

PLAYER = 0x3D5AAC0
PLAYER_POS = (0x3D94970, 0x10, 0x5E8, 0xD8)
MAP, AREAS, N_AREAS, ENTRY = 0x3D7A1E0, 0x518, 19, 0x38
MODULES, DATA, HP, POST = 0x1FF8, 0x18, 0x130, 0x148
POS = 0x98
PLAYER_CHR = (0x3D92828, 0x8, 0x0, 0x28, 0x0, 0x28)
LOCK = PLAYER_CHR + (0x1FF8, 0x108, 0x60)
LOCK_XYZ = (0x13C, 0x14C, 0x15C)
N_SLOTS, REGION = 64, 0x1000                          # module table entries and bytes of each module struct sampled

PROCESS_VM_READ, PROCESS_QUERY_LIMITED_INFORMATION = 0x0010, 0x1000
TH32CS_SNAPPROCESS, TH32CS_SNAPMODULE, TH32CS_SNAPMODULE32 = 0x2, 0x8, 0x10
k32 = ctypes.WinDLL("kernel32", use_last_error=True)


class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [("dwSize", wt.DWORD), ("cntUsage", wt.DWORD), ("th32ProcessID", wt.DWORD),
                ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wt.DWORD), ("cntThreads", wt.DWORD),
                ("th32ParentProcessID", wt.DWORD), ("pcPriClassBase", ctypes.c_long), ("dwFlags", wt.DWORD),
                ("szExeFile", ctypes.c_wchar * 260)]


class MODULEENTRY32W(ctypes.Structure):
    _fields_ = [("dwSize", wt.DWORD), ("th32ModuleID", wt.DWORD), ("th32ProcessID", wt.DWORD),
                ("GlblcntUsage", wt.DWORD), ("ProccntUsage", wt.DWORD), ("modBaseAddr", ctypes.c_void_p),
                ("modBaseSize", wt.DWORD), ("hModule", ctypes.c_void_p), ("szModule", ctypes.c_wchar * 256),
                ("szExePath", ctypes.c_wchar * 260)]


k32.CreateToolhelp32Snapshot.restype = wt.HANDLE
k32.CreateToolhelp32Snapshot.argtypes = [wt.DWORD, wt.DWORD]
k32.Process32FirstW.argtypes = k32.Process32NextW.argtypes = [wt.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
k32.Module32FirstW.argtypes = k32.Module32NextW.argtypes = [wt.HANDLE, ctypes.POINTER(MODULEENTRY32W)]
k32.OpenProcess.restype = wt.HANDLE
k32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
k32.ReadProcessMemory.argtypes = [wt.HANDLE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t,
                                  ctypes.POINTER(ctypes.c_size_t)]
k32.QueryFullProcessImageNameW.argtypes = [wt.HANDLE, wt.DWORD, ctypes.c_wchar_p, ctypes.POINTER(wt.DWORD)]
k32.CloseHandle.argtypes = [wt.HANDLE]
k32.GetExitCodeProcess.argtypes = [wt.HANDLE, ctypes.POINTER(wt.DWORD)]


def pointer_like(p):
    return p is not None and 0x10000 <= p < 0x7FFF_FFFF_FFFF


class Game:
    """The running sekiro.exe, opened for reading only."""

    def __init__(self):
        snap = k32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
        pe = PROCESSENTRY32W(dwSize=ctypes.sizeof(PROCESSENTRY32W))
        pid, ok = None, k32.Process32FirstW(snap, ctypes.byref(pe))
        while ok:
            if pe.szExeFile.lower() == EXE_NAME:
                pid = pe.th32ProcessID
                break
            ok = k32.Process32NextW(snap, ctypes.byref(pe))
        k32.CloseHandle(snap)
        if pid is None:
            raise SystemExit("sekiro.exe is not running")
        self.h = k32.OpenProcess(PROCESS_VM_READ | PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not self.h:
            raise SystemExit(f"could not open sekiro.exe for reading (error {ctypes.get_last_error()})")
        snap = k32.CreateToolhelp32Snapshot(TH32CS_SNAPMODULE | TH32CS_SNAPMODULE32, pid)
        me = MODULEENTRY32W(dwSize=ctypes.sizeof(MODULEENTRY32W))
        ok, self.base = k32.Module32FirstW(snap, ctypes.byref(me)), None
        while ok:
            if me.szModule.lower() == EXE_NAME:
                self.base, self.size = me.modBaseAddr, me.modBaseSize
                break
            ok = k32.Module32NextW(snap, ctypes.byref(me))
        k32.CloseHandle(snap)
        if self.base is None:
            raise SystemExit("could not find the sekiro.exe module")
        buf, n = ctypes.create_unicode_buffer(1024), wt.DWORD(1024)
        k32.QueryFullProcessImageNameW(self.h, 0, buf, ctypes.byref(n))
        self.exe = Path(buf.value)
        self.pid = pid

    def running(self):
        code = wt.DWORD()
        return bool(k32.GetExitCodeProcess(self.h, ctypes.byref(code))) and code.value == 259     # STILL_ACTIVE

    def version_ok(self):
        return hashlib.sha256(self.exe.read_bytes()).hexdigest().upper() == EXE_106_SHA256

    def modules(self):
        """(name, path) of every module the game has loaded, from a Toolhelp snapshot (reads only)."""
        snap = k32.CreateToolhelp32Snapshot(TH32CS_SNAPMODULE | TH32CS_SNAPMODULE32, self.pid)
        me = MODULEENTRY32W(dwSize=ctypes.sizeof(MODULEENTRY32W))
        out, ok = [], k32.Module32FirstW(snap, ctypes.byref(me))
        while ok:
            out.append((me.szModule, me.szExePath))
            ok = k32.Module32NextW(snap, ctypes.byref(me))
        k32.CloseHandle(snap)
        return out

    def read(self, addr, n):
        if not pointer_like(addr):
            return None
        buf, got = ctypes.create_string_buffer(n), ctypes.c_size_t()
        if not k32.ReadProcessMemory(self.h, ctypes.c_void_p(addr), buf, n, ctypes.byref(got)) or got.value != n:
            return None
        return buf.raw

    def u64(self, addr):
        b = self.read(addr, 8)
        return struct.unpack("<Q", b)[0] if b else None

    def i32(self, addr):
        b = self.read(addr, 4)
        return struct.unpack("<i", b)[0] if b else None

    def f32s(self, addr, offs):
        vals = []
        for o in offs:
            b = self.read(addr + o, 4)
            if not b:
                return None
            vals.append(struct.unpack("<f", b)[0])
        return tuple(vals)

    def static(self, off):
        return self.base + off            # module-relative (SekiroNumbersMod writes them against 0x140000000)

    def chain(self, offs):
        """deref(deref(...deref(base + offs[0]) + offs[1]...) + offs[-1]), as SekiroNumbersMod's deref_chain."""
        p = self.u64(self.static(offs[0]))
        for o in offs[1:]:
            if not pointer_like(p):
                return None
            p = self.u64(p + o)
        return p if pointer_like(p) else None

    # ---------------------------------------------------------------- the fight state

    def player(self):
        p = self.u64(self.static(PLAYER))
        stats = self.u64(p + 0x8) if pointer_like(p) else None
        if not pointer_like(stats):
            return None
        hp, hpmax, post, postmax = (self.i32(stats + o) for o in (0x18, 0x1C, 0x34, 0x38))
        pos_ptr = self.chain(PLAYER_POS)
        pos = self.f32s(pos_ptr, (0x40, 0x44, 0x48)) if pos_ptr else None
        return {"hp": hp, "hpmax": hpmax, "post": post, "postmax": postmax, "pos": pos, "chr": self.chain(PLAYER_CHR)}

    def character(self, chr_ins):
        mods = self.u64(chr_ins + MODULES)
        data = self.u64(mods + DATA) if pointer_like(mods) else None
        pos_ptr = self.u64(chr_ins + POS)
        if not pointer_like(data) or not pointer_like(pos_ptr):
            return None
        return {"chr": chr_ins, "hp": self.i32(data + HP), "hpmax": self.i32(data + HP + 4),
                "post": self.i32(data + POST), "postmax": self.i32(data + POST + 4),
                "pos": self.f32s(pos_ptr, (0xC, 0x1C, 0x2C)), "modules": mods}

    def enemies(self):
        m = self.u64(self.static(MAP))
        out = []
        if not pointer_like(m):
            return out
        for i in range(N_AREAS):
            area = self.u64(m + AREAS + 8 * i)
            if not pointer_like(area):
                continue
            n, arr = self.i32(area), self.u64(area + 8)
            if not n or not pointer_like(arr) or n > 2000:
                continue
            for j in range(n):
                c = self.u64(arr + j * ENTRY)
                ch = self.character(c) if pointer_like(c) else None
                if ch and ch["pos"]:
                    ch["area"], ch["index"] = i, j
                    out.append(ch)
        return out

    def lock_point(self):
        p = self.chain(LOCK)
        xyz = self.f32s(p, LOCK_XYZ) if p else None
        return xyz if xyz and any(abs(v) > 1e-3 for v in xyz) else None

    def target(self, enemies=None):
        """The loaded character nearest the lock-on point (within 3 m), or None."""
        lock = self.lock_point()
        if lock is None:
            return None
        best, dist = None, 3.0
        for e in enemies if enemies is not None else self.enemies():
            d = sum((a - b) ** 2 for a, b in zip(e["pos"], lock)) ** 0.5
            if d < dist:
                best, dist = e, d
        return best


def tae_ids():
    ids = set()
    for name in ("c7100_tae_ids.txt", "c7110_tae_ids.txt"):
        for line in (TAE / name).read_text(encoding="utf-8").split():
            ids.add(int(line[1:4]) * 1_000_000 + int(line[5:]))
    return ids


def dist(a, b):
    return sum((x - y) ** 2 for x, y in zip(a, b)) ** 0.5 if a and b else float("inf")


def probe():
    g = Game()
    print(f"sekiro.exe pid {g.pid}, module base {g.base:#x}, 1.06 as the owner's: {g.version_ok()}")
    p = g.player()
    if p is None:
        raise SystemExit("Wolf's data is not readable (still on the title screen?)")
    print(f"Wolf: HP {p['hp']}/{p['hpmax']}, posture {p['post']}/{p['postmax']}, position {p['pos']}")
    lock = g.lock_point()
    print(f"lock-on point: {lock}")
    es = sorted(g.enemies(), key=lambda e: dist(e["pos"], p["pos"]))
    print(f"{len(es)} loaded characters; the 10 nearest Wolf:")
    for e in es[:10]:
        print(f"  area {e['area']:2d} #{e['index']:3d}  {dist(e['pos'], p['pos']):6.1f} m  HP {e['hp']}/{e['hpmax']}  "
              f"posture {e['post']}/{e['postmax']}  chr {e['chr']:#x}")
    t = g.target(es)
    print("locked-on character:", f"chr {t['chr']:#x}, HP {t['hp']}/{t['hpmax']}" if t else "none")


def module_regions(g, chr_ins):
    """(slot, address) of the character's module structs: the pointers in its module table."""
    mods = g.u64(chr_ins + MODULES)
    table = g.read(mods, 8 * N_SLOTS) if pointer_like(mods) else None
    if not table:
        return []
    return [(s, p) for s, p in enumerate(struct.unpack(f"<{N_SLOTS}Q", table)) if pointer_like(p)]


def discover(seconds):
    """Sample the locked-on character's module structs ~30 times a second; keep the int32 fields whose every value is
    a Genichiro TAE animation ID, count how often each changes."""
    g, ids = Game(), tae_ids()
    print("waiting for a lock-on (up to 15 minutes)...", flush=True)
    t, until = None, time.perf_counter() + 900
    while t is None and time.perf_counter() < until:
        t = g.target()
        if t is None:
            time.sleep(0.5)
    if t is None:
        raise SystemExit("no lock-on within 15 minutes")
    chr_ins = t["chr"]
    regions = module_regions(g, chr_ins) + [("chr", chr_ins)]
    print(f"locked-on chr {chr_ins:#x} (HP {t['hp']}/{t['hpmax']}), {len(regions)} module structs; sampling {seconds} s")
    alive = {r: None for r in regions}          # offset -> [last value, changes, distinct values]
    n, end = 0, time.perf_counter() + seconds
    while time.perf_counter() < end:
        for r in regions:
            b = g.read(r[1], REGION if r[0] != "chr" else 0x2100)
            if b is None:
                continue
            vals = struct.unpack(f"<{len(b) // 4}i", b)
            if alive[r] is None:
                alive[r] = {o: [v, 0, {v}] for o, v in enumerate(vals) if v in ids}
                continue
            dead = []
            for o, st in alive[r].items():
                v = vals[o]
                if v not in ids:
                    dead.append(o)
                elif v != st[0]:
                    st[0], st[1] = v, st[1] + 1
                    st[2].add(v)
            for o in dead:
                del alive[r][o]
        n += 1
        time.sleep(1 / 30)
    found = [(st[1], len(st[2]), r[0], o * 4, sorted(st[2])[:12]) for r, d in alive.items() if d for o, st in d.items()
             if st[1] >= 5 and len(st[2]) >= 3]
    found.sort(key=lambda x: (x[1], x[0]), reverse=True)
    print(f"{n} samples; fields always holding a Genichiro animation ID, with at least 3 IDs and 5 changes:")
    for changes, distinct, slot, off, vals in found[:15]:
        print(f"  module slot {slot}, offset {off:#x}: {changes} changes, {distinct} different IDs, e.g. {vals}")
    if not found:
        print("  none: fight a little longer (the boss must move), or the ID is stored another way")


def placement_ids():
    """Every placement's entity, NpcParam and NpcThinkParam ID in research/ground_truth/characters/ (genichiro.json;
    owl.json for Owl (Father) and his bird, plan_owl_father.md step 3; owner-confirmed) -> what it is."""
    out = {}
    for f in sorted((REPO / "research/ground_truth/characters").glob("*.json")):
        d = json.loads(f.read_text(encoding="utf-8"))
        for p in d.get("placements", ()):
            add_placement(out, p)
    return out


def add_placement(out, p):
    for k in ("entity", "npc_param", "think_param"):
        if int(p[k]) >= 1000:                       # think_param 1 (no battle AI) would match everywhere
            out.setdefault(int(p[k]), []).append(f"{k} of {p['part']}: {p['encounter']}")


def ident():
    """Where does a loaded Genichiro hold his entity, NpcParam and NpcThinkParam IDs? Searches each loaded character's
    ChrIns, its module structs, and the structs ChrIns points to directly, for those IDs (int32) and for the model
    names c7100 / c7110 (UTF-16)."""
    g, want = Game(), placement_ids()
    names = {s.encode("utf-16-le"): s for s in ("c7100", "c7110")}
    p = g.player() or {}
    es = sorted(g.enemies(), key=lambda e: dist(e["pos"], p.get("pos")))
    print(f"{len(es)} loaded characters")

    def search(label, b, hits):
        for o in range(0, len(b) - 3, 4):
            v = struct.unpack_from("<i", b, o)[0]
            if v in want:
                hits.append((label, o, v, want[v][0]))
        for nb, s in names.items():
            i = b.find(nb)
            while i >= 0:
                hits.append((label, i, s, "model name"))
                i = b.find(nb, i + 2)

    for e in es:
        c, hits = e["chr"], []
        b = g.read(c, 0x2100)
        if b is None:
            continue
        search("ChrIns", b, hits)
        for slot, addr in module_regions(g, c):
            m = g.read(addr, REGION)
            if m:
                search(f"module {slot}", m, hits)
        for o in range(0, len(b) - 7, 8):
            q = struct.unpack_from("<Q", b, o)[0]
            if pointer_like(q):
                m = g.read(q, 0x400)
                if m:
                    search(f"[ChrIns+{o:#x}]", m, hits)
        if hits:
            print(f"\nchr {c:#x}  {dist(e['pos'], p.get('pos')):6.1f} m  HP {e['hp']}/{e['hpmax']}  "
                  f"posture {e['post']}/{e['postmax']}")
            for label, o, v, what in hits:
                print(f"  {label:>18s} +{o:#06x}: {v}  ({what})")


ENTITY, NPC_PARAM, THINK_PARAM = 0x1A24, 0x68, 0x2018   # in ChrIns (ident, 2026-11-30, castle Genichiro phase 1)


def log_fights(out):
    """Every frame (60 a second), one row for Wolf and one for each loaded character whose entity ID is a placement
    in research/ground_truth/characters/ (Genichiro's, Owl's and the bird's), found by ID, not by lock-on. Until the
    game exits. Only on the game version the offsets were read on (1.06): another stops before anything is written (plan
    item 30, 2026-12-19)."""
    g = Game()
    if not g.version_ok():
        raise SystemExit("sekiro.exe is not version 1.06, which the reader was built for: nothing was recorded")
    places = {v: w for v, w in placement_ids().items() if any(x.startswith("entity") for x in w)}
    fields = ["t_perf", "t_unix", "who", "chr", "entity", "npc_param", "think_param", "locked", "hp", "hpmax", "post",
              "postmax", "x", "y", "z", "raw"]

    def raw_of(chr_ins):
        regs = dict(module_regions(g, chr_ins)) if chr_ins else {}
        b = g.read(regs[RAW_SLOT], RAW_LEN) if RAW_SLOT in regs else None
        return b.hex() if b else ""
    ctypes.WinDLL("winmm").timeBeginPeriod(1)
    print(f"logging to {out} 60 times a second: Wolf and every boss placement {sorted(places)}; stops when the "
          f"game exits (or Ctrl+C)", flush=True)
    tracked, last_list, n, seen = {}, -1.0, 0, set()
    wall0, cpu0 = time.perf_counter(), time.process_time()
    with open(out, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(fields)
        nxt = time.perf_counter()
        try:
            while g.running():
                now = time.perf_counter()
                if now - last_list > 1.0:              # the character list changes rarely: once a second
                    tracked, last_list = {}, now
                    for e in g.enemies():
                        ent = g.i32(e["chr"] + ENTITY)
                        if ent in places:
                            tracked[e["chr"]] = (ent, g.i32(e["chr"] + NPC_PARAM), g.i32(e["chr"] + THINK_PARAM))
                            if (e["chr"], ent) not in seen:
                                seen.add((e["chr"], ent))
                                print(f"  {now - wall0:7.1f} s  found entity {ent} (NpcParam {tracked[e['chr']][1]}, "
                                      f"AI {tracked[e['chr']][2]}) at {e['chr']:#x}", flush=True)
                tu = f"{time.time():.4f}"
                p = g.player() or {}
                pos = p.get("pos") or ("", "", "")
                w.writerow([f"{now:.4f}", tu, "wolf", f"{p['chr']:#x}" if p.get("chr") else "", "", "", "", "",
                            p.get("hp", ""), p.get("hpmax", ""), p.get("post", ""), p.get("postmax", ""),
                            *(f"{v:.3f}" if v != "" else "" for v in pos), raw_of(p.get("chr"))])
                lock = g.lock_point()
                for c, (ent, npc, think) in tracked.items():
                    b = g.character(c)
                    if b is None:
                        continue
                    locked = int(lock is not None and dist(b["pos"], lock) < 3.0)
                    w.writerow([f"{now:.4f}", tu, "boss", f"{c:#x}", ent, npc, think, locked, b["hp"], b["hpmax"],
                                b["post"], b["postmax"], *(f"{v:.3f}" for v in b["pos"]), raw_of(c)])
                n += 1
                if n % 1800 == 0:
                    print(f"  {n} frames", flush=True)
                nxt += 1 / 60
                time.sleep(max(0.0, nxt - time.perf_counter()))
        except KeyboardInterrupt:
            pass
    wall = time.perf_counter() - wall0
    print(f"{n} frames -> {out}; this process used {(time.process_time() - cpu0) / max(wall, 1e-9):.1%} of one CPU "
          f"core over {wall:.0f} s")


def list_modules():
    g = Game()
    for name, path in g.modules():
        print(f"  {name:28s} {path}")


RAW_SLOT, RAW_LEN = 2, 0x120     # discover (2026-11-29, castle Genichiro): module 2 holds the animation IDs at 0x100 and
                                 # in ten 0x14-byte entries from 0x20; logged whole until the overlay says which is which


def log(out, anim):
    g = Game()
    slot, off = (int(anim.split(":")[0]), int(anim.split(":")[1], 0)) if anim else (RAW_SLOT, 0x100)
    fields = ["t_perf", "t_unix", "wolf_hp", "wolf_hpmax", "wolf_post", "wolf_postmax", "wolf_anim", "target_chr",
              "boss_hp", "boss_hpmax", "boss_post", "boss_postmax", "boss_anim", "dist_m", "boss_raw", "wolf_raw"]

    def raw_of(chr_ins):
        regs = dict(module_regions(g, chr_ins)) if chr_ins else {}
        b = g.read(regs[RAW_SLOT], RAW_LEN) if RAW_SLOT in regs else None
        return b.hex() if b else ""
    ctypes.WinDLL("winmm").timeBeginPeriod(1)       # 1 ms sleeps (Python 3.10's sleep is otherwise ~15.6 ms on Windows)
    print(f"logging to {out} 60 times a second; stops when the game exits (or Ctrl+C)", flush=True)
    enemies, last_list, target, n = [], -1.0, None, 0
    wall0, cpu0 = time.perf_counter(), time.process_time()
    with open(out, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(fields)
        nxt = time.perf_counter()
        try:
            while g.running():
                now = time.perf_counter()
                if now - last_list > 1.0:              # the character list changes rarely: once a second
                    enemies, last_list = g.enemies(), now
                p = g.player() or {}
                t = g.target(enemies)
                if t is not None:
                    target = t["chr"]
                b = g.character(target) if target else None

                def anim_of(chr_ins):
                    regs = dict(module_regions(g, chr_ins)) if chr_ins and slot is not None else {}
                    return g.i32(regs[slot] + off) if slot in regs else ""
                w.writerow([f"{now:.4f}", f"{time.time():.4f}", p.get("hp", ""), p.get("hpmax", ""), p.get("post", ""),
                            p.get("postmax", ""), anim_of(p.get("chr")), f"{target:#x}" if target else "",
                            *(b[k] if b else "" for k in ("hp", "hpmax", "post", "postmax")),
                            anim_of(target), f"{dist(b['pos'], p.get('pos')):.2f}" if b and p.get("pos") else "",
                            raw_of(target), raw_of(p.get("chr"))])
                n += 1
                if n % 600 == 0:
                    print(f"  {n} rows", flush=True)
                nxt += 1 / 60
                time.sleep(max(0.0, nxt - time.perf_counter()))
        except KeyboardInterrupt:
            pass
    wall = time.perf_counter() - wall0
    print(f"{n} rows -> {out}; this process used {(time.process_time() - cpu0) / max(wall, 1e-9):.1%} of one CPU core over {wall:.0f} s")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "probe":
        probe()
    elif cmd == "discover":
        discover(float(sys.argv[2]) if len(sys.argv) > 2 else 60)
    elif cmd == "ident":
        ident()
    elif cmd == "fights":
        log_fights(sys.argv[2])
    elif cmd == "modules":
        list_modules()
    elif cmd == "log":
        log(sys.argv[2], sys.argv[sys.argv.index("--anim") + 1] if "--anim" in sys.argv else None)
    else:
        print(__doc__)
