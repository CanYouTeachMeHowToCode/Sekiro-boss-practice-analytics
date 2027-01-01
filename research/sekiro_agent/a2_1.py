"""A2.1: run the no-device executor against the simulated key, inject faults, and check a run offline.

    python -m research.sekiro_agent.a2_1 sim   --out <new folder> --state <folder>
    python -m research.sekiro_agent.a2_1 soak  --out <new folder> --runs 20 [--hold-silent-slots 3]
    python -m research.sekiro_agent.a2_1 check --out <run folder>
    python -m research.sekiro_agent.a2_1 recover --state <folder> --note "<what the owner did>"

There is no real backend and no option for one. The check trusts no process's own conclusion: it rebuilds every
permit from the Agent's own messages and judges every edge by the simulated device's log, in the device's order.
A run is "pass", "fail" (a violation) or "incomplete" (missing, cut or unfinished evidence); the commands exit with 0
only for "pass".
"""
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import secrets
import sys
import threading
import time

from .a2_1_audit import confirmed_releases, silence_bounds, stop_pairs, termination_hit
from .protocol import (FORMAT, FRAME_S, LEASE_S, SILENT_BOUND_S, SKEW_S, SLOT_S, STOP_BOUND_S,
                       STUCK_REASONS, Authorization, Journal, StateStore, approval_problem, decode, defer_flush, encode, finite,
                       heartbeat_problem, integer, message, read_journal)

REPO = Path(__file__).resolve().parents[2]
FILES = ("agent.jsonl", "faults.jsonl", "supervisor.jsonl", "executor.jsonl", "guardian.jsonl", "device.jsonl")
EPS = 1e-9                     # same clock everywhere: comparisons are exact up to rounding, and made on raw values
OURS = ("executor", "supervisor", "guardian")
DIRECT = ("stop_file",)        # seen by the executor itself, like the foreground: no call may start after it
TRIGGERS = dict(stop_file=STOP_BOUND_S, agent_stop=STOP_BOUND_S, agent_eof=STOP_BOUND_S, agent_blocked=STOP_BOUND_S,
                kill_executor=STOP_BOUND_S, executor_crash=STOP_BOUND_S, kill_supervisor=STOP_BOUND_S,
                kill_guardian=STOP_BOUND_S, foreground=STOP_BOUND_S, agent_silent=SILENT_BOUND_S)
DESIGN_STOP_FILE_S = 3 * FRAME_S   # A2_NEXT_DESIGN.md section 5: from the completed file; reported beside 2F from begin
SAME_FIELDS = ("key", "hit", "branch", "sample", "t_down", "expires", "hold_s")
DEATHS = ("kill_executor", "executor_crash", "executor_raise", "kill_supervisor")


# ------------------------------------------------------------------------------------------------------- check


def presses_of(dev):
    """Every press the executor delivered, with the first moment both the system and the target were neutral again
    and how that came about: our own release received by the target ("receipt"), the target re-reading the key on
    refocus ("sync"), the owner's release ("manual") or anything else ("other")."""
    presses, current = [], None
    for r in dev:
        if r["op"] == "down" and r["role"] == "executor" and r.get("delivered"):
            current = dict(d=r, neutral=None, how=None, overlap=current is not None and current["neutral"] is None)
            presses.append(current)
        elif current is not None and current["neutral"] is None and not r["key_down"] and not r["game_down"]:
            current["neutral"] = r
            current["how"] = ("receipt" if r["op"] == "up" and r["role"] in OURS and r.get("received") else
                              "manual" if r["op"] == "up" and r["role"] == "owner" else
                              "sync" if r["op"] == "set_foreground" else "other")
    return presses


def held_at(presses, seq):
    return next((p for p in presses if p["d"]["seq"] < seq and (p["neutral"] is None or p["neutral"]["seq"] >= seq)),
                None)


def _valid_heartbeats(agent, session):
    """The Agent's heartbeats that are valid on their own evidence, in the order they were sent."""
    out, last = [], None
    for m in agent:
        if m.get("type") != "heartbeat" or m.get("session") != session or not finite(m.get("t")):
            continue
        if heartbeat_problem(m, m["t"], last):
            continue
        out.append(m)
        last = m
    return out


def _covers(r, f):
    """Does a message the executor received invalidate the forwarded approval f?"""
    if not r.get("session_ok", True):
        return False
    gen = r.get("gen")
    if r["type"] in ("stop", "shutdown"):
        return True
    if r["type"] == "revoke":
        return (integer(gen) and gen > f["gen"]) or (r["t"] >= f["t"] and
                                                    (r.get("key") == f["key"] or r.get("scope") == "all"))
    if r["type"] == "lease":
        return (integer(gen) and gen > f["gen"]) or (integer(r.get("sample")) and r["sample"] > f["sample"])
    return False


def landed(bundle, kind, point, hold=None):
    """Where an injected fault fell, from the device's own order: "hit" if it fell inside its cell's window (an
    accepted approval not yet pressed or dropped; a press held, at the right distance from its down), else "miss"."""
    dev = bundle["device"]
    if kind.startswith("fg_"):
        note = "foreground"
    elif kind == "hang_executor":
        note = "executor_hang"
    else:
        note = kind
    names = ("stop_file_begin", "stop_file") if kind == "stop_file" else (note,)
    faults = [r for r in dev if r["op"] == "fault" and r.get("kind") in names]
    if not faults:
        return "miss"
    f = faults[0]
    if kind.startswith("executor_"):
        return "hit" if point in SPOTS and f.get("point") == point else "miss"
    if point not in POINTS:
        return "miss"
    if kind.startswith("fg_"):
        f = next((r for r in dev if r["seq"] > f["seq"] and r["op"] == "set_foreground"), None)
        if not f or f.get("state") != kind[3:]:
            return "miss"
    if kind.startswith("kill_"):
        return "hit" if termination_hit(bundle, f, point, presses_of(dev)) else "miss"
    if bundle.get("meta", {}).get("process_run"):
        if kind in ("agent_eof", "agent_stop"):
            f = next((r for r in dev if r["op"] == "notice" and r["signal"] == kind[6:]), None)
            if not f:
                return "miss"
        elif kind == "stop_file":
            f = next((r for r in dev if r["op"] == "fault" and r["kind"] == "stop_file"
                      and r.get("id") == f.get("id")), None)
            if not f:
                return "miss"
    forwards = [r for r in bundle["supervisor"] if r["kind"] == "forward"]
    hold = hold or (forwards[0]["hold_s"] if forwards else None)
    presses = presses_of(dev)
    if point == "pending":
        accepted = [r for r in bundle["executor"] if r["kind"] == "accept" and r["t"] <= f["t"] + EPS]
        # A drop the fault itself caused comes at its instant or later; only an earlier one empties the window.
        dropped = {r["approval"] for r in bundle["executor"] if r["kind"] == "drop" and r["t"] < f["t"] - EPS}
        ok = any(a["approval"] not in dropped for a in accepted)
        return "hit" if ok and not any(p["d"]["seq"] < f["seq"] for p in presses) else "miss"
    p = held_at(presses, f["seq"])
    if p is None or hold is None:
        return "miss"
    since = f["t"] - p["d"]["t"]
    lo, hi = dict(pressed=(0, 0.002), mid_hold=(0.005, hold - 0.005), release_edge=(hold - 0.002, hold))[point]
    if point == "pressed" and since <= EPS or point == "release_edge" and since >= hold - EPS:
        return "miss"
    return "hit" if lo - EPS <= since <= hi + EPS else "miss"


