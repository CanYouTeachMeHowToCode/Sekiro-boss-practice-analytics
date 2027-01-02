"""A2.1 supervisor: the watchdog between the Agent and the executor. It never presses.

It forwards an approval only for the newest valid sample that no cancel has covered, inside the session's
authorization, target, lease and budget, one hit once. It renews the executor's lease on every finished read and
arbitration (a heartbeat), not on a new game frame. Any fault ends the session one way: revoke, release, lock out; a
key that may still be down also blocks every later session until the owner recovers it (protocol.StateStore). A
deadline that passed is judged before the messages that arrive after it, so a backlog cannot wash it out.

The executor runs in a kill-on-close job that only this process holds. To clean up after the executor it fences it on
the device, terminates it and waits for the death (protocol.Cleaner): a release sent while the executor might still run
is provisional, and a final one follows the confirmed death. If this process dies, the job kills the executor and the
guardian releases the key.
"""
import math
import os
from pathlib import Path
import sys
import threading
import time

from .protocol import (ACK_S, EXECUTOR_SILENT_S, EXECUTOR_STATES, HOLD_SILENT_S, LEASE_S, POLL_S, SHUTDOWN_S, SKEW_S,
                       SLOT_S, TAKEOVER_S, Authorization, Cleaner, Journal, StateStore, Tail, approval_problem, decode,
                       defer_flush, encode, finite, gate_proof, heartbeat_problem, hold_state, integer, message)

STARTUP_S = 20.0


def start_problem(auth, store, stop_file, now):
    """"" and the store's lock taken, or why this session may not start."""
    if Path(stop_file).exists():
        return "stop_file"
    if not auth.valid_from - SKEW_S <= now <= auth.valid_until:
        return "outside_validity"
    return store.acquire(auth)


