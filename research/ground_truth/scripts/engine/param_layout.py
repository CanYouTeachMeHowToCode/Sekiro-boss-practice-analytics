"""Read PARAM rows by field name, with the Sekiro layout files of a param editor on this machine.

The layouts (SoulsFormats layout XML, one <NAME>.xml per param type, e.g. ATK_PARAM_ST.xml) are a third-party tool's
files: they stay where the tool keeps them and are never committed. Set param_layouts_dir in
research/ground_truth/local.config to the folder holding the Sekiro (SDT) layouts.

Types: s8 u8 s16 u16 s32 u32 f32, b8 (one bit; consecutive b8 fields share a byte, lowest bit first) and dummy8
(<size> bytes of padding). A layout must add up to the row size of the param it reads, or reading refuses: a layout
for another game version would otherwise give wrong values silently. Many Sekiro field names are community guesses
(some are only offsets such as 0x192); read them as labels, not as definitions.
"""
import configparser
import struct
import xml.etree.ElementTree as ET
from pathlib import Path

from bnd_names import LOCAL_CONFIG

FMT = {"s8": "b", "u8": "B", "s16": "h", "u16": "H", "s32": "i", "u32": "I", "f32": "f"}


def layouts_dir():
    cfg = configparser.ConfigParser()
    cfg.read(LOCAL_CONFIG, encoding="utf-8")
    d = cfg["paths"].get("param_layouts_dir")
    if not d:
        raise SystemExit(f"set param_layouts_dir in {LOCAL_CONFIG} (see local.config.example)")
    return Path(d)


class Layout:
    def __init__(self, name):
        root = ET.parse(layouts_dir() / f"{name}.xml").getroot()
        self.fields = []            # (name, offset, struct format or None, bit index or None)
        off, bit = 0, None
        for e in root.iter("entry"):
            n, t = e.findtext("name"), e.findtext("type")
            if t == "b8":
                if bit is None or bit == 8:
                    if bit == 8:
                        off += 1
                    bit = 0
                self.fields.append((n, off, None, bit))
                bit += 1
                continue
            if bit is not None:
                off, bit = off + 1, None
            if t == "dummy8":
                off += int(e.findtext("size") or 1)
                continue
            self.fields.append((n, off, FMT[t], None))
            off += struct.calcsize(FMT[t])
        if bit is not None:
            off += 1
        self.size = off

    def read(self, row):
        if len(row) != self.size:
            raise ValueError(f"layout is {self.size} bytes, row is {len(row)}")
        out = {}
        for n, off, fmt, bit in self.fields:
            v = (row[off] >> bit) & 1 if fmt is None else struct.unpack_from("<" + fmt, row, off)[0]
            if fmt == "f":
                v = round(v, 4)
            out.setdefault(n, v)    # a few layouts repeat a placeholder name; keep the first
        return out
