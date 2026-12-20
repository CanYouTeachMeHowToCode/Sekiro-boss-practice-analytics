"""List a character's behavior states and the animations each plays, from its behavior graph (a Havok TAG0 file).

Usage: python -I beh_states.py <cXXXX.behbnd.dcx> <out.csv>

The behavior graph is Behaviors/cXXXX.hkx inside the behbnd. Every CustomManualSelectorGenerator (CMSG) is named after
the state it selects for, e.g. StandDamageBreak_F_CMSG, and holds hkbClipGenerators whose animationName is the
animation it plays (a000_190000; a050_190100 is animation ID 50190100). Writes one row per state and animation:
state (the CMSG name without _CMSG), anim_id, anim_name, cmsg_anim_id (the CMSG's own animId field).

Only names and IDs are read and written; the game file stays where it is (section 22 of CLAUDE.md).

The TAG0 layout used here (Havok 2016, as in Sekiro): a TAG0 section holds SDKV, DATA (the objects), TYPE (TSTR type
strings, TNA1 type names) and INDX (ITEM: per item a type index in the low 24 bits, flags, offset into DATA and
count). Pointers inside DATA are item indices. Field offsets, checked on c0000: CMSG name at 72, generators array at
152 (an item of 8-byte item indices), animId at 172; hkbClipGenerator name at 72, animationName at 152.
"""
import csv
import re
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from bnd_names import read_dcx  # noqa: E402

CMSG_NAME, CMSG_GENERATORS, CMSG_ANIM = 72, 152, 172
CLIP_ANIM_NAME = 152


def sections(b, start, end):
    out, p = {}, start
    while p < end:
        size = struct.unpack_from(">I", b, p)[0] & 0x3FFFFFFF
        out[b[p + 4:p + 8].decode("latin1")] = (p + 8, p + size)
        p += size
    return out


def varint(b, p):
    x = b[p]
    if x & 0x80 == 0:
        return x, p + 1
    if x & 0xC0 == 0x80:
        return ((x & 0x3F) << 8) | b[p + 1], p + 2
    if x & 0xE0 == 0xC0:
        return ((x & 0x1F) << 16) | (b[p + 1] << 8) | b[p + 2], p + 3
    if x & 0xF8 == 0xE0:
        return ((x & 0x07) << 24) | (b[p + 1] << 16) | (b[p + 2] << 8) | b[p + 3], p + 4
    raise ValueError(f"varint {x:#x} at {p}")


class Tagfile:
    def __init__(self, b):
        self.b = b
        top = sections(b, 0, len(b))
        sec = sections(b, *top["TAG0"])
        self.data = sec["DATA"][0]
        typ, indx = sections(b, *sec["TYPE"]), sections(b, *sec["INDX"])
        self.items = []
        p, q = indx["ITEM"]
        while p + 12 <= q:
            ft, off, cnt = struct.unpack_from("<III", b, p)
            self.items.append((ft & 0xFFFFFF, off, cnt))
            p += 12
        strs = [s.decode("latin1") for s in b[slice(*typ["TSTR"])].split(b"\0")]
        p = typ["TNA1"][0]
        n, p = varint(b, p)
        self.types = [None]
        for _ in range(1, n):
            si, p = varint(b, p)
            nt, p = varint(b, p)
            for _ in range(2 * nt):
                _, p = varint(b, p)
            self.types.append(strs[si])

    def type(self, i):
        return self.types[self.items[i][0]]

    def u32(self, i, o):
        return struct.unpack_from("<I", self.b, self.data + self.items[i][1] + o)[0]

    def i32(self, i, o):
        return struct.unpack_from("<i", self.b, self.data + self.items[i][1] + o)[0]

    def string(self, i):
        _, off, cnt = self.items[i]
        return self.b[self.data + off:self.data + off + cnt - 1].decode("latin1")

    def pointers(self, i):
        _, off, cnt = self.items[i]
        return [struct.unpack_from("<Q", self.b, self.data + off + 8 * j)[0] for j in range(cnt)]


def states(tag):
    """[(state, anim_id, anim_name, cmsg_anim_id)] for every CMSG and each clip it holds."""
    out = []
    for k in range(1, len(tag.items)):
        if tag.type(k) != "CustomManualSelectorGenerator":
            continue
        name = tag.string(tag.u32(k, CMSG_NAME))
        state = name[:-5] if name.endswith("_CMSG") else name
        arr = tag.u32(k, CMSG_GENERATORS)
        for c in (tag.pointers(arr) if arr else []):
            if c and tag.type(c) == "hkbClipGenerator":
                clip = tag.string(tag.u32(c, CLIP_ANIM_NAME))
                m = re.fullmatch(r"a(\d{3})_(\d{6})", clip)
                anim = int(m.group(1)) * 1_000_000 + int(m.group(2)) if m else ""
                out.append((state, anim, clip, tag.i32(k, CMSG_ANIM)))
    return out


def behavior_graph(behbnd):
    b = read_dcx(behbnd)
    count = struct.unpack_from("<I", b, 0x0C)[0]
    entry_size = struct.unpack_from("<Q", b, 0x20)[0]
    for i in range(count):
        off = 0x40 + i * entry_size
        size = struct.unpack_from("<Q", b, off + 0x08)[0]
        data_off = struct.unpack_from("<I", b, off + 0x18)[0]
        name_off = struct.unpack_from("<I", b, off + 0x20)[0]
        end = name_off
        while b[end:end + 2] != b"\x00\x00":
            end += 2
        if "\\Behaviors\\" in b[name_off:end].decode("utf-16-le"):
            return b[data_off:data_off + size]
    raise SystemExit("no Behaviors/*.hkx in " + behbnd)


def main():
    rows = states(Tagfile(behavior_graph(sys.argv[1])))
    with open(sys.argv[2], "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["state", "anim_id", "anim_name", "cmsg_anim_id"])
        w.writerows(rows)
    print(len(rows), "rows,", len({r[0] for r in rows}), "states")


if __name__ == "__main__":
    main()