class SupervisorCore:
    def __init__(self, auth, device, journal, clock, store, *, executor, guardian, stop_requested, read_executor,
                 hold_silent_s=HOLD_SILENT_S):
        self.auth, self.device, self.j, self.clock, self.store = auth, device, journal, clock, store
        self.executor, self.guardian = executor, guardian
        self.stop_requested, self.read_executor = stop_requested, read_executor
        self.hold_silent_s = hold_silent_s
        self.cleaner = Cleaner("supervisor", auth, device, journal, clock, store, read_executor)
        self.state = "starting"
        self.gen = 0
        self.lease_until = -math.inf
        self.hb = None
        self.revoked_sample = -1
        self.used, self.approvals, self.budget = set(), set(), auth.budget
        self.in_flight = None
        self.flight = None                 # what the executor said about the approval in flight
        self.flight_expires = math.inf
        self.pulse = -math.inf
        self.hold_s, self.local_due, self.takeover_at = 0.0, math.inf, math.inf
        self.exec_seen, self.exec_seq, self.exec_t = None, 0, None
        self.exec_state, self.exec_stopped, self.exec_lost = "idle", None, False
        self.stop = None
        self.locked_at = None
        self.end_reason = ""
        self.guardian_released = False
        self.defer_release = False       # process runner waits for both handles before removing ACTIVE
        self.outbox = []

    @property
    def markers(self):
        return self.cleaner.markers

    @property
    def release_deadline(self):
        return self.local_due

    def _send(self, to, kind, **data):
        self.outbox.append((to, message(kind, session=self.auth.session, **data)))

    def arm(self, **info):
        self.state = "armed"
        self.exec_seen = self.clock()
        self.j.write("armed", **info)
        self._send("agent", "armed", **info)

    def drain(self):
        out, self.outbox = self.outbox, []
        return out

    def may_hold(self):
        return bool(self.in_flight) or self.exec_state in ("pending", "holding")

    def silent_limit(self):
        return self.hold_silent_s if self.may_hold() else EXECUTOR_SILENT_S

    def next_deadline(self):
        """The next moment poll() must look, so that a deadline is not judged up to a whole poll late."""
        times = [self.clock() + POLL_S]
        if self.state in ("armed", "stopping"):
            if self.in_flight:
                times.append(self.takeover_at)
            if self.exec_seen is not None:
                times.append(self.exec_seen + self.silent_limit())
            if self.state == "armed" and self.may_hold():
                times.append(self.lease_until)
            if self.state == "stopping":
                times.append(self.stop["deadline"])
        return min(times)

    # ---------------------------------------------------------------------------------------------------- inputs

    def on_message(self, role, m):
        now = self.clock()
        self._deadlines(now)                       # what has already expired is judged before anything new
        if role == "executor":
            # In particular an xmsg proving a writer gap must not flush before the up.
            with defer_flush(self.j):
                self._from_executor(m, now)
        elif role == "agent":
            if m.get("session") != self.auth.session:
                self.j.write("refuse", type=str(m.get("type")), reason="session")
                return
            kind = m.get("type")
            if kind == "heartbeat":
                self._heartbeat(m, now)
            elif kind == "approve":
                self._approve(m, now)
            elif kind == "cancel":
                self._cancel(m, now)
            elif kind == "stop":
                self._begin_stop("agent_stop:" + str(m.get("reason")), now)
            elif kind == "bye":
                self._begin_stop("session_end", now)
            else:
                self.j.write("refuse", type=str(kind), reason="type")
        else:
            self.j.write("ignored", role=role, type=str(m.get("type")))

    def on_eof(self, role):
        now = self.clock()
        with defer_flush(self.j):
            self.j.write("eof", role=role)
            if role == "agent":
                self._begin_stop("agent_lost", now)
            elif role == "executor":
                self.exec_lost = True
                if self.state in ("armed", "stopping"):
                    self._begin_kill("executor_died", now)
            elif role == "guardian":
                self._lost_guardian(now)

    def _lost_guardian(self, now):
        if self.state in ("armed", "stopping"):
            # The executor has lost its independent safety path. Fence immediately and let
            # the surviving cleanup role own the release, including on a broken pipe.
            self._begin_kill("guardian_lost", now)

    def _heartbeat(self, m, now):
        why = heartbeat_problem(m, now, self.hb)
        self.j.write("hb", hb_seq=m.get("seq"), sample=m.get("sample"), t_read_start=m.get("t_read_start"),
                     t_read_end=m.get("t_read_end"), t_decide=m.get("t_decide"), ok=m.get("ok"),
                     advanced=m.get("advanced"), blocked=m.get("blocked"), why=why)
        if why:
            return
        self.hb = m
        if not m["ok"]:
            blocked = m.get("blocked") or []
            if "focus" in blocked:                 # losing the foreground takes the permission away
                self._begin_stop("focus_lost", now)
            elif self.may_hold():
                self._begin_stop("agent_blocked", now)
            return
        if self.state == "armed":
            self.lease_until = m["t_read_start"] + LEASE_S
            self._send("executor", "lease", gen=self.gen, sample=m["sample"], until=self.lease_until)

    def _refusal(self, m, now):
        if self.state != "armed":
            return "not_armed"
        why = approval_problem(self.auth, m)
        if why:
            return why
        if m["approval"] in self.approvals:
            return "duplicate"
        if self.in_flight:
            return "busy"
        if self.budget <= 0:
            return "budget"
        if tuple(m["key"]) in self.used:
            return "hit_used"
        hb = self.hb
        if m["sample"] <= self.revoked_sample:
            return "revoked"
        if hb is None or m["sample"] != hb["sample"]:
            return "not_latest_sample"
        if not hb["ok"]:
            return "blocked"
        if not hb["advanced"]:
            return "not_advanced"
        if now > self.lease_until:
            return "lease"
        if m["expires"] > hb["t_read_start"] + SLOT_S + 1e-9:
            return "expiry_too_late"   # one slot past the sample at most, with no allowance
        if now > m["expires"]:
            return "expired"
        if now < self.auth.valid_from:
            return "not_yet_valid"     # the session may start early; it may not act early (A5)
        if now > self.auth.valid_until:
            return "authorization"
        if not self.guardian.alive():
            return "guardian"
        if self.exec_seen is None or now - self.exec_seen > EXECUTOR_SILENT_S or self.exec_state == "stopped":
            return "executor"
        return ""

    def _approve(self, m, now):
        why = self._refusal(m, now)
        approval = m.get("approval") if isinstance(m.get("approval"), str) else None
        if approval:
            self.approvals.add(approval)
        if why:
            self.j.write("refuse", type="approve", approval=approval, reason=why)
            self._send("agent", "refused", approval=approval, reason=why)
            return
        self.used.add(tuple(m["key"]))
        self.budget -= 1
        self.in_flight, self.flight, self.flight_expires = approval, "forwarded", m["expires"]
        # The local release deadline: one slot after the timed release, counted from the earliest moment the press
        # can start; the executor's pressed receipt moves it to the call's own start. The supervisor takes over
        # TAKEOVER_S before it, so a cleanup meets it too (owner, 2026-12-22).
        self.planned = m["t_down"]
        self.hold_s = m["hold_s"]
        self._due(m["t_down"])
        forward = {k: m[k] for k in ("approval", "key", "hit", "branch", "sample", "t_down", "expires", "hold_s")}
        self.j.write("forward", gen=self.gen, lease_until=self.lease_until, local_due=self.local_due, **forward)
        self.pulse = -math.inf
        if self._progress():
            self._send("executor", "approve", gen=self.gen, **forward)

    def _progress(self):
        # Only a validated message can move this watermark. No fresh timestamp for
        # draining a backlog. The guardian's independent local cap never moves.
        seen = min(self.exec_seen, self.hb["t_read_start"])
        if seen > self.pulse:
            try:
                if self.device.progress(self.in_flight, seen):
                    self.pulse = seen
                    return True
            except (OSError, EOFError, ValueError):
                pass
            self._begin_kill("progress_unavailable", self.clock())
            return False
        return True

    def _due(self, t_start):
        self.local_due = min(t_start + self.hold_s + SLOT_S, t_start + self.auth.hold_cap_s, self.auth.valid_until)
        self.takeover_at = self.local_due - TAKEOVER_S

    def _revoke_on_device(self, why, now):
        """The device refuses any press of an older generation from here on, even one already on its way."""
        try:
            answer = self.device.revoke(self.gen)
            ok = bool(gate_proof(self.device, answer, self.auth.session, "supervisor", "revoke", self.gen))
        except Exception as exc:
            answer, ok = "error:" + type(exc).__name__, False
        self.j.write("device_revoke", gen=self.gen, why=why, ok=ok,
                     device_seq=answer.get("seq") if isinstance(answer, dict) else None)
        return ok

    def _cancel(self, m, now):
        self.gen += 1
        self.revoked_sample = max(self.revoked_sample, self.hb["sample"] if self.hb else -1)
        scope = "all" if m.get("scope") == "all" else "plan"
        ok = self._revoke_on_device("cancel", now)
        self.j.write("revoke", gen=self.gen, scope=scope, key=m.get("key"), reason=str(m.get("reason")),
                     revoked_sample=self.revoked_sample)
        self._send("executor", "revoke", gen=self.gen, scope=scope, key=m.get("key"), reason=str(m.get("reason")))
        if not ok:
            self._begin_kill("device_revoke_failed", now)

    def _receipt_problem(self, m):
        approval, outcome = m.get("approval"), m.get("outcome")
        if approval is None or approval != self.in_flight:
            return "unknown_approval"
        allowed = {"forwarded": ("accepted", "refused", "dropped"), "accepted": ("pressed", "not_pressed", "dropped"),
                   "pressed": ("released",), "not_pressed": ("released",)}
        if outcome not in allowed.get(self.flight, ()):
            return "transition"
        if outcome == "pressed" and not finite(m.get("t_call")):
            return "malformed"
        return ""

    def _status_problem(self, m):
        if not integer(m.get("gen")) or m.get("state") not in EXECUTOR_STATES:
            return "malformed"
        if m["gen"] != self.gen:
            return "generation"
        # On this FIFO, acceptance precedes pending, pressed precedes holding, and
        # the terminal receipt must already have cleared the flight before idle.
        expected = {"accepted": "pending", "pressed": "holding", "not_pressed": "holding"}
        state = expected.get(self.flight) if self.in_flight else None
        if state and m["state"] != state:
            return "transition"
        if not state and m["state"] not in ("idle", "stopped"):
            return "transition"
        return ""

    def _journal_failure(self, exc):
        self.j.write("executor_read_failed", error=type(exc).__name__)
        self.cleaner.mark("executor_read_failed", None)
        self._begin_kill("executor_read_failed", self.clock())

    def _from_executor(self, m, now):
        seq, t, kind = m.get("seq"), m.get("t"), m.get("type")
        why = ""
        if m.get("session") != self.auth.session:
            why = "session"
        elif not integer(seq) or seq <= self.exec_seq:
            why = "order"
        elif not finite(t) or t > now + SKEW_S or (self.exec_t is not None and t < self.exec_t):
            why = "clock"
        elif kind not in ("status", "receipt", "stopped"):
            why = "type"
        elif kind == "status":
            why = self._status_problem(m)
        elif kind == "stopped" and (self.flight in ("pressed", "accepted") and self.in_flight):
            why = "transition"
        elif kind == "receipt":
            why = self._receipt_problem(m)
        wire = m
        if not why:
            # The writer flushes before sending. A plausible state or a forged release
            # is not progress unless the executor itself recorded this exact message.
            try:
                records, _ = self.read_executor()
                sent = next((r["msg"] for r in reversed(records)
                             if r["kind"] == "xsend" and r["msg"]["seq"] == seq), None)
                if sent != m:
                    if (sent and kind == "receipt" and m.get("outcome") == "pressed" and
                            dict(m, t_call=sent.get("t_call")) == sent and finite(sent.get("t_call"))):
                        # Only the call timestamp was damaged. Preserve the wire copy, use the writer's
                        # value, and still require device evidence to extend the original planned deadline.
                        self.j.write("recovered_call_time", mseq=seq, sent=sent["t_call"], received=m["t_call"])
                        m = sent
                    else:
                        why = "no_sender_record"
            except (OSError, ValueError, TypeError, KeyError) as exc:
                self._journal_failure(exc)
                why = "journal_error"
        # Keep rejected traffic too. The audit can check the original send and receipt independently.
        self.j.write("xmsg", type=str(kind), mseq=seq if integer(seq) else None, mt=t if finite(t) else None,
                     state=m.get("state"), approval=m.get("approval"), outcome=m.get("outcome"), why=why,
                     session=m.get("session"), gen=m.get("gen"), t_call=m.get("t_call") if finite(m.get("t_call"))
                     else None, result=m.get("result"), status=m.get("status"), received=now, raw=wire)
        if why:
            return
        # Replayed in the order the executor wrote them: a gap longer than the silent bound is a hang even if the
        # messages behind it arrive now, and a stop acknowledged after its deadline is late however it is read.
        if self.state in ("armed", "stopping") and self.exec_seen is not None and t - self.exec_seen > \
                self.silent_limit():
            self._begin_kill("executor_silent", now, last_seen=self.exec_seen)
        if self.state == "stopping" and kind == "stopped" and t > self.stop["deadline"]:
            self._begin_kill("executor_unresponsive", now)
        self.exec_seq, self.exec_t = seq, t
        self.exec_seen = min(t, now)               # the message's own time: a backlog does not look fresh
        if self.in_flight and self.state == "armed" and kind in ("status", "receipt"):
            self._progress()
        if kind == "status":
            self.exec_state = m["state"]
        elif kind == "receipt":
            approval, outcome = m["approval"], m["outcome"]
            self.flight = outcome
            self.j.write("receipt", known=True, **{k: m.get(k) for k in ("approval", "outcome", "reason", "status",
                                                                          "why", "t_call")})
            if outcome == "pressed":
                # A delayed or damaged acknowledgement cannot move the local deadline on its own.
                if m["t_call"] != self.planned:
                    try:
                        evidence = self.device.target()
                        press = evidence["press"]
                        if (press["session"] == self.auth.session and press["tag"] == approval and
                                press["instance"] == evidence["instance"] and press["t_call"] == m["t_call"] and
                                self.planned <= press["t_call"] <= self.flight_expires and
                                press["t_call"] <= press["t_device"] <= t):
                            self._due(press["t_call"])
                        else:
                            self.j.write("unverified_call_time", approval=approval)
                    except (OSError, EOFError, KeyError, TypeError, ValueError):
                        self.j.write("unverified_call_time", approval=approval)
            if outcome in ("refused", "dropped", "released", "not_pressed") and not (
                    outcome == "not_pressed" and m.get("result") not in (0, None)):
                self.in_flight = None
            if outcome == "released" and m.get("status") != "confirmed":
                self.cleaner.mark("release_unconfirmed", {"approval": approval, "why": m.get("why")})
                self._begin_stop("release_unconfirmed", now)
        elif kind == "stopped":
            self.exec_stopped, self.exec_state = m, "stopped"
            self.j.write("executor_stopped", reason=m.get("reason"), release=m.get("release"), t_msg=t)
            if self.state == "armed":
                self._begin_stop("executor_stopped:" + str(m.get("reason")), now)

    # ------------------------------------------------------------------------------------------------ due work

    def _released_by_executor(self):
        """The target's own last receipt is the executor's release of the approval in flight: its receipt to us is
        only late, so a takeover would add nothing."""
        try:
            target = self.device.target()
            last, press = target["last"], target["press"]
            if not (target["down"] is False and press["session"] == self.auth.session and
                    press["tag"] == self.in_flight == last["tag"] and press["instance"] == last["instance"] ==
                    target["instance"] and integer(last["seq"]) and last["seq"] > press["seq"] and
                    last["op"] == "up" and last["role"] == "executor" and
                    last["attempt"].startswith(f"{self.auth.session}:{self.in_flight}:executor:")):
                return False
            up = self.device.proof(last["seq"])
            return (up["op"] == "up" and up["received"] is True and up["role"] == "executor" and
                    up["attempt"] == last["attempt"] and up["tag"] == self.in_flight and
                    up["instance"] == target["instance"] and up["t"] >= self.planned)
        except Exception:
            return False

    def _deadlines(self, now):
        if self.state not in ("armed", "stopping"):
            return
        if self.in_flight and now > self.takeover_at:
            if self._released_by_executor():
                self.j.write("release_seen", approval=self.in_flight, local_due=self.local_due)
                self.takeover_at = math.inf
            else:
                self._begin_kill("release_overdue", now)
        elif self.state == "armed" and self.may_hold() and now > self.lease_until:
            self._begin_stop("lease_expired", now)

    def poll(self):
        now = self.clock()
        # The sender tail is still required for each accepted message. No
        # speculative read or stop-file stat ahead of an already due cleanup.
        with defer_flush(self.j):
            self._deadlines(now)
            if self.state == "armed" and not self.guardian.alive():
                self._lost_guardian(now)
            if self.state in ("armed", "stopping"):
                if self.exec_lost or not self.executor.alive():
                    self._begin_kill("executor_died", now)
                elif now - self.exec_seen > self.silent_limit():
                    self._begin_kill("executor_silent", now)
        if self.state == "armed":
            if self._stop_file():
                self._begin_stop("stop_file", now)
            elif now > self.auth.valid_until:
                self._begin_stop("authorization_expired", now)
        if self.state == "stopping":
            if self.exec_stopped is not None:
                self._lock(now, self.stop["reason"])
            elif now > self.stop["deadline"]:
                self._begin_kill("executor_unresponsive", now)
        if self.state == "killing":
            status = self.cleaner.progress(now, not self.executor.alive())
            if status == "done":
                self._lock(now, "killed:" + self.cleaner.reason)
            elif status == "alarm":
                # The guardian stays: it watches the executor and releases after this process is gone.
                self._end(now, "executor_not_confirmed_dead", stand_down=False)
        if self.state == "locked":
            if not self.executor.alive():
                self._finish(now)
            elif now - self.locked_at > SHUTDOWN_S:
                self._begin_kill("executor_did_not_exit", now)

    def _stop_file(self):
        try:
            return bool(self.stop_requested())
        except Exception:                # a stop file that cannot be looked at counts as present
            return True

    def _begin_stop(self, reason, now):
        if self.state not in ("starting", "armed"):
            return
        self.gen += 1
        self.stop = dict(reason=reason, t=now, deadline=now + ACK_S)
        self.state = "stopping"
        ok = self._revoke_on_device("stop", now)
        self.j.write("stop", reason=reason, gen=self.gen)
        self._send("executor", "stop", reason=reason, gen=self.gen)
        self._send("agent", "stopping", reason=reason)
        if not ok:
            self._begin_kill("device_revoke_failed", now)

    def _begin_kill(self, reason, now, last_seen=None):
        if self.state in ("killing", "ended") or self.cleaner.t0 is not None:
            return
        self.gen += 1
        self.state = "killing"
        with defer_flush(self.j):
            self.j.write("kill", reason=reason, last_seen=self.exec_seen if last_seen is None else last_seen,
                         gen=self.gen)
            if self.in_flight and now >= self.planned:
                self.cleaner.pending_approval = self.in_flight
            self.cleaner.start(reason, now, self.executor.terminate)

    def _lock(self, now, reason):
        self.state, self.locked_at, self.end_reason = "locked", now, reason
        release = (self.exec_stopped or {}).get("release")
        if release not in (None, "confirmed"):
            self.cleaner.mark("release_unconfirmed", {"stopped": release})
        self.j.write("lockout", reason=reason, markers=list(self.markers))
        self._send("agent", "locked", reason=reason, markers=list(self.markers))
        self._send("executor", "shutdown")

    def _finish(self, now):
        """The executor has exited. Check its journal once more, then let the guardian go."""
        if self.cleaner.t0 is None:
            try:
                records, torn = self.read_executor()
                needs_release = hold_state(records, torn)["needs_release"]
            except (OSError, ValueError, TypeError, KeyError) as exc:
                self._journal_failure(exc)
                needs_release = True
            if needs_release:
                self.cleaner.start("exited_while_held", now, self.executor.terminate)
                self.cleaner.progress(now, True)
        if self.cleaner.t0 is not None and not self.cleaner.done and self.cleaner.progress(now, True) != "done":
            return                       # a cleanup without a confirmed fence waits past the last press deadline
        self._end(now, self.end_reason, stand_down=True)

    def _end(self, now, reason, stand_down):
        self.state = "ended"
        self.end_reason = reason
        if stand_down:
            self._send("guardian", "shutdown")
            self.guardian_released = True
        if not self.defer_release:
            self.finalize()

    def finalize(self):
        """All release work is complete. Only now may persistence block or ACTIVE disappear."""
        self.cleaner.retry_marks()
        clean = not self.markers
        try:
            self.store.release(self.auth.session, clean)
            stored = True
        except Exception as exc:         # the lock and marker stay: the next start is refused until recovery
            stored = False
            self.j.write("store_release_failed", error=type(exc).__name__)
        clean = clean and stored
        self.j.write("end", reason=self.end_reason, clean=clean, markers=list(self.markers),
                     unsaved=[r for r, _ in self.cleaner.unsaved])


