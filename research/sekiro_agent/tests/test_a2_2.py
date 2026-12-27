"""Counterexamples, event reconstruction and offline integration for the memory target."""
import ast
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from threading import Barrier, Event

import pytest

import a2_1_world as W
from test_a2 import run as decisions, sequence
from test_a2_1 import downs, one_press, ups
from research.sekiro_agent import a2_2 as lab, protocol as P, rmb as R
from research.sekiro_agent.rmb_audit import inspect, seal
from research.sekiro_agent.simdevice import SimDevice


def setup(when=.055):
    g = lab.fixture(1)
    a = lab.proposal(g, when)
    d = R.Receiver(g)
    t = when - .002
    d.observe(t, R.Route(g.target, t))
    assert d.heartbeat(t, g.session, 1, t)
    return g, a, d


def registered():
    g, a, d = setup()
    assert d.prepare(d.now, a)
    for role in R.CLEANERS:
        assert d.arm(d.now, R.Watch.arm(role, g, a))
    assert d.begin(a.planned, a, d.snapshot())
    return g, a, d


def held():
    g, a, d = registered()
    assert d.down(d.now, a, d.snapshot())
    for i in range(1, 7):
        t = .055 + i * .008
        assert d.status(t, t)
        assert d.heartbeat(t, g.session, i + 1, t)
    d.observe(.104, R.Route(g.target, .104))
    return d


def events(item, kind):
    return [x for x in item["record"]["events"] if x["kind"] == kind]


def test_v6_before_first_heartbeat_contrast():
    # A direct call at the old *backstop*, bypassing the upstream checks.
    dev = SimDevice(W.Clock())
    assert dev.port("executor").down("withoutHB", W.T0 + .005, 0, W.T0) == 1
    g = lab.fixture(1)
    a, d = lab.proposal(g, .055), R.Receiver(g)
    view = d.observe(.055, R.Route(g.target, .055))
    assert not d.down(.055, a, view) and d.locked and not d.owner
    assert not d.heartbeat(.056, g.session, 1, .056)


def test_v6_delayed_query_contrast():
    w = one_press()
    w.run(.095)
    down, = downs(w)
    g = w.guardian
    w.clock.t = down["t_call"] + .053
    due = down["t_call"] + .05 + P.SLOT_S
    old = g.device.target

    def slow():
        w.clock.t += .1132
        return old()
    g.device.target = slow
    g.tick()
    assert ups(w)[0]["t"] > due     # synthetic placement, not a Windows measurement
    assert inspect(lab.run("query_113", 0))["verified"]


def test_v6_double_fault_contrast(monkeypatch):
    w = one_press(job_delay=.2)
    w.run(.104)
    down, = downs(w)
    g = w.guardian
    w.kill("supervisor")
    g.executor.terminate = lambda: None
    original = g.cleaner.device.up

    def unavailable(*args, **kwargs):
        raise OSError("offline")
    monkeypatch.setattr(g.cleaner.device, "up", unavailable)
    monkeypatch.setattr(g.device, "target", unavailable)
    g.tick()
    monkeypatch.setattr(g.cleaner.device, "up", original)
    for ms in range(105, 150):
        w.clock.t = W.T0 + ms / 1000
        g.tick()
    w.clock.t = W.T0 + .150
    w.procs["executor"].state = "dead"
    g.tick()
    assert (ups(w)[0]["t"] - down["t_call"] - .05 - P.SLOT_S) * 1000 == pytest.approx(36.666667)
    trace = lab.run("double_fault", 0)
    assert inspect(trace)["verified"]
    assert [e["index"] for e in events(trace, "received")] == [0, 2]
    assert events(trace, "received")[-1]["t"] < .055 + .05 + P.SLOT_S


@pytest.mark.parametrize("case", lab.CASES)
def test_safety_and_scenario_are_separate(case):
    for seed in range(5):
        trace = lab.run(case, seed)
        result = inspect(trace)
        assert lab.injected(trace["record"])
        assert lab.result_for(case, result), result
        assert trace["record"]["sent"] == 0
        if case in lab.UNRESOLVED:
            assert result["status"] == "incomplete" and not result["verified"]
        if case == "double_fault":
            assert len(events(trace, "claim")) == 2
        elif case in ("lost_reply", "unknown_up", "blocked_output"):
            assert len(events(trace, "claim")) == 1


@pytest.mark.parametrize("field,value", [
    ("backend", "device"), ("stage", "simulation"), ("button", "left"), ("key", (1, 1120830, 7, 3004, True)),
    ("end", float("inf")), ("start", float("nan")), ("session", ""), ("target", None), ("hold_cap_s", .2)])
def test_no_compatible_device_grant(field, value):
    with pytest.raises(ValueError):
        replace(lab.fixture(1), **{field: value})
    with pytest.raises(ValueError):
        R.Receiver(P.Authorization("once", "0" * 64, 0, 1))


