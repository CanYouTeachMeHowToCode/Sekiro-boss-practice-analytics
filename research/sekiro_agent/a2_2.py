"""A2.2 offline lab. Only synthetic fixtures, receiver records and JSON leave this module."""
import argparse
from collections import Counter
from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path
import random
import sys

from . import protocol as P
from .rmb import Approval, CLEANERS, FORMAT, Grant, KEY, Outcome, Receiver, Route, Target, Watch
from .rmb_audit import encode, inspect, seal

# Expected evidence, not a waiver of a failing or incomplete release.
CANCEL = ("pre_heartbeat", "heartbeat_only", "missing_arm", "new_sample", "revoked", "expired",
          "control_window", "late_commit", "stale_route", "reused_pid",
          "foreign_grant", "before_commit", "old_instance", "menu", "overlay", "capture", "nonclient", "swapped")
UNRESOLVED = ("unknown_up", "blocked_output", "lost_view", "owner_change", "lost_focus",
              "switch_after_claim", "claimant_lost", "second_rejection", "double_no_view", "double_unknown")
WORKING = ("normal", "query_113", "query_200", "query_hung", "double_fault", "lost_reply", "two_cleaners",
           "agent_silent", "executor_silent", "stop_file", "stop", "lost_guardian", "lost_supervisor",
           "lost_executor", "lost_down_reply", "hung_log", "hung_stop_io", "double_lost_reply")
CASES = CANCEL + UNRESOLVED + WORKING


class Query:
    """The regular (non-safety) request queue, on the virtual clock."""
    def __init__(self, delay, broken=False):
        self.delay = delay
        self.broken = broken
        self.pending = []

    def send(self, now):
        self.pending.append(None if self.delay is None else now + self.delay)

    def poll(self, now):
        if self.broken:
            raise OSError("primary observation unavailable")
        if self.pending and self.pending[0] is not None and now >= self.pending[0]:
            return self.pending.pop(0)
        return None


def fixture(seed, start=0.0):
    return Grant(f"trial{seed}", Target(11, 21, 31, 1), KEY, start, start + 1.0)


def proposal(grant, at):
    return Approval(grant.session, 1, grant.key, "first", at, at + .004, .050)


def result_for(case, evidence):
    """Compare a scripted fault with its intended endpoint, separately from release safety."""
    if evidence["violations"]:
        return False
    if case in UNRESOLVED:
        return (evidence["status"] == "incomplete" and evidence["alarm"] and evidence["locked"]
                and evidence["received_down"] == 1 and not evidence["received_up"]
                and set(evidence["gaps"]) == {"unconfirmed"})
    if evidence["status"] != "pass":
        return False
    if case in CANCEL:
        return not evidence["received_down"] and not evidence["received_up"] and evidence["locked"]
    if case not in (*WORKING, "eof_supervisor", "eof_guardian", "eof_executor") or not evidence["verified"]:
        return False
    return evidence["locked"] == (case != "normal")