# --------------------------------------------------------------------------------------------------- process


def accept_all(listener, roles, session, timeout):
    conns = {}

    def run():
        while len(conns) < len(roles):
            try:
                conn = listener.accept()
                hello = decode(conn.recv_bytes())
            except (OSError, EOFError, ValueError):
                continue
            role = hello.get("role")
            if hello.get("type") == "hello" and role in roles and role not in conns and hello.get("session") == session:
                conns[role] = (conn, hello)
            else:
                conn.close()

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    thread.join(timeout)
    if len(conns) < len(roles):
        raise TimeoutError(f"missing {sorted(set(roles) - set(conns))}")
    return conns


class LoopTrace:
    """One timed sample per supervisor iteration. Nested costs are inclusive.
    The next sample also reports the preceding timing record's flush cost.
    """

    def __init__(self, journal, clock):
        self.journal, self.clock = journal, clock
        self.spans = {}
        self.previous_flush = 0.
        self.previous_end = clock()

    def call(self, label, fn, *args, **kwargs):
        started = self.clock()
        try:
            return fn(*args, **kwargs)
        finally:
            elapsed = self.clock() - started
            self.spans[label] = self.spans.get(label, 0.) + elapsed

    def wrap(self, label, fn):
        return lambda *args, **kw: self.call(label, fn, *args, **kw)

    def finish(self, state, before, timeout, woke, **extra):
        ended = self.clock()
        self.journal.write("cycle", state=state, wait_start=before, timeout=timeout, woke=woke,
                           elapsed=ended - self.previous_end, previous_flush=self.previous_flush,
                           stage_s=dict(self.spans), **extra)
        self.previous_end = ended
        self.previous_flush = self.clock() - ended
        self.spans.clear()


