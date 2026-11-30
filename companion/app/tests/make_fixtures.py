"""Writes the app tests' reference data from the Python reader and analysis (companion plan step 5: "test the parsing
with recorded raw bytes").

Usage: python -I make_fixtures.py <fights log.csv> <analysis dir> <out dir>

<fights log.csv>: a log of research/game_state/sekiro_state.py `fights` (the owner's, never a tester's).
<analysis dir>: the repository's analysis/ folder (sekiro_analysis.gamelog.fights is the reference).
Writes, gzip-compressed:
  entries.json.gz   distinct animation records from the log and the entries fights.entries() reads from them
  floats.json.gz    float32 values (as their bits) and Python's "%.3f" / "%.4f" of them, as the logger writes positions
  frames.csv.gz     per frame of the log: t, whether castle Genichiro is there (a castle row with a record), the
                    phase-1/2 character's address; and fights.json.gz, where split_fights() splits the log
Only the game's numbers are in them, no images.
"""
import csv
import gzip
import json
import random
import struct
import sys
from pathlib import Path

log, analysis, out = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
sys.path.insert(0, str(analysis))
from sekiro_analysis.gamelog import fights  # noqa: E402

out.mkdir(parents=True, exist_ok=True)


def dump(name, obj):
    with gzip.GzipFile(out / name, "wb", mtime=0) as fh:
        fh.write(json.dumps(obj, separators=(",", ":")).encode("utf-8"))


rows = list(csv.DictReader(open(log, encoding="utf-8")))
raws, seen = [], set()
rnd = random.Random(20261130)
for r in rows:
    if r["raw"] and r["raw"] not in seen:
        seen.add(r["raw"])
        raws.append(r["raw"])
sample = rnd.sample(raws, min(400, len(raws)))
dump("entries.json.gz", [{"raw": raw, "entries": [[a, tb, ta] for a, tb, ta in fights.entries(raw)]} for raw in sample])

floats = []
for _ in range(2000):
    v = struct.unpack("<f", struct.pack("<f", rnd.uniform(-500.0, 500.0)))[0]
    floats.append(v)
floats += [struct.unpack("<f", struct.pack("<f", v))[0]      # as float32, like the game's numbers
           for v in (0.0, -0.0, 0.0005, -0.0005, 0.0015, 1.0005, -1.0005, 123.4565, 2.5e-4, -2.5e-4)]
dump("floats.json.gz", [{"bits": struct.unpack("<I", struct.pack("<f", v))[0], "f3": f"{v:.3f}", "f4": f"{v:.4f}"}
                        for v in floats])

frames = fights.read_frames(log)
with gzip.GzipFile(out / "frames.csv.gz", "wb", mtime=0) as fh:
    for t, wolf, bosses in frames:
        c7100 = bosses.get("c7100", ("",))[0]
        fh.write(f"{t!r},{1 if bosses else 0},{c7100}\n".encode("ascii"))
dump("fights.json.gz", [[f["start"], f["end"]] for f in fights.split_fights(frames)])
print(len(sample), "records,", len(floats), "floats,", len(frames), "frames,", len(fights.split_fights(frames)), "fights")