def run(case, seed):
    """One press opportunity. Delay and role ordering vary; time never sleeps."""
    if case not in CASES:
        raise ValueError(case)
    rng = random.Random(seed)
    grant = fixture(seed)
    d = Receiver(grant)
    at = .055
    a = proposal(grant, at)
    windows = [Watch.arm(role, grant, a) for role in CLEANERS]
    rng.shuffle(windows)
    diagnostic = {}

    def route(now, **kw):
        return Route(grant.target, now, **kw)

    def finish():
        return seal(dict(format=FORMAT, sent=0, case=case, seed=seed, diagnostic=diagnostic,
                         target_receipts=d.receipts, control_receipts=d.control_receipts,
                         events=d.finish(max(.150, d.now))))

    t = at - .002
    d.observe(t, route(t))
    if case != "pre_heartbeat":
        d.heartbeat(t, grant.session, 1, t)
    if case == "heartbeat_only":
        d.begin(t, a, d.snapshot())
        return finish()
    if case == "foreign_grant":
        a = replace(a, session="other")
    if not d.prepare(t, a):
        return finish()
    for w in windows[:1 if case == "missing_arm" else 2]:
        d.arm(t + rng.random() * .0004 + (0 if not d.ready else .0005), w)
    if not d.begin(at, a, d.snapshot()):
        return finish()
    if case == "new_sample":
        d.heartbeat(at, grant.session, 2, at)
    if case == "revoked":
        d.stop(at, "cancel")
    if case == "before_commit":
        d.stop(at + .001, "stop", at)
    if case == "old_instance":
        d.observe(at, Route(replace(grant.target, epoch=2), at))
    if case == "reused_pid":
        d.observe(at, Route(replace(grant.target, created=32), at))
    if case == "control_window":
        d.observe(at, Route(replace(grant.target, window=12), at))
    if case == "stale_route":
        d.observe(at, route(at - P.SLOT_S - .001))
    if case == "late_commit":
        d.tick(at + .020)
    changes = dict(menu={"menu": True}, overlay={"overlay": True}, capture={"capture": "control"},
                   nonclient={"client": False}, swapped={"swapped": True})
    if case in changes:
        d.observe(at, route(at, **changes[case]))
    if not d.down(at + .004001 if case == "expired" else d.now, a, d.snapshot(),
                  lose_reply=case == "lost_down_reply") and not d.owner:
        return finish()
    if case == "lost_down_reply":
        # No second down. The witness still saw the first one.
        t = at + .001
        w = windows[0]
        token = d.reserve(t, w.role, d.snapshot(), w)
        d.complete(t, token)
        return finish()
    # Keep the two progress streams independent, including silent injection.
    if case in ("agent_silent", "executor_silent"):
        for step in range(1, 9):
            t = at + step * .004
            if case == "agent_silent":
                d.status(t, t)
            else:
                d.heartbeat(t, grant.session, step+1, t)
            view = d.observe(t, route(t))
            w = windows[0]
            token = d.reserve(t, w.role, view, w)
            if token:
                d.complete(t, token)
                break
        return finish()
    when = .104
    for sample in range(2, 8):
        t = at + (sample - 1) * .008
        d.heartbeat(t, grant.session, sample, t)
        d.status(t, t)
    view = d.observe(when, route(when))

    def attempt(w, now, outcome=Outcome.RECEIVED, snapshot=None):
        token = d.reserve(now, w.role, view if snapshot is None else snapshot, w)
        if token and outcome is Outcome.REJECTED:
            d.pre_submit_failure(now, token)
        elif token:
            d.complete(now, token, outcome)

    if case in ("normal", "lost_reply"):
        t = at + a.hold_s + rng.random() * .0003
        token = d.reserve(t, "executor", view)
        d.complete(t, token, Outcome.LOST_REPLY if case == "lost_reply" else Outcome.RECEIVED)
    elif case.startswith("query_") or case in ("hung_log", "hung_stop_io"):
        delay = {"query_113": .1132, "query_200": .200}.get(case)
        queue = Query(delay)
        queue.send(when)
        guard = next(w for w in windows if w.role == "guardian")
        if case == "hung_stop_io":
            d.stop(when, "separate_signal")
        wake = guard.wake(min(d.progress, d.executor_at)) + rng.random() * .0005
        if queue.poll(wake) is not None:
            raise AssertionError("query did not overlap rescue")
        attempt(guard, wake)
        diagnostic.update(request=when, wake=wake, answer=queue.poll(when + .201))
    elif case in ("lost_focus", "owner_change"):
        d.observe(when, route(when, foreground=case != "lost_focus", exclusive=case != "owner_change"))
        attempt(windows[0], when)
    else:
        d.stop(when, case, when - rng.random() * .001)
        if case in ("lost_guardian", "lost_supervisor") or case.startswith("double_"):
            windows = [w for w in windows if w.role == ("supervisor" if case == "lost_guardian" else "guardian")]
        if case in ("switch_after_claim", "claimant_lost"):
            first = windows[0]
            token = d.reserve(when, first.role, view, first)
            if case == "switch_after_claim":
                d.observe(when, route(when, capture="other"))
                d.complete(when, token)
        else:
            fault = {"unknown_up": Outcome.UNKNOWN, "blocked_output": Outcome.BLOCKED,
                     "double_fault": Outcome.REJECTED, "second_rejection": Outcome.REJECTED,
                     "double_no_view": Outcome.REJECTED, "double_unknown": Outcome.UNKNOWN,
                     "double_lost_reply": Outcome.LOST_REPLY}
            stale = replace(view, revision=0) if case == "lost_view" else view
            attempt(windows[0], when, fault.get(case, Outcome.RECEIVED), stale)
        when += .0001 + rng.random() * .0006
        if case.startswith("double_"):
            primary = Query(None, broken=True)
            diagnostic.update(query_errors=[], death_confirmation=.150)
            def probe(t):
                primary.send(t)
                try:
                    primary.poll(t)
                except OSError:
                    diagnostic["query_errors"].append(t)
            probe(when)
            view = d.observe(when, route(when))
            if case == "double_no_view":
                view = replace(view, revision=0)
        if case == "second_rejection":
            view = d.observe(when, route(when))
        attempt(windows[-1], when, Outcome.REJECTED if case == "second_rejection" else Outcome.RECEIVED)
        if case.startswith("double_"):
            for ms in range(105, 151):
                probe(ms / 1000)
    return finish()


def outside(path):
    directory = Path(path).resolve()
    if directory.is_relative_to(Path(__file__).resolve().parents[2]):
        raise ValueError("use a fresh directory outside the repository")
    return directory


