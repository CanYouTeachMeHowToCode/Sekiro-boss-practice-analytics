"""A2.1 simulated guardian with a contended state lock. From a repo root, python -B clock_probe.py"""
from pathlib import Path
import json
import sys
import tempfile
import time

sys.path[:0] = [str(Path.cwd()), str(Path("research/sekiro_agent/tests").resolve())]
from research.sekiro_agent import protocol as P
from research.sekiro_agent.guardian import GuardianCore
from research.sekiro_agent.simdevice import SimDevice
import a2_1_world as W


class Dead:
    def alive(self):
        return False

    def terminate(self):
        pass


def probe():
    auth = W.World().auth
    clock = time.perf_counter
    dev = SimDevice(clock)
    dev.session = auth.session
    with tempfile.TemporaryDirectory() as td:
        writer, holder = P.StateStore(td), P.StateStore(td)
        j = P.MemoryJournal("guardian", clock)
        history = [dict(t=clock(), who="executor", seq=0, kind="intent", approval="a1")]
        g = GuardianCore(auth, dev.port("guardian"), j, clock, writer, supervisor=Dead(), executor=Dead(),
                         read_records=lambda: (history, False))
        with holder._mutex(.1):
            t0 = clock()
            assert dev.port("executor").down(tag="a1", deadline=t0+.008, gen=0, t_call=t0)
            time.sleep(.012)
            t = clock()
            g.tick()
        for _ in range(5):
            g.tick()
        ups = [(r["t"] - t) * 1000 for r in dev.log if r["op"] == "up" and r["received"]]
        return dict(first_ms=ups[0], final_ms=ups[-1], attempts=len(ups),
                    alarm_stored=any(x["reason"] == "supervisor_died" for x in writer.entries()))


if __name__ == "__main__":
    if Path(tempfile.gettempdir()).resolve().is_relative_to(Path.cwd().resolve()):
        raise SystemExit("Choose a TEMP outside the repo")
    for _ in range(5):
        print(json.dumps(probe()))