def main():
    from multiprocessing.connection import Listener, wait
    from . import simdevice, winproc
    cfg = winproc.read_config()
    auth = Authorization.from_dict(cfg["auth"])
    out, stop, store = Path(cfg["out"]), Path(cfg["stop_file"]), StateStore(cfg["state_dir"])
    clock = time.perf_counter
    journal = Journal(out / "supervisor.jsonl", "supervisor", clock)
    journal.write("start", pid=os.getpid(), created=cfg["spawn_identity"]["created"], auth=auth.to_dict())
    refusal = start_problem(auth, store, stop, clock())
    if refusal:
        journal.write("refuse_start", reason=refusal)
        return 3
    winproc.timer_resolution()
    key = cfg["authkey"]
    tokens = cfg["device_tokens"]
    listener = Listener(cfg["address"], authkey=bytes.fromhex(key))
    common = dict(auth=auth.to_dict(), out=str(out), device_address=cfg["device_address"],
                  device_key=cfg["device_key"], address=cfg["address"], authkey=key)
    me = winproc.own_handle()
    job = winproc.Job()
    exe = winproc.spawn("research.sekiro_agent.executor",
                        dict(common, stop_file=str(stop), supervisor_handle=int(me), fault=cfg.get("executor_fault"),
                             pending_probe=cfg.get("pending_probe", False), device_token=tokens["executor"]),
                        inherit=[me], stderr_path=out / "executor.stderr")
    job.assign(exe._handle)
    if not job.contains(exe._handle):
        raise OSError("executor is not in the job")
    store.register(auth.session, "executor", exe.pid)
    winproc.feed(exe)        # only a registered executor in the job may receive its configuration
    for_guardian = winproc.inheritable(exe._handle, winproc.SYNCHRONIZE | winproc.PROCESS_TERMINATE)
    guard = winproc.spawn("research.sekiro_agent.guardian",
                          dict(common, state_dir=cfg["state_dir"], supervisor_handle=int(me),
                               executor_handle=int(for_guardian), device_token=tokens["guardian"]),
                          inherit=[me, for_guardian], stderr_path=out / "guardian.stderr")
    guardian_in_job = job.contains(guard._handle)
    journal.write("jobs", executor_in_job=True, guardian_in_job=guardian_in_job)
    if guardian_in_job:
        raise OSError("guardian is in the executor's job")
    # No recovery may run while either may still act (A2_1_R2_Codex A4): both are recorded with the session.
    store.register(auth.session, "guardian", guard.pid)
    winproc.feed(guard)
    winproc.close(me)
    winproc.close(for_guardian)
    conns = accept_all(listener, {"agent", "executor", "guardian"}, auth.session, STARTUP_S)
    listener.close()
    device = simdevice.DeviceClient(cfg["device_address"], bytes.fromhex(cfg["device_key"]), "supervisor",
                                    tokens["supervisor"])
    trace = LoopTrace(journal, clock)
    journal.write = trace.wrap("journal", journal.write)
    journal.emit = trace.wrap("journal_emit", journal.emit)
    device._call = trace.wrap("device", device._call)
    core = SupervisorCore(auth, device, journal, clock, store, executor=winproc.Proc(exe._handle),
                          guardian=winproc.Proc(guard._handle), stop_requested=trace.wrap("stop_file", stop.exists),
                          read_executor=trace.wrap("executor_tail", Tail(out / "executor.jsonl").read),
                          hold_silent_s=cfg.get("hold_silent_s", HOLD_SILENT_S))
    identities = dict(supervisor=cfg["spawn_identity"], executor=exe.config["spawn_identity"],
                      guardian=guard.config["spawn_identity"])
    for role in ("executor", "guardian"):
        if conns[role][1]["pid"] != identities[role]["pid"]:
            raise OSError(f"{role} handshake identity mismatch")
    live = {role: conn for role, (conn, _) in conns.items()}
    core.defer_release = True
    core.arm(executor_pid=exe.pid, guardian_pid=guard.pid, job=True, hold_silent_s=core.hold_silent_s,
             identities=identities)
    while True:
        for to, m in core.drain():
            conn = live.get(to)
            if conn is not None:
                try:
                    trace.call("send_" + to, conn.send_bytes, encode(m))
                except OSError:
                    live.pop(to, None)
                    core.on_eof(to)
        if core.state == "ended":
            now = clock()
            trace.finish(core.state, now, 0., now)
            break
        timeout = max(0.0, min(POLL_S, core.next_deadline() - clock()))
        before = clock()
        if live:
            wait(list(live.values()), timeout)
        else:
            time.sleep(timeout)
        woke = clock()
        for role, conn in list(live.items()):
            try:
                while trace.call("poll_" + role, conn.poll):
                    data = trace.call("recv_" + role, conn.recv_bytes)
                    trace.call("handle_" + role, core.on_message, role, decode(data))
            except (EOFError, OSError):
                live.pop(role, None)
                core.on_eof(role)
        trace.call("core_poll", core.poll)
        trace.finish(core.state, before, timeout, woke)
    if core.guardian_released:
        deadline = clock() + SHUTDOWN_S
        while winproc.alive(guard._handle) and clock() < deadline:
            time.sleep(POLL_S)
    core.finalize()
    journal.write("exit", reason=core.end_reason, markers=list(core.markers))
    for conn in live.values():
        conn.close()
    device.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