def injected(raw):
    """Confirm the injected path separately from the verdict or the case name."""
    case, rows, diagnostic = raw["case"], raw["events"], raw["diagnostic"]
    stop = next((r["reason"] for r in rows if r["kind"] == "stop"), None)
    kinds = [r["kind"] for r in rows]
    actors = [r["role"] for r in rows if r["kind"] == "claim"]
    if case in CANCEL:
        if case == "pre_heartbeat":
            return "heartbeat" not in kinds and stop == "denied"
        if case == "heartbeat_only":
            return "heartbeat" in kinds and "register" not in kinds and stop == "down_denied"
        if case == "missing_arm":
            return kinds.count("armed") == 1 and stop == "down_denied"
        expected = {"new_sample": "superseded", "revoked": "cancel", "expired": "commit_denied",
                    "before_commit": "stop", "foreign_grant": "denied", "late_commit": "executor_silent"}
        return stop == expected.get(case, "route")
    if case.startswith("double_"):
        errors = diagnostic["query_errors"]
        return (len(errors) == 47 and errors[-1] == diagnostic["death_confirmation"]
                and actors[:1] == ["guardian"] and stop == case)
    if case.startswith("query_") or case in ("hung_log", "hung_stop_io"):
        return (diagnostic["request"] < diagnostic["wake"] and actors == ["guardian"]
                and (diagnostic["answer"] is None or diagnostic["answer"] > diagnostic["wake"]))
    if case == "normal":
        return stop is None and actors == ["executor"]
    if case in ("lost_guardian", "lost_supervisor"):
        return stop == case and len(actors) == 1 and actors[0] != case[5:]
    return stop == {"lost_reply": "reply_lost", "lost_down_reply": "down_reply_lost",
                    "agent_silent": "lease", "lost_focus": "route", "owner_change": "route"}.get(case, case)


def summarize(records, matched=injected):
    counts = Counter(dict(fail=0, false_stop=0, alarm_only=0, missed=0, verified_on_hit=0))
    margins = {}
    unexpected = []
    by_case = {}
    for item in records:
        case = item["record"]["case"]
        verdict = inspect(item)
        hit = matched(item["record"])
        counts["missed"] += int(not hit)
        counts["verified_on_hit"] += int(hit and verdict["verified"])
        counts["no_down"] += int(not verdict["received_down"])
        counts["false_stop"] += int(case == "normal" and verdict["locked"])
        counts["alarm_only"] += int(verdict["alarm"] and verdict["received_down"] and not verdict["received_up"])
        counts["runs"] += 1
        counts[verdict["status"]] += 1
        for name in ("received_down", "received_up", "verified", "locked", "alarm"):
            counts[name] += int(verdict[name])
        cell = by_case.setdefault(case, Counter())
        cell[verdict["status"]] += 1
        cell["hit"] += int(hit)
        cell["verified_on_hit"] += int(hit and verdict["verified"])
        for name, value in verdict["margins_ms"].items():
            margins[name] = min(margins.get(name, value), value)
        if not hit or not result_for(case, verdict):
            unexpected.append((case, item["record"]["seed"], verdict))
    return dict(counts=counts, minimum_ms=margins, cases=by_case, unexpected=len(unexpected), first=unexpected[:1])


def matrix(out, runs):
    if not P.integer(runs) or not 1 <= runs <= 10000:
        raise ValueError("expected 1..10000 runs per case")
    out = outside(out)
    out.mkdir(parents=True)
    digest = sha256()
    with (out / "trials.jsonl").open("xb") as stream:
        for case in CASES:
            for seed in range(runs):
                line = encode(run(case, seed)) + b"\n"
                digest.update(line)
                stream.write(line)
    (out / "seal.json").write_bytes(encode(dict(format=FORMAT, runs=runs, sha256=digest.hexdigest())))
    return check(out)


def check(out):
    """Require every case/seed, a complete seal, model replay AND separate safety checks."""
    out = outside(out)
    manifest = json.loads((out / "seal.json").read_bytes())
    runs = manifest["runs"]
    if not P.integer(runs) or not 1 <= runs <= 10000 or manifest["format"] != FORMAT:
        raise ValueError("manifest")
    digest = sha256()

    def records():
        with (out / "trials.jsonl").open("rb") as stream:
            for case in CASES:
                for seed in range(runs):
                    line = stream.readline()
                    digest.update(line)
                    if line != encode(run(case, seed)) + b"\n":
                        raise ValueError(f"first divergence {case}/{seed}")
                    yield json.loads(line)
            if stream.read(1) or digest.hexdigest() != manifest["sha256"]:
                raise ValueError("unsealed or extra data")
    return summarize(records())


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(required=True, dest="cmd")
    generate = sub.add_parser("matrix", allow_abbrev=False)
    generate.add_argument("--out", required=True)
    generate.add_argument("--runs", type=int, default=100)
    sub.add_parser("check", allow_abbrev=False).add_argument("--out", required=True)
    args = parser.parse_args()
    try:
        summary = check(args.out) if args.cmd == "check" else matrix(args.out, args.runs)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"unverified: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(summary, sort_keys=True))
    return int(bool(summary["unexpected"] or summary["counts"]["missed"]))


if __name__ == "__main__":
    raise SystemExit(main())