@pytest.mark.parametrize("field,value", [
    ("session", "foreign"), ("sample", True), ("sample", 0), ("key", (2, 1120830, 7, 3004, 1)),
    ("key", (1, 1120830, 8, 3004, 1)), ("key", (1, 1120830, 7, 3004, 2)), ("tag", ""),
    ("hold_s", .090), ("hold_s", float("nan")), ("expires", .062), ("planned", .060)])
def test_bad_approval(field, value):
    g, a, d = setup()
    assert not d.prepare(d.now, replace(a, **{field: value}))
    assert not d.prepare(d.now, a) and d.locked


@pytest.mark.parametrize("bad", [dict(ok=False), dict(advanced=False)])
def test_heartbeat_is_not_an_approval(bad):
    g, a, d = setup()
    d.heartbeat(.054, g.session, 2, .054, **bad)
    assert not d.prepare(.054, replace(a, sample=2))


@pytest.mark.parametrize("extra,accepted", [(-1e-6, True), (0., True), (1e-6, False)])
def test_call_rechecks_inclusive_expiry(extra, accepted):
    g, a, d = registered()
    assert d.down(a.expires + extra, a, d.snapshot()) is accepted
    assert not d.down(a.expires + extra, a, d.snapshot())
    assert not d.prepare(a.expires + extra, a)


@pytest.mark.parametrize("change", [dict(target=None), dict(exclusive=None), dict(client=False),
                                     dict(overlay=True), dict(menu=True), dict(foreground=False),
                                     dict(swapped=None), dict(capture=None), dict(capture="other")])
def test_false_or_unknown_route_latches(change):
    g, a, d = registered()
    d.observe(d.now, replace(d.route, **change))
    d.observe(d.now, R.Route(g.target, d.now))
    assert not d.down(d.now, a, d.snapshot())
    assert d.manual and d.locked


def test_inflight_race_and_new_epoch():
    d = held()
    d.stop(.104, "stop")
    token = d.reserve(.104, "guardian", d.snapshot(), d.ready["guardian"])
    d.observe(.104, R.Route(replace(d.grant.target, epoch=2), .104))
    assert not d.complete(.104, token)
    assert d.manual and d.owner
    d.finish(.150)
    with pytest.raises(RuntimeError):
        d.complete(.151, token)


def test_one_retry_under_real_contention():
    d = held()
    v = d.snapshot()
    d.stop(.104, "stop")
    g = d.ready["guardian"]
    assert not d.complete(.104, d.reserve(.104, g.role, v, g), R.Outcome.REJECTED)
    v = d.observe(.105, R.Route(d.grant.target, .105))
    start = Barrier(2)

    def claim(w):
        start.wait(timeout=3)
        return d.reserve(.105, w.role, v, w)
    with ThreadPoolExecutor(max_workers=2) as pool:
        token, = [x for x in pool.map(claim, d.ready.values()) if x]
    assert token.index == 2 and d.complete(.106, token)
    assert not d.complete(.106, token)
    assert d.locked and not d.owner and d.attempts == 2


def test_slow_primary_never_blocks_a_timer():
    d = held()
    entered, resume = Event(), Event()

    def regular_query():
        entered.set()
        resume.wait(timeout=5)
        return d.snapshot()
    with ThreadPoolExecutor() as pool:
        request = pool.submit(regular_query)
        try:
            assert entered.wait(2)
            w = d.ready["guardian"]
            token = d.reserve(w.wake(d.progress), w.role, d.snapshot(), w)
            assert token and d.complete(d.now, token)
            assert not request.done() and not d.owner
        finally:
            resume.set()


@pytest.mark.parametrize("outcome", [R.Outcome.UNKNOWN, R.Outcome.BLOCKED, R.Outcome.LOST_REPLY])
def test_an_unknown_submit_never_grants_a_retry(outcome):
    d = held()
    d.stop(.104, "stop")
    view = d.snapshot()
    w = d.ready["guardian"]
    token = d.reserve(.104, w.role, view, w)
    assert not d.complete(.104, token, outcome)
    assert d.locked and not d.reserve(.105, w.role, view, w)
    assert d.attempts == 1


def test_fixed_dry_run_decision_bridge():
    row, second = [x for x in decisions(sequence()) if x.get("reason") == "simulated"]
    g = replace(lab.fixture(1), key=tuple(row["key"]))
    a = R.from_decision(g, row)
    d = R.Receiver(g)
    t = row["checked_at"]
    d.observe(t, R.Route(g.target, t))
    assert d.heartbeat(t, g.session, row["sample"], row["t"])
    assert d.prepare(t, a)
    for role in R.CLEANERS:
        assert d.arm(t, R.Watch.arm(role, g, a))
    assert d.begin(t, a, d.snapshot()) and d.down(t, a, d.snapshot())
    for invalid in [second, dict(row, sent=True), dict(row, stop="blocked"), dict(row, blocked=["focus"])]:
        with pytest.raises(ValueError):
            R.from_decision(g, invalid)


