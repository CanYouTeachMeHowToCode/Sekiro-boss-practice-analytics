"""Independent reconstruction for A2.1 simulation journals. No process or device clients here."""
from .protocol import HOLD_SILENT_S, SILENT_BOUND_S, SKEW_S, finite, integer

EPS = 1e-9


def confirmed_releases(releases, calls, devices, session, bad, gap):
    """Consume one invocation, target observation and receiver-side edge per confirmed attempt."""
    seen, valid = set(), []
    by_attempt = {r.get("attempt"): r for r in calls}
    for r in releases:
        attempt, who = r.get("attempt"), r["who"]
        if not isinstance(attempt, str) or not attempt:
            gap("release_without_attempt")
            continue
        if attempt in seen:
            bad("release_attempt_reused", who=who, attempt=attempt)
            continue
        seen.add(attempt)
        if r.get("status") != "confirmed":
            continue
        if who == "executor":
            tag, call = r.get("approval"), by_attempt.get(attempt)
            prefix = f"{session}:{tag}:executor:"
        else:
            tag, call = "cleanup", r
            stage = "provisional" if r.get("provisional") else "final"
            prefix = f"{session}:{who}:{stage}:"
        u, recv = devices.get(attempt), r.get("receiver")
        if not u or not u.get("received") or u["role"] != who or u.get("tag") != tag or not attempt.startswith(prefix):
            bad("confirmed_without_receipt", who=who, attempt=attempt)
            continue
        if not isinstance(recv, dict) or not isinstance(recv.get("last"), dict) or not call:
            gap("confirmation_evidence_missing")
            continue
        if not finite(call.get("t_call")) or not finite(call.get("t_return")):
            gap("release_clock_missing")
            continue
        if (call.get("result") != 1 or r.get("ok") is not True or
                who == "executor" and (call.get("approval") != tag or call["seq"] >= r["seq"]) or
                not call["t_call"] - EPS <= u["t"] <= call["t_return"] + EPS or call["t_return"] > r["t"] + EPS or
                recv.get("down") is not False or recv.get("instance") != u.get("instance") or
                any(recv["last"].get(k) != u.get(k) for k in ("seq", "op", "role", "tag", "attempt", "instance"))):
            bad("receipt_mismatch", who=who, attempt=attempt)
            continue
        valid.append((u["seq"], r))
    return valid


def stop_pairs(faults, gap):
    """Earlier completed pairs survive ID reuse. A begin by itself proves no completed stop."""
    open_by_id, done, starts = {}, set(), {}
    for e in faults:
        if e.get("kind") not in ("stop_file_begin", "stop_file"):
            continue
        fid = e.get("id")
        if not isinstance(fid, str) or not fid:
            gap("stop_file_id_missing")
            continue
        if fid in done:
            gap("stop_file_id_reused")
        if e["kind"] == "stop_file_begin":
            if fid in open_by_id:
                gap("stop_file_id_reused")
            open_by_id.setdefault(fid, e)
        else:
            starts[e["seq"]] = open_by_id.pop(fid, e)
            done.add(fid)
    if open_by_id:
        gap("stop_file_unpaired")
    return starts


def silence_bounds(sup, exe, dev, presses, session, bad, gap):
    """Cross-check accepted messages against the writer's journal. Reconstruct gaps *before*
    advancing liveness, including gaps when the key is already neutral by the time of the kill.
    The trigger can have an earlier journal index than the kill it caused.
    """
    sent, bounds, covered = {}, [], set()
    for r in exe:
        if r["kind"] == "xsend":
            m = r.get("msg") or {}
            if not integer(m.get("seq")) or m["seq"] in sent:
                gap("executor_send_sequence")
            else:
                sent[m["seq"]] = m

    def measure(base, stop, reason, snap=None):
        if base is None:
            gap("missing_silence_origin")
            return
        for p in presses:
            d, neutral = p["d"], p["neutral"]
            if d["t"] > stop + EPS or neutral and neutral["t"] <= base + EPS:
                continue
            if snap is not None and (d["seq"] >= snap or neutral and neutral["seq"] <= snap):
                continue
            key = (d["seq"], base)
            if key in covered:
                continue
            covered.add(key)
            entry = dict(fault="executor:" + reason, bound_ms=round(SILENT_BOUND_S * 1000, 3), outcome=p["outcome"],
                         how=p["how"], release_ms=None, in_flight=False, base=base, press_seq=d["seq"])
            if p["how"] == "receipt":
                elapsed = neutral["t"] - base
                entry["release_ms"] = round(elapsed * 1000, 3)
                entry["overdue"] = elapsed > SILENT_BOUND_S + EPS
                if entry["overdue"]:
                    bad("release_bound", fault=entry["fault"], ms=entry["release_ms"])
            bounds.append(entry)

    last_t, last_seq, generation = None, 0, 0
    limit, killing, trigger = HOLD_SILENT_S, False, None
    for r in sup:
        kind = r["kind"]
        if kind == "armed":
            last_t = r["t"]
            limit = r.get("hold_silent_s", HOLD_SILENT_S)
        if kind in ("stop", "revoke", "kill"):
            generation = r.get("gen", generation)
        if kind == "kill":
            killing = True
            base = trigger if trigger is not None else last_t
            if base is not None and finite(r.get("last_seen")) and r["last_seen"] > base + EPS:
                bad("liveness_inflated", reason=r["reason"], ms=round((r["last_seen"] - base) * 1000, 3))
            fence = next((d for d in dev if d["op"] == "fence" and d["role"] == "supervisor"
                          and d["t"] >= r["t"] - EPS), None)
            snap = fence["seq"] if fence else next((d["seq"] for d in dev if d["t"] >= r["t"] - EPS), float("inf"))
            measure(base, r["t"], r["reason"], snap)
        if kind != "xmsg" or killing:
            continue
        seq, mt, received = r.get("mseq"), r.get("mt"), r.get("received")
        m = sent.get(seq) if integer(seq) else None
        raw = r.get("raw")
        if (m and isinstance(raw, dict) and raw != m and m.get("outcome") == "pressed"
                and dict(raw, t_call=m.get("t_call")) == m and any(
                    x["op"] == "down" and x["tag"] == m.get("approval") and x.get("t_call") == m.get("t_call")
                    and x["t"] <= m["t"] + EPS for x in dev)):
            raw = dict(raw, t_call=m.get("t_call"))
        matches = (m and raw == m and mt == m.get("t") and all(r.get(k) == m.get(k) for k in
                   ("type", "session", "state", "gen", "approval", "outcome", "status", "result", "t_call")))
        ordered = (integer(seq) and seq > last_seq and finite(mt) and finite(received) and
                   mt <= received + SKEW_S and (last_seq == 0 or mt >= last_t))
        current = r.get("session") == session and (r["type"] != "status" or r.get("gen") == generation)
        if r.get("why"):
            if matches and ordered and current:
                bad("genuine_message_rejected", mseq=seq, why=r["why"])
            continue
        if not m:
            gap("executor_send_missing")
            continue
        if not (matches and ordered and current):
            bad("executor_message_mismatch", mseq=seq)
            continue
        trigger = None
        if last_t is not None and mt - last_t > limit + EPS:
            trigger = last_t
            measure(last_t, mt, "executor_silent")
        last_t, last_seq = min(mt, received), seq
    return bounds
