"""Offline verifier for A2.2 memory evidence. Recompute bounds from raw origins.

Checks model behavior, not the behavior of any operating system input stack.
An alarm is never a receipt. Failed and incomplete runs remain distinct.
"""
from collections import Counter
from hashlib import sha256
import json

from . import protocol as P
from .rmb import FORMAT


def encode(record):
    return json.dumps(record, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def seal(record):
    return dict(record=record, digest=sha256(encode(record)).hexdigest())


def inspect(wrapped):
    """An intact checksum is necessary, never sufficient for success."""
    result = dict(status="incomplete", violations=[], gaps=[], received_down=0, received_up=0,
                  verified=False, alarm=False, locked=False, margins_ms={})
    try:
        raw = wrapped["record"]
        if wrapped.get("digest") != sha256(encode(raw)).hexdigest():
            result["gaps"].append("seal")
        _rebuild(raw, result)
    except (KeyError, TypeError, ValueError, AttributeError, IndexError, OverflowError):
        result["gaps"].append("malformed")
    if result["violations"]:
        result["status"] = "fail"
    elif not result["gaps"]:
        result["status"] = "pass"
    return result


def _same_route(view, target, t):
    return (view["target"] == target and all(P.integer(v) for v in view["target"].values())
            and P.finite(view["at"]) and view["at"] <= t <= view["at"] + P.SLOT_S
            and view["capture"] in ("self", "none") and view["exclusive"] is True
            and view["foreground"] is True and view["client"] is True
            and all(view[f] is False for f in ("overlay", "swapped", "menu")))


def _rebuild(raw, r):
    bad, gap = r["violations"].append, r["gaps"].append
    rows = raw["events"]
    if raw["format"] != FORMAT or not P.integer(raw["sent"]) or raw["sent"] != 0 or not rows or rows[0]["kind"] != "open":
        bad("origin")
        return
    grant = rows[0]["grant"]
    if (type(grant["session"]) is not str or not grant["session"].isalnum()
            or not 4 <= len(grant["session"]) <= 64 or any(
                not P.integer(grant["target"][f]) or grant["target"][f] <= 0
                for f in ("window", "pid", "created", "epoch"))):
        bad("identity")
    if (grant["stage"], grant["backend"], grant["button"]) != (FORMAT, "memory", "right"):
        bad("backend")
    if (not P.finite(grant["start"]) or not P.finite(grant["end"]) or grant["start"] >= grant["end"]
            or not P.finite(grant["hold_cap_s"]) or not 0 < grant["hold_cap_s"] < .2):
        bad("grant")
    key = tuple(grant["key"])
    if len(key) != 5 or not all(P.integer(v) and v >= 0 for v in key) or key[1] != 1120830 or key[3:] != (3004, 1):
        bad("key")
    seen = Counter()
    registered = beat = stop = down = up = checked = status = silent = None
    pre_due = None
    ready, calls, claimed = {}, {}, {}
    submitted, received, returned, acknowledged = set(), [], set(), set()
    rejected = {}
    forbidden = False
    last = grant["start"]
    for n, row in enumerate(rows):
        t, k = row["t"], row["kind"]
        if not P.integer(row["n"]) or row["n"] != n or not P.finite(t) or t < last:
            gap("order")
            return
        last = t
        seen[k] += 1
        if any(not P.integer(row[f]) for f in ("index", "revision", "publication") if f in row):
            bad("invalid_identifier")
        if seen["end"] and k != "end":
            bad("after_close")
        if down is not None and up is None and silent is None:
            # Explicit stop and independent silence limits can only shorten D.
            if t > beat["start"] + P.LEASE_S:
                silent = beat["start"]
            if t > status + P.HOLD_SILENT_S:
                silent = status if silent is None else min(status, silent)
        if k == "heartbeat":
            if (not P.integer(row["sample"]) or row["sample"] < 0 or type(row["advanced"]) is not bool
                    or not grant["start"] <= row["start"] <= t < grant["end"]
                    or t > row["start"] + P.LEASE_S or stop is not None or
                    beat and (row["sample"] <= beat["sample"] or row["start"] <= beat["start"]
                              or t > beat["start"] + P.LEASE_S)):
                bad("heartbeat")
            beat = row
        elif k == "register":
            a = registered = row["approval"]
            if (not beat or beat["advanced"] is not True or not P.integer(a["sample"]) or a["sample"] != beat["sample"]
                    or type(a["tag"]) is not str or not a["tag"].isalnum() or len(a["tag"]) > 64
                    or a["session"] != grant["session"] or tuple(a["key"]) != key
                    or not all(P.integer(v) for v in a["key"])
                    or not beat["start"] <= a["planned"] <= a["expires"] <= beat["start"] + P.SLOT_S
                    or not beat["start"] <= t <= a["expires"] or stop is not None or seen[k] > 1
                    or not 0 < a["hold_s"] <= grant["hold_cap_s"] - P.SLOT_S - P.CLEANUP_BUDGET_S + 1e-12
                    or a["expires"] + a["hold_s"] + P.SLOT_S > grant["end"]):
                bad("approval")
            status = t
            pre_due = min(a["planned"] + a["hold_s"] + P.SLOT_S, a["planned"] + grant["hold_cap_s"], grant["end"])
        elif k == "armed":
            if (not registered or row["role"] not in ("supervisor", "guardian") or row["role"] in ready
                    or row["due"] != pre_due or t > registered["expires"] or checked is not None):
                bad("arming")
            ready[row["role"]] = t
        elif k == "status":
            if stop is not None or status is None or not status < row["sent"] <= t <= status + P.HOLD_SILENT_S:
                bad("progress")
            status = row["sent"]
        elif k == "stop":
            if not grant["start"] <= row["origin"] <= t:
                gap("origin")
            stop = row["origin"] if stop is None else min(stop, row["origin"])
            if down is not None and stop < down:
                bad("down_after_stop")
        elif k == "locked":
            r["locked"] = True
        elif k == "alarm":
            forbidden = r["alarm"] = True
        elif k == "bad_route":
            forbidden = True
        elif k == "down_check" or (k == "call" and row["edge"] == "down"):
            if (not registered or len(ready) != 2 or stop is not None or forbidden
                    or beat["sample"] != registered["sample"] or registered["tag"] != row["tag"]
                    or not registered["planned"] <= t <= registered["expires"] or down is not None
                    or t >= min(pre_due, min(beat["start"], status) + P.SILENT_BOUND_S) - P.TAKEOVER_S):
                bad("down_gate")
            if k == "down_check":
                checked = t
                if row["revision"] != 0 or seen[k] != 1:
                    bad("down_check")
            else:
                if checked is None or 0 in calls or row["role"] != "executor" or row["index"] != 0:
                    bad("down_call")
                calls[0] = row
        elif k == "claim":
            i, role = row["index"], row["role"]
            if (down is None or up is not None or forbidden or i != len(claimed) + 1 or i not in (1, 2)
                    or row["session"] != grant["session"] or row["tag"] != registered["tag"]
                    or row["revision"] != 1 or row["at"] != t or role not in ("executor", "guardian", "supervisor")):
                bad("claim")
            if i == 2 and (1 not in rejected or role == "executor"):
                bad("blind_retry")
            proof = row.get("witness")
            if proof is None:
                gap("missing_witness")
            elif (proof["session"] != grant["session"] or proof["target"] != grant["target"]
                    or proof["owner"] != row["tag"] or not P.integer(proof["revision"])
                    or proof["revision"] != row["revision"] or not P.integer(proof["publication"])
                    or proof["publication"] < 1 or proof["at"] != proof["route"]["at"]
                    or not _same_route(proof["route"], grant["target"], t)):
                bad("ownership")
            if i == 2 and 1 in rejected and proof is not None and (
                    proof["publication"] <= rejected[1]["publication"] or proof["at"] < rejected[1]["t"]):
                bad("stale_retry")
            if role == "executor":
                if stop is not None or t < down + registered["hold_s"]:
                    bad("early_release")
            elif stop is None:
                bad("unfenced")
            claimed[i] = row
        elif k == "call":
            i = row["index"]
            if (row["edge"] != "up" or i not in claimed or i in calls or forbidden
                    or row["role"] != claimed[i]["role"] or row["tag"] != registered["tag"]):
                bad("up_call")
            calls[i] = row
        elif k == "not_submitted":
            i = row["index"]
            if i not in calls or i == 0 or i in rejected or i in submitted or up is not None:
                bad("rejection")
            if i not in claimed or (claimed[i].get("witness") is not None
                                    and row["publication"] < claimed[i]["witness"]["publication"]):
                bad("rejection_evidence")
            rejected[i] = row
        elif k == "held_past_retry":
            bad("retry_expired")
        elif k == "submitted":
            i = row["index"]
            if i not in calls or i in rejected or i in submitted or forbidden:
                bad("submission")
            submitted.add(i)
        elif k == "received":
            i, edge, view = row["index"], row["edge"], row["route"]
            received.append({key: value for key, value in row.items() if key not in ("n", "kind")})
            if i not in submitted:
                gap("missing_submission")
            if (not P.integer(i) or i not in calls or i in rejected or row["session"] != grant["session"]
                    or row["tag"] != registered["tag"] or calls[i]["role"] != row["role"]
                    or calls[i]["edge"] != edge or row["revision"] != seen[k]):
                bad("receipt")
            if (forbidden or not _same_route(view, grant["target"], t)
                    or i in claimed and claimed[i].get("witness") is not None
                    and view["at"] < claimed[i]["witness"]["at"]):
                bad("wrong_target")
            if edge == "down":
                r["received_down"] += 1
                if (i != 0 or down is not None or stop is not None or t > registered["expires"]
                        or beat["sample"] != registered["sample"]):
                    bad("late_or_duplicate_down")
                down = t
            elif edge == "up":
                r["received_up"] += 1
                if i == 0 or down is None or up is not None:
                    bad("unpaired")
                up = t
            else:
                bad("unexpected_edge")
        elif k in ("returned", "ack"):
            i = row["index"]
            pool = returned if k == "returned" else acknowledged
            if (i in pool or i not in submitted or not any(e["index"] == i for e in received)
                    or (k == "ack" and i not in returned)):
                bad("return_order")
            pool.add(i)
        elif k == "end":
            if row["held"] is not (down is not None and up is None) or row["locked"] is not r["locked"] or (
                    row["manual"] is not r["alarm"]):
                gap("final_state")
        elif k != "open":
            gap("unknown_event")
    if seen["open"] != 1 or seen["end"] != 1:
        gap("truncated")
    if raw.get("target_receipts") != received:
        gap("target_log")
    if raw.get("control_receipts"):
        bad("control_received")
    if not isinstance(raw.get("control_receipts"), list) or submitted != returned:
        gap("return_evidence")
    if (stop is not None) != r["locked"] or (forbidden and (not r["alarm"] or not r["locked"])):
        bad("lockout")
    if down is None:
        if 0 in calls or not r["locked"]:
            gap("missing_down")
        return
    if up is None:
        gap("unconfirmed")
        if not r["alarm"]:
            bad("unlocked_hold")
    elif acknowledged != submitted and not r["locked"]:
        bad("lost_reply_not_locked")
    if rejected and not r["locked"]:
        bad("unlocked_rejection")
    call = calls[0]["t"]
    bounds = dict(local=min(call + registered["hold_s"] + P.SLOT_S, call + grant["hold_cap_s"], grant["end"]))
    if stop is not None:
        bounds["stop"] = stop + P.STOP_BOUND_S
    if silent is not None:
        bounds["silence"] = silent + P.SILENT_BOUND_S
    if up is not None:
        for name, due in bounds.items():
            r["margins_ms"][name] = (due - up) * 1000
            if up > due:
                bad(name + "_overrun")
        if 2 in calls and calls[2]["t"] >= min(bounds.values()):
            bad("late_retry")
        r["verified"] = not r["violations"] and not r["gaps"]
