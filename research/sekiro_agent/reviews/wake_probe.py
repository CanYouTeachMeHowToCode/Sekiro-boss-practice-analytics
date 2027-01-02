"""Sample the process loop's idle pipe wait. No external connections and no worker processes.
From the repo root: python -B research/sekiro_agent/reviews/wake_probe.py > <external path>
"""
import json
from multiprocessing import Pipe
from multiprocessing.connection import wait
from pathlib import Path
import sys
from time import perf_counter

sys.path.insert(0, str(Path.cwd()))
from research.sekiro_agent import protocol, winproc
from research.sekiro_agent.reviews.windows_r5 import metrics


def probe(n=2000):
    rx, tx = Pipe(duplex=False)
    clock = winproc.timer_resolution()
    samples = []
    try:
        for _ in range(n):
            t = perf_counter()
            wait([rx], protocol.POLL_S)
            samples.append(max(0., perf_counter() - t - protocol.POLL_S))
    finally:
        if clock:
            winproc.timer_resolution_end()
        rx.close()
        tx.close()
    return dict(platform=sys.platform, timeout_s=protocol.POLL_S, slip_ms=metrics(samples), raw_s=samples)


if __name__ == "__main__":
    print(json.dumps(probe()))
