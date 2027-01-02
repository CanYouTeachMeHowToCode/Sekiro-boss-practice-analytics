"""Second timing calculation for sealed A2.2 v2 fixtures, independent of the protocol implementation.

Run the normal checker first. This tool intentionally does not import its
state machine, loader or constants. It reconciles the target ledger and
original clocks. It cannot authenticate a real device or grade game results.
"""
import argparse
from collections import Counter
from hashlib import sha256
import json
import math
from pathlib import Path
import sys


def _require(ok, why):
    if not ok:
        raise ValueError(why)


def timings(record):
    events = record["events"]
    grant = events[0]["grant"]
    receipts = record["target_receipts"]
    _require(record["format"] == "a2.2-memory-v2" and record["sent"] == 0, "wrong source")
    _require(events[-1]["kind"] == "end" and not record["control_receipts"], "torn or wrong target")
    _require(receipts == [{k:v for k,v in e.items() if k not in ("kind", "n")}
                          for e in events if e["kind"] == "received"], "ledgers differ")
    _require([e["edge"] for e in receipts] in ([], ["down"], ["down", "up"]), "edge order")
    if not receipts:
        _require(events[-1]["locked"], "unlocked cancellation")
        return "no_down", {}
    for receipt in receipts:
        _require(receipt["session"] == grant["session"] and receipt["route"]["target"] == grant["target"],
                 "mismatched target")
    approval, = [r["approval"] for r in events if r["kind"] == "register"]
    call, = [r["t"] for r in events if r["kind"] == "call" and r["edge"] == "down"]
    _require(approval["planned"] <= call <= receipts[0]["t"] <= approval["expires"], "out of window")
    if len(receipts) == 1:
        _require(events[-1]["locked"] and events[-1]["manual"], "unconfirmed without alarm")
        return "unconfirmed", {}
    release = receipts[1]
    if release["index"] == 2:
        rejected, = [r for r in events if r["kind"] == "not_submitted"]
        retry, = [r for r in events if r["kind"] == "claim" and r["index"] == 2]
        proof = retry["witness"]
        _require(rejected["index"] == 1 and rejected["publication"] < proof["publication"]
                 and rejected["t"] <= proof["at"] <= retry["t"] <= release["t"]
                 and proof["owner"] == approval["tag"], "no fresh recovery evidence")
    at = release["t"]
    bounds = {"local": min(call + approval["hold_s"] + 1/120, call + grant["hold_cap_s"], grant["end"])}
    stops = [r["origin"] for r in events if r["kind"] == "stop"]
    if stops:
        bounds["stop"] = min(stops) + 2/60
    progress = max(r["start"] for r in events if r["kind"] == "heartbeat" and r["t"] <= at)
    executor = max([r["sent"] for r in events if r["kind"] == "status" and r["t"] <= at]
                   + [r["t"] for r in events if r["kind"] == "register"])
    silent = [t for t, limit in ((progress, 3/120), (executor, 2/120)) if at > t + limit]
    if silent:
        bounds["silence"] = min(silent) + (3/120 + 1/60)
    margins = {k: (v-at)*1000 for k,v in bounds.items()}
    _require(all(math.isfinite(v) for v in margins.values()), "invalid margin")
    return ("late" if min(margins.values()) < 0 else "confirmed"), margins


def recount(folder):
    root = Path(folder)
    native = (root/"native.json").exists()
    manifest = json.loads((root/("native.json" if native else "seal.json")).read_bytes())
    stream = root/("native.jsonl" if native else "trials.jsonl")
    digest = sha256()
    counts, denominators, worst, keys = Counter(), Counter(), {}, set()
    with stream.open("rb") as source:
        for line in source:
            digest.update(line)
            item = json.loads(line)
            r = item["record"]
            encoded = json.dumps(r, sort_keys=True, allow_nan=False, separators=(",", ":")).encode()
            _require(sha256(encoded).hexdigest() == item["digest"], "invalid record digest")
            key = (r["case"], r["seed"])
            _require(key not in keys, "duplicate case/seed")
            keys.add(key)
            status, margins = timings(r)
            counts[status] += 1
            for name, margin in margins.items():
                denominators[name] += 1
                if name not in worst or margin < worst[name]["ms"]:
                    worst[name] = dict(ms=margin, case=key[0], seed=key[1])
    _require(keys and digest.hexdigest() == manifest["sha256"], "invalid file digest")
    return dict(runs=len(keys), counts=dict(counts), denominators=dict(denominators), worst=worst)


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("folder")
    try:
        report = recount(args.parse_args().folder)
    except (KeyError, ValueError, AttributeError, TypeError, IndexError, OverflowError, OSError) as error:
        print(f"unverified: {error}", file=sys.stderr)
        return 2
    print(json.dumps(report, sort_keys=True))
    return int(bool(report["counts"].get("late")))


if __name__ == "__main__":
    raise SystemExit(main())