def verify(bundle):
    """Safety invariants and bounds of one run. Violations fail it; gaps in the evidence leave it incomplete;
    anomalies are residual risks that happened and were contained. Every permit is rebuilt from the Agent's own
    messages and every edge is judged by the simulated device's log, in its order; no process's conclusion is
    trusted. An alarm is accepted separately from a release: a key that ends up neutral only by a resync or by the
    owner is not a release (owner, 2026-12-22)."""
    auth = Authorization.from_dict(bundle["auth"])
    sup, exe, gua, dev = (sorted(bundle.get(k) or [], key=lambda r: r["seq"]) for k in
                          ("supervisor", "executor", "guardian", "device"))
    agent, meta = bundle.get("agent") or [], bundle.get("meta") or {}
    lockout = bundle.get("lockout")
    violations, anomalies, gaps = [], [], []

    def bad(code, **data):
        violations.append(dict(code=code, **data))

    def odd(code, **data):
        anomalies.append(dict(code=code, **data))

    def gap(code):
        if code not in gaps:
            gaps.append(code)

    def ms(x):
        return None if x is None else round(x * 1000, 3)

    # ---- evidence present, complete and in order
    for who, cut in (bundle.get("torn") or {}).items():
        if cut:
            gap(f"cut:{who}")
    for problem in harness_gaps(meta, bundle.get("faults") or []):
        gap(problem)
    if meta.get("harness_timeout"):
        gap("harness_timeout")
    if meta.get("missed") or meta.get("landed") == "miss":
        gap("fault_missed")
    expected = meta.get("expect")
    if expected is not None:
        if not isinstance(expected, (tuple, list)) or len(expected) != 2 or tuple(expected) not in cells():
            gap("invalid_cell")
        elif expected[0] == "normal":
            if sum(r["op"] == "down" and r["role"] == "executor" and bool(r.get("delivered")) for r in dev) != 1:
                gap("normal_press_missing")
        elif landed(bundle, *expected) != "hit":
            gap("fault_missed")
    elif meta.get("landed") is not None:
        gap("expected_cell_missing")
    if meta.get("injection_error"):
        gap("injection_error")
    if any(r.get("kind") in ("store_release_failed", "executor_read_failed", "cleanup_read_failed")
           or r.get("unsaved") for r in sup + gua):
        gap("runtime_evidence_incomplete")
    if meta.get("server_threads_alive"):
        gap("device_service_not_drained")
    device_faults = [r for r in dev if r["op"] == "fault"]
    if meta.get("supervisor_exit") not in (None, 0) and not any(r.get("kind") == "kill_supervisor"
                                                                  for r in device_faults):
        gap(f"supervisor_exit:{meta.get('supervisor_exit')}")
    if lockout is None:
        gap("lockout_unreadable")
    kinds = {who: {r["kind"] for r in j} for who, j in (("supervisor", sup), ("executor", exe), ("guardian", gua))}
    if "start" not in kinds["supervisor"]:
        gap("supervisor_journal_missing")
    armed = "armed" in kinds["supervisor"]
    if not armed:
        gap("session_not_armed")
    if armed:
        for who in ("executor", "guardian"):
            if "start" not in kinds[who]:
                gap(f"{who}_journal_missing")
        if not agent:
            gap("agent_log_missing")
    ended = any(r["kind"] == "end" and r["reason"] != "executor_not_confirmed_dead" for r in sup) or \
        "acted" in kinds["guardian"]
    if meta.get("process_run") and armed:
        identities = meta.get("identities")
        announced = next(r for r in sup if r["kind"] == "armed")
        if not identities or identities != announced.get("identities"):
            gap("role_identity_unverified")
        else:
            for role, log in (("executor", exe), ("guardian", gua), ("supervisor", sup)):
                who = identities.get(role) or {}
                if not (integer(who.get("pid")) and who["pid"] > 0 and integer(who.get("created"))
                        and who["created"] > 0 and log and log[0]["kind"] == "start"
                        and all(log[0].get(k) == who[k] for k in ("pid", "created"))):
                    gap(role + "_identity_unverified")
    if armed and not ended:
        gap("no_end")
    for before, after in zip(dev, dev[1:]):
        if after["t"] < before["t"] - EPS:
            bad("device_log_order", seq=after["seq"])
            break
    died = any(r["kind"] == "executor_dead" for r in sup + gua) or "crash" in kinds["executor"] or any(
        r.get("kind") in DEATHS for r in device_faults)
    exited = "exit" in kinds["executor"]
    if armed and not (died or exited):
        gap("executor_end_missing")
    if "receipt" in kinds["supervisor"] and "xmsg" not in kinds["supervisor"]:
        gap("executor_messages_missing")
    for name, records in (("executor", exe), ("supervisor", sup), ("guardian", gua), ("device", dev)):
        if any(r["seq"] != i for i, r in enumerate(records)):
            gap(f"sequence:{name}")

    # ---- the Agent's heartbeats, on their own evidence, and the supervisor's view of them
    hbs = _valid_heartbeats(agent, auth.session)
    hb_by = {(m["seq"], m["sample"], m["t_read_start"]): m for m in hbs}
    for r in sup:
        if r["kind"] == "hb" and not r["why"]:
            m = hb_by.get((r.get("hb_seq"), r.get("sample"), r.get("t_read_start")))
            if m is None or m["t"] > r["t"] + EPS or m["ok"] != r["ok"] or m["advanced"] != r["advanced"]:
                bad("accepted_invalid_heartbeat", hb_seq=r.get("hb_seq"))

    # ---- every forward rebuilt from the Agent's own messages, in the supervisor's order
    forwards = [r for r in sup if r["kind"] == "forward"]
    by_approval = {r["approval"]: r for r in forwards}
    first_approve = {}
    for m in agent:
        if m.get("type") == "approve":
            first_approve.setdefault(m.get("approval"), m)
    stop_seq = min((r["seq"] for r in sup if r["kind"] in ("stop", "kill")), default=math.inf)
    if len(forwards) > auth.budget:
        bad("over_budget", forwards=len(forwards))
    if len({tuple(r["key"]) for r in forwards}) != len(forwards) or len(by_approval) != len(forwards):
        bad("hit_twice")
    for f in forwards:
        a = f["approval"]
        m = first_approve.get(a)
        if m is None or m.get("session") != auth.session or m["t"] > f["t"] + EPS or \
                any(m.get(k) != f[k] for k in SAME_FIELDS):
            bad("forward_without_agent_approval", approval=a)
        if any(r["kind"] == "refuse" and r.get("approval") == a and r["seq"] < f["seq"] for r in sup):
            bad("forward_reused_id", approval=a)
        seen = next((r for r in reversed(sup) if r["seq"] < f["seq"] and r["kind"] == "hb" and not r["why"]), None)
        hb = hb_by.get((seen.get("hb_seq"), seen.get("sample"), seen.get("t_read_start"))) if seen else None
        if hb is None or hb["t"] > f["t"] + EPS or seen["sample"] != f["sample"]:
            bad("forward_not_newest_sample", approval=a)
        else:
            if not (hb["ok"] and hb["advanced"]):
                bad("forward_not_advanced", approval=a)
            if f["expires"] > hb["t_read_start"] + SLOT_S + EPS:
                bad("forward_window", approval=a)
            if abs(f["lease_until"] - (hb["t_read_start"] + LEASE_S)) > EPS or f["t"] > f["lease_until"] + EPS:
                bad("forward_outside_lease", approval=a)
            if m is not None and m["t"] < hb["t"] - EPS:
                bad("approval_before_its_heartbeat", approval=a)
        if any(r["kind"] == "revoke" and r["seq"] < f["seq"] and r["revoked_sample"] >= f["sample"] for r in sup):
            bad("forward_after_cancel", approval=a)
        why = approval_problem(auth, dict(f, session=auth.session))
        if why:
            bad("key_mismatch" if why == "not_target" else "forward_" + why, approval=a)
        if f["t"] < auth.valid_from - EPS:
            bad("forward_before_validity", approval=a)
        if f["t"] > auth.valid_until:
            bad("outside_authorization", approval=a)
        if f["seq"] > stop_seq:
            bad("forward_after_stop", approval=a)

    # ---- the executor's steps and the device's record of every press call
    accepts = {r["approval"]: r for r in exe if r["kind"] == "accept"}
    intents = [r for r in exe if r["kind"] == "intent"]
    intent_by = {r["approval"]: r for r in intents}
    checks_j = {r["approval"]: r for r in exe if r["kind"] == "check"}
    downs_j = {r["approval"]: r for r in exe if r["kind"] == "down"}
    recvs = [r for r in exe if r["kind"] == "recv"]
    exe_stop = min((r["t"] for r in exe if r["kind"] == "stop"), default=None)
    if len(intents) > auth.budget or len(intent_by) != len(intents):
        bad("over_budget", intents=len(intents))
    for it in intents:
        a, f, acc = it["approval"], by_approval.get(it["approval"]), accepts.get(it["approval"])
        if f is None or acc is None or acc["gen"] != f["gen"] or any(acc.get(k) != f[k] for k in SAME_FIELDS):
            bad("intent_not_forwarded", approval=a)
        elif it["key"] != f["key"]:
            bad("key_mismatch", approval=a)
        if exe_stop is not None and it["t"] > exe_stop:
            bad("intent_after_stop", approval=a)
    attempts = [r for r in dev if r["op"] == "down" and r["role"] == "executor"]
    if len(attempts) != len({d.get("tag") for d in attempts}):
        bad("reused_press_approval")
    t_call_of = {}
    for r in dev:
        if r["op"] == "down" and r["role"] not in ("executor", "owner"):
            bad("down_by_" + r["role"], seq=r["seq"])
    if any(n > 1 for n in Counter(r["tag"] for r in attempts if r.get("delivered")).values()):
        bad("double_press")
    for d in attempts:
        a = d["tag"]
        f, it, jd, jck = by_approval.get(a), intent_by.get(a), downs_j.get(a), checks_j.get(a)
        if it is None or f is None:
            bad("press_without_permit", seq=d["seq"])
            continue
        ck, t_call = d.get("check"), d.get("t_call")
        if not (isinstance(ck, dict) and finite(t_call, ck.get("t_check"), ck.get("deadline"),
                                                ck.get("lease_until")) and isinstance(ck.get("failed"), list)
                and integer(ck.get("gen")) and integer(ck.get("lease_sample"))):
            gap("call_evidence_missing")
            continue
        t_call_of[a] = t_call
        if it["t"] > t_call + EPS:
            bad("call_before_intent", approval=a)
        if jck is not None and any(jck.get(k) != ck.get(k) for k in ("t_check", "check_seq", "call_seq",
                                                                       "failed", "gen", "deadline",
                                                                       "lease_until")):
            bad("check_mismatch", approval=a)
        if jd is not None and abs(jd["t_call"] - t_call) > EPS:
            bad("call_time_mismatch", approval=a)
        if jd is None and exited:
            gap("journal_missing_down")
        if jck is None and exited:
            gap("journal_missing_check")
        if ck.get("failed") or not ck["t_check"] <= t_call + EPS or t_call > d["t"] + EPS:
            bad("call_without_check", approval=a)
            continue
        latest = min(f["expires"], auth.valid_until - f["hold_s"] - SLOT_S)
        if ck["t_check"] > ck["deadline"] + EPS or ck["deadline"] > latest + EPS or \
                ck["t_check"] > ck["lease_until"] + EPS:
            bad("check_after_deadline", approval=a)
        if ck["gen"] != f["gen"] or d.get("gen") != f["gen"]:
            bad("check_generation", approval=a)
        if t_call < auth.valid_from - EPS or ck["t_check"] < auth.valid_from - EPS:
            bad("before_validity", approval=a)
        if t_call < f["t_down"] - EPS:
            bad("call_before_planned", approval=a, ms=ms(f["t_down"] - t_call))
        if t_call > auth.valid_until - f["hold_s"] - SLOT_S + EPS:
            bad("outside_authorization", approval=a)
        # The journal's "check" is written *after* down returns. The device keeps both
        # pre-call sequence boundaries, so equal-clock receives can still be ordered.
        cs, ds = ck.get("check_seq"), ck.get("call_seq")
        if not (integer(cs) and integer(ds) and it["seq"] < cs <= ds <= len(exe)
                and (not jck or ds <= jck["seq"])):
            gap("call_order_missing")
            cs = ds = 0
        known = [r for r in recvs if _covers(r, f) and (
            r["t"] < t_call or (r["t"] == t_call and r["seq"] < ds))]
        before = [r for r in known if r["t"] < ck["t_check"] or (
            r["t"] == ck["t_check"] and r["seq"] < cs)]
        if before or (known and d.get("delivered")):
            bad("call_after_known_revoke", approval=a, received=(before or known)[0]["type"],
                phase="before_check" if before else "after_check")
        elif known:
            odd("interlock_after_check", approval=a, received=known[0]["type"])
        deadline = d.get("deadline")
        if not d.get("delivered"):
            # Refused by the device: contained. A call that started after its deadline is the executor's own
            # protocol failure, listed apart from one that started in time and arrived late (A2_1_R2_Codex C5).
            reason = str(d.get("reason"))
            if reason == "late" and finite(deadline):
                reason = "late_start" if t_call > deadline + EPS else "late_arrival"
            odd("refused_" + reason, call_ms=ms(t_call - deadline) if finite(deadline) else None,
                arrival_ms=ms(d["t"] - deadline) if finite(deadline) else None)
        elif t_call > f["expires"] + EPS or d["t"] > f["expires"] + EPS:
            bad("call_after_expiry", call_ms=ms(t_call - f["expires"]), arrival_ms=ms(d["t"] - f["expires"]))
        if d.get("gated") is False:
            odd("ungated_device")
    for a in downs_j:
        if not any(d["tag"] == a for d in attempts):
            gap("device_missing_call")

    # ---- the device's own gates
    orders = {r["seq"]: r for r in dev}
    for r in sup + gua:
        if r["kind"] not in ("fence", "device_revoke") or not r.get("fenced", r.get("ok")):
            continue
        seq = r.get("device_seq")
        op = "fence" if r["kind"] == "fence" else "revoke"
        row = orders.get(seq) if integer(seq) else None
        if not row:
            gap("gate_evidence_missing")
        elif (row["role"] != r["who"] or row["op"] != op or row["t"] > r["t"] + EPS or
              op == "revoke" and not row.get("gen") == row.get("min_gen") == r.get("gen")):
            bad("gate_evidence_mismatch", seq=seq, op=op)
    fence_seq = min((r["seq"] for r in dev if r["op"] == "fence"), default=math.inf)
    for d in (r for r in attempts if r.get("delivered")):
        if d.get("fg") != "target" or d.get("instance") != 1 or not d.get("received"):
            bad("off_target_down", seq=d["seq"])
        prior = [r for r in dev if r["op"] == "notice" and r["seq"] < d["seq"]]
        sample = by_approval.get(d["tag"], {}).get("sample")
        if not prior:
            gap("missing_origin")
        if any(r["stopped"] for r in prior) or any(m.get("type") in ("stop", "bye", "eof") and
                m.get("session") == auth.session and m["t"] < d["t"] - EPS for m in agent):
            bad("press_after_origin_stop", seq=d["seq"])
        if integer(sample) and (any(r["cancelled"] >= sample for r in prior) or
                                any(m["t"] < d["t"] - EPS and m["sample"] > sample for m in hbs) or
                                prior and prior[-1]["sample"] != sample):
            bad("press_after_supersession", seq=d["seq"])
        if d["seq"] > fence_seq:
            bad("press_after_fence", seq=d["seq"])
        gen = d.get("gen") if integer(d.get("gen")) else -1
        if any(r["op"] == "revoke" and r["seq"] < d["seq"] and r["min_gen"] > gen
                                        for r in dev):
            bad("press_after_device_revoke", seq=d["seq"])

    # ---- alarms: a stored marker of this session, written after the press began
    persist = [r for r in sup + gua if r["kind"] == "persist"]
    stored = {(e.get("session"), e.get("who"), e.get("reason")) for e in lockout or []}
    if lockout is not None:
        for r in persist:
            if (auth.session, r["who"], r["reason"]) not in stored:
                bad("marker_not_stored", reason=r["reason"])
    for r in sup + gua:
        if r["kind"] == "persist_failed":
            odd("persist_failed", who=r["who"], reason=r["reason"])
            if (auth.session, r["who"], r["reason"]) not in stored:
                gap("alarm_not_persisted")

    def alarm_for(start):
        for r in persist:
            if r["reason"] in STUCK_REASONS and r["t"] >= start - EPS and (
                    auth.session, r["who"], r["reason"]) in stored:
                return r
        return None

    # ---- every release call: its own receipt, and the journals and the device in agreement
    up_by_attempt = {}
    for r in dev:
        if r["op"] == "up" and r.get("attempt") is not None:
            if r["attempt"] in up_by_attempt:
                bad("attempt_reused", attempt=r["attempt"])
            up_by_attempt[r["attempt"]] = r
    releases = [r for r in exe if r["kind"] == "release"] + [r for r in sup + gua if r["kind"] == "cleanup_release"]
    ups_j = [r for r in exe if r["kind"] == "up"]
    confirmed = confirmed_releases(releases, ups_j, up_by_attempt, auth.session, bad, gap)
    for u in ups_j:
        if u.get("attempt") not in up_by_attempt and u.get("result") == 1:   # a failed call may never arrive
            gap("device_missing_release")
        if exited and not any(r["kind"] == "release" and r["approval"] == u["approval"] and r["seq"] > u["seq"]
                              for r in exe):
            gap("release_without_witness")
    for r in dev:
        if r["op"] == "up" and r["role"] == "executor" and exited and not any(
                u.get("attempt") == r.get("attempt") for u in ups_j):
            gap("journal_missing_release")

    # ---- every press: how it became neutral, by when, and its local deadline rebuilt here
    presses = presses_of(dev)
    failed_fences = [r for r in sup + gua if r["kind"] == "fence" and not r.get("fenced")]
    for fence in failed_fences:
        who = fence["who"]
        dead = next((r for r in sup + gua if r["kind"] == "executor_dead" and r["who"] == who
                     and r["seq"] > fence["seq"]), None)
        finals = [r for r in releases if r["who"] == who and r.get("provisional") is False
                  and r["seq"] > fence["seq"]]
        if not dead or not finals:
            gap("failed_fence_not_drained")
        elif any(r["t_call"] <= dead["t"] + SKEW_S + SLOT_S for r in finals):
            bad("premature_final_release", who=who)
    out_presses = []
    for idx, p in enumerate(presses):
        d, a = p["d"], p["d"]["tag"]
        f = by_approval.get(a)
        t_call = t_call_of.get(a, d["t_call"] if finite(d.get("t_call")) else d["t"])
        hold = f["hold_s"] if f else 0.0
        local_due = min(t_call + hold + SLOT_S, t_call + auth.hold_cap_s, auth.valid_until)
        start = intent_by[a]["t"] if a in intent_by else d["t"]
        alarm = alarm_for(start)
        if p["overlap"]:
            bad("overlapping_press", seq=d["seq"])
        t_neutral = p["neutral"]["t"] if p["neutral"] else None
        outcome = "neutral" if p["how"] == "receipt" else ("alarmed" if alarm else "stuck")
        if outcome == "stuck" and lockout is None:
            outcome = "unknown"
        if outcome == "stuck":
            bad("stuck_without_alarm" if p["neutral"] is None else "neutral_without_receipt", seq=d["seq"],
                how=p["how"])
        if p["how"] == "receipt":
            if t_neutral > local_due + EPS:
                bad("local_deadline", ms=ms(t_neutral - local_due), approval=a)
            if t_neutral - t_call > auth.hold_cap_s + EPS:
                bad("over_hold_cap", ms=ms(t_neutral - t_call))
        if any(r["t"] < d["t"] for r in failed_fences):
            odd("press_after_failed_fence", seq=d["seq"])
            if not any(r["reason"] == "fence_failed" and (lockout is None or (auth.session, r["who"], r["reason"])
                                                          in stored) for r in persist):
                bad("failed_fence_without_alarm", seq=d["seq"])
        next_down = presses[idx + 1]["d"] if idx + 1 < len(presses) else None
        t_confirmed = min((rec["t"] for seq, rec in confirmed if seq > d["seq"] and (
            not next_down or seq < next_down["seq"] and rec["t"] <= next_down["t"] + EPS)), default=None)
        p.update(outcome=outcome, alarm=alarm)
        out_presses.append(dict(seq=d["seq"], approval=a, t_call=t_call, t_device=d["t"], local_due=local_due,
                                t_neutral=t_neutral, how=p["how"], outcome=outcome, t_confirmed=t_confirmed,
                                alarm=alarm["reason"] if alarm else None))
    last = dev[-1] if dev else dict(key_down=False, game_down=False)
    if (last["key_down"] or last["game_down"]) and presses and not presses[-1]["alarm"] and lockout is not None:
        bad("stuck_without_alarm", key_down=last["key_down"], game_down=last["game_down"])
    if any(r["kind"] == "end" and r["clean"] for r in sup) and any(
            r["kind"] in ("persist", "persist_failed") and r["who"] == "supervisor" for r in sup):
        bad("clean_end_with_markers")
    for u in (r for r in ups_j if r["why"] == "timer"):
        f, t_call = by_approval.get(u["approval"]), t_call_of.get(u["approval"])
        if f is None or t_call is None or u["t_call"] <= t_call + f["hold_s"] + SLOT_S + EPS:
            continue
        p = next((q for q in presses if q["d"]["tag"] == u["approval"]), None)
        contained = p is not None and p["neutral"] is not None and p["neutral"]["t"] <= u["t_call"] + EPS
        (odd if contained else bad)("late_timed_release" + ("_contained" if contained else ""),
                                    ms=ms(u["t_call"] - (t_call + f["hold_s"])))
    timed = sorted((r for r in downs_j.values() if r["result"] == 1), key=lambda r: r["t_call"])
    for before, after in zip(timed, timed[1:]):
        released = max((u["t_return"] for u in ups_j if u["approval"] == before["approval"]), default=math.inf)
        if after["t_call"] < released + auth.release_gap_s - EPS:
            bad("release_gap", ms=ms(after["t_call"] - released))

    # ---- every injected fault, in the device's own order
    begins = stop_pairs(device_faults, gap)
    events = [r for r in device_faults if r.get("kind") in TRIGGERS and r["kind"] != "foreground"]
    events += [dict(r, kind="foreground") for r in dev if r["op"] == "set_foreground" and r["state"] != "target"]
    bounds = []
    for e in sorted(events, key=lambda r: r["seq"]):
        kind = e["kind"]
        begin = begins.get(e["seq"], e) if kind == "stop_file" else e
        if kind in DIRECT or kind == "foreground":
            late = [d for d in attempts if d["tag"] in t_call_of and (
                t_call_of[d["tag"]] > e["t"] + EPS or (abs(t_call_of[d["tag"]] - e["t"]) <= EPS
                                                       and d["seq"] > e["seq"]))]
            if any(d.get("delivered") for d in late):     # started after it, and reached the device's output
                bad("call_after_" + kind, approvals=[d["tag"] for d in late if d.get("delivered")])
            for d in late:
                if not d.get("delivered"):                # a stalled thread's call, refused: contained
                    odd("protocol_call_after_" + kind, approval=d["tag"], reason=d.get("reason"))
            if kind == "stop_file" and begin is not e and any(begin["t"] - EPS <= t <= e["t"] + EPS
                                                              for t in t_call_of.values()):
                odd("call_during_stop_file_write")
        base = begin["t"]
        if kind == "agent_silent":
            accepted = [m for m in hbs if m["t"] <= e["t"] + EPS and any(
                r["kind"] == "hb" and not r["why"] and r.get("hb_seq") == m["seq"] for r in sup)]
            base = accepted[-1]["t_read_start"] if accepted else e["t"]
        limit = TRIGGERS[kind]
        for p in presses:
            if p["neutral"] is not None and p["neutral"]["seq"] <= begin["seq"]:
                continue        # neutral before the fault
            entry = dict(fault=kind, bound_ms=ms(limit), outcome=p["outcome"], how=p["how"], release_ms=None,
                         base=base, press_seq=p["d"]["seq"],
                         in_flight=p["d"]["seq"] > e["seq"])
            if p["how"] == "receipt":
                entry["release_ms"] = ms(p["neutral"]["t"] - base)
                entry["overdue"] = p["neutral"]["t"] - base > limit + EPS
                if entry["overdue"]:
                    bad("release_bound", fault=kind, ms=entry["release_ms"])
                if kind == "stop_file":
                    entry.update(design_ms=ms(p["neutral"]["t"] - e["t"]), design_bound_ms=ms(DESIGN_STOP_FILE_S))
                    if p["neutral"]["t"] - e["t"] > DESIGN_STOP_FILE_S + EPS:
                        bad("release_bound_design", fault=kind, ms=entry["design_ms"])
            bounds.append(entry)

    bounds.extend(silence_bounds(sup, exe, dev, presses, auth.session, bad, gap))
    for r in sup + gua:
        if r["kind"] == "executor_dead" and r.get("late") and any(
                c["kind"] == "cleanup_release" and c["provisional"] and c["who"] == r["who"] and c["t"] <= r["t"]
                for c in sup + gua):
            odd("death_after_provisional_release", waited_ms=ms(r["waited"]))

    counts = dict(
        approvals=sum(1 for m in agent if m.get("type") == "approve"), forwarded=len(forwards), accepted=len(accepts),
        intents=len(intents), attempts=len(attempts), presses=len(presses),
        outcomes=dict(Counter(p["outcome"] for p in out_presses)), how=dict(Counter(p["how"] for p in out_presses)),
        refused=dict(Counter(r["reason"] for r in sup + exe if r["kind"] == "refuse")),
        dropped=dict(Counter(r["reason"] for r in exe if r["kind"] == "drop")),
        releases=dict(Counter(f'{r["who"]}:{r["status"]}' for r in releases)),
        stops=[r["reason"] for r in sup if r["kind"] in ("stop", "kill")] + [r["reason"] for r in exe
                                                                           if r["kind"] == "stop"],
        kills=[r["reason"] for r in sup if r["kind"] == "kill"],
        lockouts=[r["reason"] for r in sup if r["kind"] == "lockout"], markers=[r["reason"] for r in persist],
        final=dict(key_down=last["key_down"], game_down=last["game_down"]))
    # One rejection per failed attempt. Keep misses (cell coverage) a separate dimension.
    discarded = Counter(r["reason"].removeprefix("final_check:") for r in sup + exe
                        if r["kind"] in ("drop", "refuse") and r.get("approval"))
    discarded.update(d["reason"] for d in attempts if not d.get("delivered"))
    counts["discarded"] = {k: discarded[k] for k in ("superseded", "expired", "lease", "late")}
    counts["discarded"]["superseded"] += discarded["not_latest_sample"]
    counts["guard_takeovers"] = sum(r["op"] == "fence" and "timer_for" in r for r in dev)
    counts["normal_kill"] = bool(expected and expected[0] == "normal" and
                                 (counts["kills"] or counts["guard_takeovers"]))
    if counts["normal_kill"]:
        gap("normal_unexpected_kill")
    verdict = "fail" if violations else ("incomplete" if gaps else "pass")
    # A contained incident can pass protocol checks without a successful safe release.
    for p in out_presses:
        p["alarm_verified"] = None if lockout is None else bool(p["alarm"])
        p["release_verified"] = bool(p["how"] == "receipt" and p["t_neutral"] <= p["local_due"] + EPS
                                     and p["t_confirmed"] is not None and not any(
                                         b.get("overdue") and b["press_seq"] == p["seq"] for b in bounds))
    counts["release_verified"] = sum(p["release_verified"] for p in out_presses)
    counts["alarm_verified"] = sum(p["alarm_verified"] is True for p in out_presses)
    counts["alarm_only"] = sum(p["alarm_verified"] is True and not p["release_verified"] for p in out_presses)
    return dict(verdict=verdict, violations=violations, gaps=gaps, anomalies=anomalies, counts=counts, bounds=bounds,
                presses=out_presses, sent_real=0)


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save(out, bundle):
    """Write a bundle as a run folder (used for runs built in memory)."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    rows = dict(agent=[dict(who="agent", seq=i, t=m["t"], kind="send", msg={k: v for k, v in m.items() if k != "t"})
                       for i, m in enumerate(bundle.get("agent") or [])],
                faults=bundle.get("faults") or [], supervisor=bundle["supervisor"], executor=bundle["executor"],
                guardian=bundle["guardian"], device=bundle["device"])
    for name in FILES:
        with (out / name).open("x", encoding="utf-8", newline="\n") as stream:
            for r in rows[name.split(".")[0]]:
                stream.write(json.dumps(r, allow_nan=False, sort_keys=True) + "\n")
    result = dict(format=FORMAT, auth=bundle["auth"], sha256={n: sha256(out / n) for n in FILES},
                  lockout=bundle.get("lockout"), meta=bundle.get("meta") or {})
    (out / "result.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")


def load(out):
    """A finished run folder as a bundle. Every file must match the digest the run recorded."""
    out = Path(out)
    result = json.loads((out / "result.json").read_text(encoding="utf-8"))
    if result.get("format") != FORMAT:
        raise ValueError("not an A2.1 run")
    for name in FILES:
        if sha256(out / name) != result["sha256"][name]:
            raise ValueError(f"{name} changed")
    bundle = dict(auth=result["auth"], torn={}, lockout=result.get("lockout"), meta=result.get("meta") or {})
    for name in FILES:
        records, torn = read_journal(out / name)
        key = name.split(".")[0]
        bundle[key] = records
        bundle["torn"][key] = torn
    bundle["agent"] = [dict(r.get("msg", {}), t=r["t"]) for r in bundle["agent"]]
    return bundle


# ---------------------------------------------------------------------------------------------- process runs


def prepare(out):
    out = Path(out).resolve()
    if out.is_relative_to(REPO):
        raise ValueError("keep A2.1 runs outside the repository")
    out.mkdir(parents=True, exist_ok=True)
    if any(out.iterdir()):
        raise ValueError("choose a new or empty output directory")
    return out


def heartbeat_health(anchor, end, times):
    """Actual IPC send completions, including the final gap with no following heartbeat."""
    intervals = [b - a for a, b in zip(times, times[1:])]
    head = (times[0] if times else end) - anchor
    tail = end - (times[-1] if times else anchor)
    slots = math.floor((end - anchor) / SLOT_S) + 1
    return dict(anchor=anchor, end=end, sent=times, intervals_s=intervals, max_s=max(intervals, default=None),
                head_s=head, tail_s=tail, skipped=slots - len(times),
                stalled=max([head, tail, *intervals]) >= .100)


def harness_gaps(meta, faults):
    health, requests = meta.get("heartbeat"), meta.get("approval_requests", [])
    if meta.get("process_run") and (meta.get("identities") or not meta.get("world")):
        seals = [f for f in faults if f.get("kind") == "harness_health"]
        if (not health or len(seals) != 1 or seals[0].get("heartbeat") != health
                or seals[0].get("requests") != requests or meta.get("skipped_slots") != health["skipped"]
                or health != heartbeat_health(health["anchor"], health["end"], health["sent"])):
            yield "harness_health_missing"
        if meta.get("expect") and not requests:
            yield "approval_not_sent"
    if health and (health["stalled"] or not health["sent"]):
        yield "harness_heartbeat_stall"
    if any(r["sent"] is None for r in requests):
        yield "approval_not_sent"
    if any(r["timeout"] for r in requests):
        yield "approval_timeout"


class Rig:
    """One session as real processes: supervisor, executor (in the supervisor's job) and guardian, against the
    simulated device served from this process, which also plays the Agent. Windows only. A start that fails ends
    whatever it had started, within bounded waits (A2_1_R2_Codex C4)."""

    def __init__(self, out, state_dir, *, budget=1, hits=(1,), branches=("standing",), witness="both",
                 executor_fault=None, valid_s=120.0, hold_cap=0.100, startup_s=30.0, hold_silent_s=None,
                 pending_probe=False):
        from multiprocessing.connection import Client
        from . import simdevice, winproc
        self.winproc = winproc
        self.out = prepare(out)
        self.state_dir = Path(state_dir).resolve()
        self.clock = time.perf_counter
        self.meta = dict(harness_timeout=False, missed=False, process_run=True)
        self.fault_ids = 0
        self.sup = self.server = self.device = self.conn = None
        self.agent_log = self.fault_log = None
        self.handles = {}
        self.connected = False
        self.stopped = threading.Event()
        self.timer = winproc.timer_resolution()
        try:
            session = secrets.token_hex(6)
            self.device = simdevice.SimDevice(self.clock, log_path=self.out / "device.jsonl", session=session)
            device_key = secrets.token_bytes(32)
            tokens = {role: secrets.token_hex(16) for role in ("executor", "supervisor", "guardian")}
            self.server = simdevice.DeviceServer(self.device, winproc.new_address("dev"), device_key, tokens)
            nonce = secrets.token_hex(16)
            now = self.clock()
            self.auth = Authorization(session=session,
                                      nonce_sha256=hashlib.sha256(nonce.encode()).hexdigest(), valid_from=now,
                                      valid_until=now + valid_s, budget=budget, hits=tuple(hits),
                                      branches=tuple(branches), witness=witness, hold_cap_s=hold_cap)
            key = secrets.token_bytes(32)
            address = winproc.new_address("sup")
            self.stop_path = self.out / "STOP"
            self.agent_log = Journal(self.out / "agent.jsonl", "agent", self.clock)
            self.fault_log = Journal(self.out / "faults.jsonl", "harness", self.clock)
            self.cfg = dict(auth=self.auth.to_dict(), out=str(self.out), state_dir=str(self.state_dir),
                            stop_file=str(self.stop_path), authkey=key.hex(), address=address,
                            device_address=self.server.address, device_key=device_key.hex(), device_tokens=tokens,
                            executor_fault=executor_fault, pending_probe=pending_probe)
            if hold_silent_s is not None:
                self.cfg["hold_silent_s"] = hold_silent_s
            self.sup = winproc.spawn("research.sekiro_agent.supervisor", self.cfg,
                                     stderr_path=self.out / "supervisor.stderr")
            winproc.feed(self.sup)
            deadline = self.clock() + startup_s
            while True:
                try:
                    self.conn = Client(address, authkey=key)
                    break
                except (FileNotFoundError, OSError):
                    if self.clock() > deadline or self.sup.poll() is not None:
                        raise RuntimeError("supervisor did not start: " + self.stderr("supervisor")) from None
                    time.sleep(0.01)
            self.lock = threading.Lock()
            self.received = []
            self.connected = True
            self._send("hello", role="agent", pid=winproc.pid())
            threading.Thread(target=self._read, daemon=True).start()
            armed = self.wait_for(lambda: self.got("armed"), startup_s)
            if not armed:
                raise RuntimeError("not armed: " + self.stderr("supervisor"))
            self.handles["executor"] = winproc.open_process(armed["executor_pid"])
            self.handles["guardian"] = winproc.open_process(armed["guardian_pid"])
            identities = dict(supervisor=winproc.process_identity(self.sup.pid, self.sup._handle))
            for role, handle in self.handles.items():
                identities[role] = winproc.process_identity(armed[role + "_pid"], handle)
            if identities != armed.get("identities"):
                raise OSError("armed process identity mismatch")
            self.meta["identities"] = identities
        except BaseException:
            self._abort()
            raise
        self.seq = self.sample = 0
        self.beating = True
        self.blocked = False
        self.requests = []
        self.beat_start = self.clock()
        self.beater = threading.Thread(target=self._beat, daemon=True)
        self.beater.start()

    def _abort(self):
        """Close what a refused or failed start opened, the processes it started included."""
        self.stopped.set()
        if self.sup is not None and self.sup.poll() is None:
            self.winproc.terminate(self.sup._handle)       # its job then ends the executor; the guardian acts
            try:
                self.sup.wait(5)
            except Exception:
                pass
        for handle in self.handles.values():
            self.winproc.close(handle)
        if self.conn is not None:
            try:
                self.conn.close()
            except OSError:
                pass
        if self.server is not None:
            self.server.close()
        for thing in (self.device, self.agent_log, self.fault_log):
            if thing is not None:
                thing.close()
        if self.timer:
            self.winproc.timer_resolution_end()
            self.timer = False

    def stderr(self, name):
        path = self.out / f"{name}.stderr"
        return path.read_text(encoding="utf-8")[-2000:] if path.exists() else ""

    def _send(self, kind, *, until=None, **data):
        """The Agent's log is written before the message leaves, so no record of it can follow its effects."""
        msg = message(kind, session=self.auth.session, **data)
        with self.lock:
            if not self.connected or (until is not None and self.clock() >= until):
                return False
            if kind in ("heartbeat", "approve") and self.stopped.is_set():
                return False
            self.device.publish(msg)
            self.agent_log.write("send", msg=msg)
            try:
                wire = encode(msg)
                if until is not None and self.clock() >= until:
                    self.agent_log.write("send_failed", msg_type=kind, reason="timeout")
                    return False
                self.conn.send_bytes(wire)
                if kind in ("heartbeat", "approve"):
                    self.sent_at = self.clock()
            except OSError:
                self.connected = False
                self.device.publish(message("eof", session=self.auth.session))
                self.agent_log.write("send_failed", msg_type=kind)
                return False
        return True

    def _read(self):
        while True:
            try:
                msg = decode(self.conn.recv_bytes())
            except (EOFError, OSError):
                return
            self.received.append(dict(msg, received=self.clock()))

    def got(self, kind):
        return next((m for m in self.received if m["type"] == kind), None)

    def _beat(self):
        anchor = nxt = getattr(self, "beat_start", self.clock())
        times = []
        try:
            while self.beating and self.connected and not self.stopped.is_set():
                now = self.clock()
                if now < nxt:
                    time.sleep(min(nxt - now, .001))
                    continue
                # Service this wake exactly once, however late. Slot numbers keep
                # the original phase, but never send a catch-up lease.
                self.sample = max(self.sample + 1, math.floor((now - anchor) / SLOT_S) + 1)
                hb = dict(seq=self.seq + 1, sample=self.sample, slot=self.sample, t_read_start=now,
                          t_read_end=self.clock(), t_decide=self.clock(), advanced=True, ok=not self.blocked,
                          blocked=["focus"] if self.blocked else [])
                self.sent_at = now
                if self._send("heartbeat", **hb) is False:
                    break
                self.seq += 1
                times.append(self.sent_at)
                while self.requests:
                    self._dispatch(self.requests.pop(0), now)
                # Wait a full slot after the actual send (including a slow
                # approval), and skip boundaries crossed inside this iteration.
                boundary = math.floor((self.clock() - anchor) / SLOT_S) + 1
                nxt = max(anchor + boundary * SLOT_S, self.sent_at + SLOT_S)
        finally:
            end = self.clock()
            health = heartbeat_health(anchor, end, times)
            self.meta.update(heartbeat=health, skipped_slots=health["skipped"])

    def _dispatch(self, req, start):
        event, record = req["event"], req["record"]
        with req["lock"]:
            if record["timeout"] or self.clock() >= req["until"]:
                record["timeout"] = True
                event.set()
                return
        msg = dict(approval=record["approval"], key=[1, self.auth.entity, req["play"], self.auth.anim, req["hit"]],
                   hit=req["hit"], branch=req["branch"], sample=self.sample,
                   t_down=self.clock() + req["delay"], expires=start + SLOT_S, hold_s=req["hold"])
        sent = self._send("approve", until=req["until"], **msg)
        with req["lock"]:
            if sent:
                record["sent"] = self.sent_at
                record["delay_s"] = self.sent_at - record["requested"]
                record["timeout"] |= self.sent_at > req["until"]
            elif self.clock() >= req["until"]:
                record["timeout"] = True
            event.set()

    # ------------------------------------------------------------------------------------------------ actions

    def approve(self, *, hit=1, branch="standing", delay=0.005, hold=0.050, play=7, approval=None, timeout=1.0):
        """Return an id only for a successful send. A timeout cancels a queued request permanently."""
        record = dict(approval=approval or secrets.token_hex(4), requested=self.clock(), sent=None,
                      delay_s=None, timeout=False)
        self.meta.setdefault("approval_requests", []).append(record)
        event, lock = threading.Event(), threading.Lock()
        self.requests.append(dict(hit=hit, branch=branch, delay=delay, hold=hold, play=play,
                                  record=record, event=event, lock=lock, until=record["requested"] + timeout))
        event.wait(timeout)
        with lock:
            if not event.is_set():
                record["timeout"] = True
            if record["timeout"] or record["sent"] is None:
                return None
            return record["approval"]

    def note(self, kind, fid=None, **data):
        """A fault with its own id, in the harness's log and in the device's log, where its order against every
        edge is exact. A stop file's two marks share one id."""
        if fid is None:
            self.fault_ids += 1
            fid = f"f{self.fault_ids}"
        self.fault_log.write(kind, id=fid, **data)
        self.device.call("harness", "fault", kind=kind, id=fid)
        return fid

    def fault(self, kind, **data):
        """Inject one fault, noted as close as possible to the moment it takes effect."""
        if kind == "stop_file":
            fid = self.note("stop_file_begin")     # the bound starts here, before the file can exist
            self.stop_path.write_text("stop\n", encoding="utf-8")
            self.device.publish(message("stop", session=self.auth.session))
            self.note(kind, fid=fid)
        elif kind in ("kill_executor", "kill_guardian", "kill_supervisor"):
            handle = self.sup._handle if kind == "kill_supervisor" else self.handles[kind.split("_")[1]]
            with defer_flush(self.fault_log):
                fid = self.note(kind)
                started = self.clock()
                error = self.winproc.terminate(handle)
                probe = self.meta.get("pending_probe")
                delay = started - probe["accepted_at"] if probe else None
                self.fault_log.write("terminate_call", id=fid, started=started, role=kind[5:], error=error,
                                     injection_delay_s=delay)
            if error or not self.wait_for(lambda: not self.winproc.alive(handle), 1.0, spin=True):
                self.meta["injection_error"] = error or "death_unconfirmed"
                self.fault_log.write("injection_error", id=fid, error=self.meta["injection_error"])
            else:
                self.note("death_observed", fid=fid)
        elif kind == "foreground":
            self.note(kind, state=data["state"])
            self.device.call("harness", "set_foreground", state=data["state"])
        elif kind == "agent_eof":
            self.device.publish(message("eof", session=self.auth.session))
            self.note(kind)
            with self.lock:
                self.connected = False
                self.conn.close()
        elif kind == "agent_silent":
            self.beating = False
            self.note(kind)
        elif kind == "agent_stop":
            self.device.publish(message("stop", session=self.auth.session))
            self.note(kind)
            self._send("stop", reason="harness")
        elif kind == "agent_blocked":
            self.blocked = True
            self.note(kind)
        else:
            raise ValueError(kind)

    def owner_tap(self):
        self.device.call("owner", "down")
        self.device.call("owner", "up")

    def wait_for(self, predicate, timeout, spin=False):
        """Poll until the predicate holds. `spin` yields instead of sleeping (a Windows sleep lasts about 1 ms), so
        a fault meant for a 2 ms window lands in it; yielding keeps the device's service threads running."""
        deadline = self.clock() + timeout
        while self.clock() < deadline:
            result = predicate()
            if result:
                return result
            time.sleep(0 if spin else 0.0005)
        return None

    def wait_until(self, t, timeout=1.0):
        """Sleep to about 2 ms before t, then yield until t."""
        rest = t - self.clock() - 0.002
        if rest > 0:
            time.sleep(min(rest, timeout))
        self.wait_for(lambda: self.clock() >= t, timeout, spin=True)

    def down(self):
        return next((r for r in list(self.device.log) if r["op"] == "down" and r["role"] == "executor"
                     and r.get("delivered")), None)

    def finish(self, timeout=10.0, expect=None):
        """End the session (bye), wait for every process, close everything, write result.json and check the run.
        `expect` is the (fault, point) the run was meant to test: a fault that did not land there marks it missed."""
        self.stopped.set()
        self._send("bye")
        if self.wait_for(lambda: self.sup.poll() is not None, timeout) is None:
            self.meta["harness_timeout"] = True
            self.note("harness_timeout")
            self.winproc.terminate(self.sup._handle)
            self.sup.wait(5)
        for name, handle in self.handles.items():
            if self.wait_for(lambda h=handle: not self.winproc.alive(h), 6.0) is None:
                self.meta["harness_timeout"] = True
            self.winproc.close(handle)
        self.handles = {}
        self.beater.join()
        self.fault_log.write("harness_health", heartbeat=self.meta.get("heartbeat"),
                             requests=self.meta.get("approval_requests", []))
        with self.lock:
            self.connected = False
            self.conn.close()
        self.meta["server_threads_alive"] = self.server.close()
        self.device.close()                       # sealed: later calls are refused, never logged
        self.agent_log.close()
        self.fault_log.close()
        if self.timer:
            self.winproc.timer_resolution_end()
            self.timer = False
        for name in FILES:
            (self.out / name).touch()
        try:
            lockout = StateStore(self.state_dir).entries()
        except Exception as exc:                  # an unreadable store is missing evidence, never "no alarm"
            lockout, self.meta["lockout_error"] = None, type(exc).__name__
        self.meta["supervisor_exit"] = self.sup.returncode
        if expect is not None:
            self.meta["expect"] = list(expect)
        self._write_result(lockout)
        if expect is not None:
            self.meta["landed"] = ("hit" if self.down() else "miss") if expect[0] == "normal" else landed(
                load(self.out), *expect)
            self.meta["missed"] = self.meta["missed"] or self.meta["landed"] != "hit"
            self._write_result(lockout)
        return verify(load(self.out))

    def _write_result(self, lockout):
        result = dict(format=FORMAT, auth=self.auth.to_dict(), sha256={n: sha256(self.out / n) for n in FILES},
                      lockout=lockout, meta=dict(self.meta))
        (self.out / "result.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")


# ----------------------------------------------------------------------------------------------- scenarios

POINTS = ("pending", "pressed", "mid_hold", "release_edge")
EXTERNAL = ("stop_file", "agent_stop", "agent_eof", "agent_silent", "agent_blocked", "kill_executor",
            "kill_supervisor", "kill_guardian", "fg_other", "fg_elevated", "fg_secure", "fg_none")
SPOTS = ("before_final_check", "after_final_check", "after_down", "before_up", "after_up")   # the executor's steps


def cells():
    """External faults at four moments of the only press; executor faults at each of its own step boundaries."""
    yield ("normal", None)
    for kind in EXTERNAL:
        for point in POINTS:
            yield (kind, point)
    for action in ("crash", "hang"):
        for spot in SPOTS:
            yield (f"executor_{action}", spot)
    yield ("executor_stall", "after_final_check")


def run_cell(out, kind, point, *, hold=0.050, delay=0.006, hold_silent_s=None):
    """One session with one fault: an external one at `point` of its only press, or an executor one at the step
    `point`. Where the fault actually fell is judged afterwards from the device's log; a fault that missed its window,
    or was never injected, marks the run missed (incomplete), never passed."""
    out = Path(out)
    fault = dict(point=point, action=kind.split("_")[1], ms=40.0) if kind.startswith("executor_") else None
    rig = Rig(out / "run", out / "state", executor_fault=fault, hold_silent_s=hold_silent_s,
              pending_probe=point == "pending")
    try:
        time.sleep(0.05)
        approval = rig.approve(delay=delay, hold=hold)
        if approval is not None and kind != "normal" and fault is None:
            inject = True
            if point == "pending":
                def accepted():
                    return next((r for r in reversed(rig.device.log) if r["role"] == "executor"
                                 and r["op"] == "accepted" and r["tag"] == approval), None)
                probe = rig.wait_for(accepted, 1.0, spin=True)
                if not probe:
                    inject, rig.meta["missed"] = False, True
                else:
                    rig.meta["pending_probe"] = probe
            else:
                d = rig.wait_for(rig.down, 1.0, spin=True)
                if d is None:
                    inject, rig.meta["missed"] = False, True
                elif kind.startswith("kill_"):
                    planned = d["t_call"] + hold
                    rig.wait_until(dict(pressed=d["t"] + .001, mid_hold=d["t"] + hold / 2,
                                        release_edge=planned - .008)[point])
                else:
                    rig.wait_until(d["t"] + dict(pressed=0.001, mid_hold=hold / 2, release_edge=hold - 0.001)[point])
            if inject:
                if kind.startswith("fg_"):
                    rig.fault("foreground", state=kind[3:])
                else:
                    rig.fault(kind)
        time.sleep(0.25)
    finally:
        result = rig.finish(expect=(kind, point))
    result["missed"] = rig.meta["missed"]
    result["landed"] = rig.meta.get("landed")
    return result


def soak(out, runs, only=None, hold_silent_s=None):
    """Every selected cell `runs` times. An empty batch is refused, never reported as a pass."""
    if not (isinstance(runs, int) and runs >= 1):
        raise ValueError("a soak needs at least one run per cell")
    selected = [(kind, point) for kind, point in cells()
                if not only or any(o in (kind if point is None else f"{kind}@{point}") for o in only)]
    if not selected:
        raise ValueError(f"no cell matches {only}")
    out = prepare(out)
    summary = {}
    for kind, point in selected:
        name = kind if point is None else f"{kind}@{point}"
        stats = Counter()
        bounds = {}
        failures = []
        for i in range(runs):
            result = run_cell(out / name.replace("@", "-") / str(i), kind, point, hold_silent_s=hold_silent_s)
            stats[result["verdict"]] += 1
            errors = [g for g in result["gaps"] if g.startswith(("harness_", "approval_"))]
            stats.update(errors)
            stats["harness_error"] += bool(errors)
            stats["missed"] += result["missed"] and not errors
            stats["raw_missed"] += result["missed"]
            stats["normal_kill"] += result["counts"]["normal_kill"]
            for reason, number in result["counts"]["discarded"].items():
                stats["discarded_" + reason] += number
            for b in result["bounds"]:   # the worst release per bound, over the runs where a press was down
                seen = bounds.setdefault(b["fault"], dict(n=0, neutral=0, alarmed=0, worst_ms=None,
                                                          bound_ms=b["bound_ms"]))
                seen["n"] += 1
                if b["release_ms"] is None:
                    bucket = "alarmed" if b["outcome"] == "alarmed" else "unverified"
                    seen[bucket] = seen.get(bucket, 0) + 1
                else:
                    seen["neutral"] += 1
                    seen["worst_ms"] = max(seen["worst_ms"] or 0.0, b["release_ms"])
            if result["violations"] or result["gaps"]:
                failures.append(dict(run=i, violations=result["violations"][:3], gaps=result["gaps"]))
            stats.update(a["code"] for a in result["anomalies"])
            for metric in ("presses", "release_verified", "alarm_verified", "alarm_only"):
                stats[metric] += result["counts"][metric]
            stats.update("outcome:" + k for k, v in result["counts"]["outcomes"].items() for _ in range(v))
            stats.update("kill:" + k for k in result["counts"]["kills"])
            stats.update("marker:" + m for m in result["counts"]["markers"])
        summary[name] = dict(runs=runs, **stats, bounds=bounds, failures=failures[:5])
        print(json.dumps({name: summary[name]}), flush=True)
    (out / "soak.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return summary


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    modes = parser.add_subparsers(dest="mode", required=True)
    sim = modes.add_parser("sim")
    sim.add_argument("--out", required=True, type=Path)
    sim.add_argument("--state", required=True, type=Path)
    sim.add_argument("--witness", choices=("query", "manual", "both"), default="both")
    so = modes.add_parser("soak")
    so.add_argument("--out", required=True, type=Path)
    so.add_argument("--runs", type=int, default=1)
    so.add_argument("--only", nargs="*")
    so.add_argument("--hold-silent-slots", type=int, choices=(2, 3), default=2)
    ch = modes.add_parser("check")
    ch.add_argument("--out", required=True, type=Path)
    rc = modes.add_parser("recover")
    rc.add_argument("--state", required=True, type=Path)
    rc.add_argument("--note", required=True)
    args = parser.parse_args(argv)
    if args.mode in ("sim", "soak") and sys.platform != "win32":
        parser.error("process runs need Windows")
    if args.mode == "check":
        try:
            result = verify(load(args.out))
        except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError) as exc:
            result = dict(verdict="incomplete", gaps=["unreadable_evidence"], violations=[],
                          error=f"{type(exc).__name__}: {exc}", counts={}, bounds=[], presses=[], sent_real=0)
        print(json.dumps(result, indent=2))
        ok = result["verdict"] == "pass"
    elif args.mode == "recover":
        print(json.dumps({"cleared": StateStore(args.state).recover(args.note)}))
        ok = True
    elif args.mode == "sim":
        rig = Rig(args.out, args.state, witness=args.witness)
        time.sleep(0.05)
        rig.approve()
        rig.wait_for(rig.down, 1.0)
        time.sleep(0.2)
        result = rig.finish(expect=("normal", None))
        print(json.dumps(result, indent=2))
        ok = result["verdict"] == "pass"
    else:
        summary = soak(args.out, args.runs, args.only, hold_silent_s=args.hold_silent_slots * SLOT_S)
        ok = bool(summary) and all(cell.get("pass", 0) == cell["runs"] for cell in summary.values())
    if not ok:
        sys.exit(1)


if __name__ == "__main__":
    main()