@pytest.mark.parametrize("mutation", ["session", "role", "instance", "tag", "double", "late", "bad_n", "missing"])
def test_resealed_corruption_still_rejected(mutation):
    item = lab.run("normal", 0)
    receipt = events(item, "received")[-1]
    if mutation == "instance":
        receipt["route"]["target"]["epoch"] += 1
    elif mutation == "late":
        for r in item["record"]["events"][receipt["n"]:]:
            r["t"] += .010
        receipt["route"]["at"] += .010
    elif mutation == "double":
        receipt["edge"] = "down"
    elif mutation == "bad_n":
        receipt["n"] += 1
    elif mutation == "missing":
        item["record"]["events"].pop()
    else:
        receipt[mutation] = "other"
    assert inspect(seal(item["record"]))["status"] != "pass"


def test_matrix_roundtrip_and_missing_run(tmp_path):
    out = tmp_path / "matrix"
    summary = lab.matrix(out, 2)
    assert summary == lab.check(out) and summary["unexpected"] == 0
    trace = out / "trials.jsonl"
    trace.write_bytes(trace.read_bytes().split(b"\n", 1)[1])
    with pytest.raises(ValueError, match="divergence"):
        lab.check(out)
    with pytest.raises(FileExistsError):
        lab.matrix(out, 1)


def test_no_hardware_or_live_dependency():
    folder = Path(R.__file__).parent
    for module in [folder / "a2_2.py", *folder.glob("rmb*.py")]:
        for node in ast.walk(ast.parse(module.read_text(encoding="utf8"))):
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                names = ([node.module] if isinstance(node, ast.ImportFrom) and node.module
                         else [i.name for i in node.names])
                assert set(name.split(".")[0] for name in names) <= {
                    "__future__", "enum", "argparse", "collections", "dataclasses", "hashlib", "json", "time",
                    "pathlib", "random", "sys", "protocol", "rmb", "rmb_audit", "a2_2", "threading",
                    "os", "multiprocessing", "tkinter", "contextlib", "math", "queue"}
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                assert node.func.id not in ("exec", "eval", "__import__")


def test_primary_is_unavailable_until_after_rescue():
    trace = lab.run("double_fault", 17)
    diag = trace["record"]["diagnostic"]
    assert len(diag["query_errors"]) == 47
    assert (events(trace, "not_submitted")[0]["t"] < diag["query_errors"][0]
            <= events(trace, "received")[-1]["t"] < diag["query_errors"][-1] == diag["death_confirmation"])
    assert [r["index"] for r in events(trace, "submitted")] == [0, 2]
    for case in ("double_unknown", "double_no_view", "double_lost_reply"):
        assert len(events(lab.run(case, 17), "claim")) == 1


def test_an_unclassified_exception_does_not_prove_non_delivery(monkeypatch):
    def unknown():
        raise OSError("unknown point of failure")
    monkeypatch.setattr(R, "first_fault", unknown)
    trace = lab.run("double_fault", 17)
    assert inspect(trace)["status"] == "incomplete"
    assert len(events(trace, "claim")) == 1 and not events(trace, "not_submitted")


@pytest.mark.parametrize("phase", ["reserve", "complete"])
def test_retry_deadline_checked_at_both_steps(phase):
    d = held()
    d.stop(.104, "stop")
    w = d.ready["guardian"]
    token = d.reserve(d.now, w.role, d.snapshot(), w)
    d.pre_submit_failure(d.now, token)
    due = d.down_at + d.approval.hold_s + P.SLOT_S
    when = .105 if phase == "complete" else due
    view = d.observe(when, R.Route(d.grant.target, when))
    token = d.reserve(when, w.role, view, w)
    if phase == "complete":
        assert token
        d.observe(due, R.Route(d.grant.target, due))
        assert not d.complete(due, token)
    else:
        assert token is None
    assert d.manual and d.owner


def test_watch_expiring_before_commit_cancels_budget():
    g, a, d = setup()
    a = replace(a, hold_s=.001)
    assert d.prepare(d.now, a)
    for role in R.CLEANERS:
        assert d.arm(d.now, R.Watch.arm(role, g, a))
    assert d.begin(a.planned, a, d.snapshot())
    t = d.ready["supervisor"].wake(d.progress)
    assert t < a.expires and not d.down(t, a, d.snapshot())
    assert d.locked and not d.owner and not d.prepare(t, a)


@pytest.mark.parametrize("case,limit", [("normal", "local"), ("lost_down_reply", "stop"),
                                        ("executor_silent", "silence")])
@pytest.mark.parametrize("shift", [-1e-6, 0., 1e-6])
def test_first_receiver_time_decides_each_bound(case, limit, shift):
    raw = lab.run(case, 0)["record"]
    rows = raw["events"]
    first = lambda kind: next(x for x in rows if x["kind"] == kind)
    t = {"local": first("call")["t"] + first("register")["approval"]["hold_s"] + P.SLOT_S,
         "silence": first("register")["t"] + P.SILENT_BOUND_S}
    if limit == "stop":
        t["stop"] = first("stop")["origin"] + P.STOP_BOUND_S
    up = [e for e in rows if e["kind"] == "received"][-1]
    delayed = t[limit] + shift
    for row in rows[up["n"]:]:
        row["t"] = max(delayed, row["t"])
    up["route"]["at"] = delayed
    raw["target_receipts"][-1]["t"] = delayed
    raw["target_receipts"][-1]["route"]["at"] = delayed
    r = inspect(seal(raw))
    assert r["margins_ms"][limit] == pytest.approx(-shift * 1000, abs=1e-8)
    assert (limit + "_overrun" in r["violations"]) == (shift > 0)
    if shift > 0:
        assert inspect(dict(record=raw, digest="broken"))["status"] == "fail"


@pytest.mark.parametrize("bad", ["down_after_stop", "old_status", "unsealed", "double_click",
                                 "wrong_window", "lost_receiver", "replayed_proof", "missing_submission"])
def test_offline_signals_survive_resealing(bad):
    trace = lab.run("double_fault", 0)
    raw = trace["record"]
    if bad == "down_after_stop":
        events(trace, "stop")[0]["origin"] = .054
    elif bad == "old_status":
        events(trace, "status")[1]["sent"] = .053
    elif bad == "unsealed":
        trace["digest"] = ""
    elif bad == "double_click":
        events(trace, "received")[-1]["edge"] = "double_click"
    elif bad == "wrong_window":
        raw["control_receipts"].append(raw["target_receipts"][0])
    elif bad == "lost_receiver":
        raw["target_receipts"] = []
    elif bad == "replayed_proof":
        events(trace, "claim")[-1]["index"] = 1
    else:
        events(trace, "submitted")[-1]["kind"] = "other"
    assert inspect(trace if bad == "unsealed" else seal(raw))["status"] != "pass"


def test_recovery_is_manual_and_burns_the_old_ticket(tmp_path):
    from research.sekiro_agent.rmb_process import _StoreGrant, trial
    root = tmp_path / "fixed"
    ticket = _StoreGrant("trial1normal")
    store = P.StateStore(root)
    assert store.acquire(ticket) == ""
    (root / "STOP").touch()
    with pytest.raises(ValueError, match="still active"):
        store.recover("synthetic session only")
    store.lockout(ticket.session, "supervisor", "synthetic stop")
    store.release(ticket.session, clean=True)
    with pytest.raises(ValueError, match="stop file"):
        trial("normal", 1, root)
    (root / "STOP").unlink()
    assert store.acquire(_StoreGrant("fresh")) == "blocked:lockout"
    assert store.recover("simulation reset by fixture owner") == [store.LOCKOUT]
    assert store.acquire(ticket) == "authorization_reused"
    fresh = _StoreGrant("fresh")
    assert store.acquire(fresh) == ""
    store.release(fresh.session, clean=True)
    d = R.Receiver(replace(lab.fixture(1), session=fresh.session))
    assert not d.prepare(.055, lab.proposal(d.grant, .055))


def test_store_failure_prevents_process_start(tmp_path, monkeypatch):
    from research.sekiro_agent import rmb_process as native

    def broken(*args):
        raise PermissionError("simulated deny")
    monkeypatch.setattr(P.StateStore, "_replace", broken)
    monkeypatch.setattr(native.mp, "get_context", lambda *args: pytest.fail("unexpected worker"))
    with pytest.raises((ValueError, OSError)):
        native.trial("normal", 0, tmp_path / "fixture")


@pytest.mark.parametrize("option", ["--backend", "--send", "--button", "--key", "--live"])
def test_command_lines_have_no_live_output_choice(option, tmp_path, monkeypatch):
    from research.sekiro_agent import rmb_process as native
    for cmd, args in ((lab, ["matrix"]), (native, ["run", "--state", str(tmp_path / "fixed")])):
        out = tmp_path / "out"
        monkeypatch.setattr("sys.argv", ["test", *args, "--out", str(out), option])
        with pytest.raises(SystemExit) as exc:
            cmd.main()
        assert exc.value.code == 2 and not out.exists()


def test_no_repository_output():
    with pytest.raises(ValueError):
        lab.outside(Path(R.__file__).parent / "fake")
