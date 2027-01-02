"""A0 on the Tomoe development fixture, and on copies of it with repeated, paused, missing, stale or cut input.

The expected values below are reference observations for this one fixture (HISTORY.md); the tracker has no knowledge
of them. On a disagreement the assertion shows the first threat that differs, its events and the raw ring entries."""
import gzip
from collections import Counter
from pathlib import Path

import pytest

from research.sekiro_agent import replay
from research.sekiro_agent.threats import TIME_EPS

REPO = Path(__file__).resolve().parents[3]
FIXTURE = REPO / "backend/tests/data/tomoe_mortal_blade.csv.gz"
FIXTURE_SHA256 = "857b6a70f35a03c9041175fdcb13d9c9e35caf4e45d149efaabdf90c9786ee62"
LEAD_MS = 100.0
# (animation, hit, window start in the table, warned, outcome), in the order the candidates appear
EXPECTED = [
    (3085, 1, 1.9, True, "reached"),
    (3086, 1, 1.6, True, "reached"),
    (3004, 1, 0.8, False, "cancelled"),
    (3004, 2, 1.2, False, "cancelled"),
    (3068, 1, 0.9333, True, "reached"),
    (3068, 2, 1.3, True, "reached"),
    (3092, 1, 1.2667, True, "reached"),
    (3092, 2, 1.6333, True, "reached"),
    (3092, 3, 2.1333, True, "reached"),
    (3092, 4, 2.5, True, "reached"),
    (3092, 5, 2.7667, True, "reached"),
    (3092, 6, 3.0667, True, "reached"),
    (3092, 7, 3.8667, True, "reached"),
]


# ---------------------------------------------------------------------------------------------------------- helpers


def groups():
    """The fixture's rows as samples: [[row, ...], ...] in log order."""
    out, key = [], None
    for row in replay.LogReader(FIXTURE):
        if row["t_perf"] != key:
            key = row["t_perf"]
            out.append([])
        out[-1].append(row)
    return out


def rows_of(gs, times=None):
    """Rows of the samples `gs`, with new t_perf values when `times` is given (one per sample)."""
    out = []
    for i, g in enumerate(gs):
        for row in g:
            out.append(dict(row, t_perf=f"{times[i]:.4f}") if times is not None else dict(row))
    return out


def times_of(gs):
    return [float(g[0]["t_perf"]) for g in gs]


def run_rows(rows, lead_ms=LEAD_MS, eps=None):
    stats = Counter()
    samples = list(replay.to_samples(rows, stats))
    tracker = replay.make_tracker(lead_ms, eps=eps)
    events, settlement = replay.replay(samples, tracker)
    stats.update(tracker.stats)
    return samples, events, settlement, stats


def outcomes(events, settlement):
    """(animation, hit, window, warned, outcome) of every threat, in candidate order."""
    out = []
    for key, ev in replay.threats(events, settlement).items():
        end = ev.get("reached") or ev.get("cancelled") or ev.get("unresolved")
        out.append((key[3], key[4], round(ev["candidate"].window_s, 4), "warning" in ev, end.kind if end else "open"))
    return out


def explain(samples, events, settlement, i):
    """The i-th threat's events and the ring entries of its animation at each event's sample."""
    keys = list(replay.threats(events, settlement))
    if i >= len(keys):
        return "no such threat"
    key = keys[i]
    by_index = {s.index: s for s in samples}
    lines = [f"threat {key}"]
    for e in [*events, *settlement]:
        if e.threat == key:
            ring = [x for row in by_index[e.sample].rows for x in row.entries if x[0] == key[3]]
            lines.append(f"  {e.kind} sample {e.sample} t {e.t:.3f} elapsed {e.elapsed_s:.4f} note {e.note!r}; "
                         f"ring {[(a, round(tb, 4), round(ta, 4)) for a, tb, ta in ring[:3]]}")
    return "\n".join(lines)


def assert_outcomes(samples, events, settlement, expected):
    got = outcomes(events, settlement)
    for i, (g, w) in enumerate(zip(got, expected)):
        assert g == w, f"first divergent threat #{i}: got {g}, expected {w}\n" + explain(samples, events, settlement, i)
    assert len(got) == len(expected), f"{len(got)} threats, expected {len(expected)}\n" + \
        explain(samples, events, settlement, min(len(got), len(expected)))


def sig(e):
    """An event without its sample position and log time."""
    return e.kind, e.threat, round(e.elapsed_s, 4), e.note


def assert_same_up_to_the_cut(r, full):
    """The events of a cut log are the full run's, up to its last complete sample (the last one may have lost its
    boss row to the cut)."""
    upto = r.samples[-1].index if r.samples[-1].rows else r.samples[-1].index - 1
    assert [e for e in r.events if e.sample <= upto] == [e for e in full.events if e.sample <= upto]
    assert not [e for e in r.events if e.sample > upto]


@pytest.fixture(scope="module")
def full():
    return replay.run(FIXTURE, LEAD_MS)


# ------------------------------------------------------------------------------------------------- the fixture itself


def test_fixture_identity():
    assert replay.sha256(FIXTURE) == FIXTURE_SHA256
    gs = groups()
    assert len(gs) == 1200
    assert all(sum(r["who"] == "boss" and r["entity"] == "1120830" for r in g) == 1 for g in gs)


def test_fixture_counts_are_computed_separately(full):
    c = replay.counts(full.events, full.settlement)
    assert (c["candidates"], c["warnings"], c["reached"]) == (13, 11, 11)
    assert (c["late"], c["unresolved"], c["unlisted_playbacks"]) == (0, 0, 0)
    assert not full.truncated and full.stats["samples"] == 1200 and full.stats["gaps"] == 0


def test_every_hit_has_its_identity_and_time(full):
    assert_outcomes(full.samples, full.events, full.settlement, EXPECTED)
    for key, ev in replay.threats(full.events, full.settlement).items():
        assert key[:2] == (1, 1120830)
        if "warning" in ev:
            w, r = ev["warning"], ev["reached"]
            assert 0 < w.window_s - w.elapsed_s <= LEAD_MS / 1000 + TIME_EPS
            assert r.elapsed_s >= r.window_s - TIME_EPS
            assert w.sample < r.sample and w.t < r.t


def test_3004_is_cut_before_either_window(full):
    plays = {k: ev for k, ev in replay.threats(full.events, full.settlement).items() if k[3] == 3004}
    assert len(plays) == 2 and len({k[2] for k in plays}) == 1
    for ev in plays.values():
        assert abs(ev["candidate"].t - 14.00) < 0.01                    # the play starts near 14.00 s
        assert "warning" not in ev and "reached" not in ev
        c = ev["cancelled"]
        assert abs(c.elapsed_s - 0.25) < 0.001 and c.note == ""         # it stops advancing at 0.25 s
    # the stop is a fact of a later sample: the parry 3101 had started and advanced before it was called
    stop = next(iter(plays.values()))["cancelled"]
    seen = [a for row in full.samples[stop.sample].rows for a, _, _ in row.entries[:2]]
    assert seen[0] == 3101


def test_3068_into_3092_keeps_both_combos(full):
    ev = replay.threats(full.events, full.settlement)
    plays = {}
    for k in ev:
        plays.setdefault(k[3], set()).add(k[2])
    assert len(plays[3068]) == 1 and len(plays[3092]) == 1 and plays[3068] != plays[3092]
    assert sum(k[3] == 3068 for k in ev) == 2 and sum(k[3] == 3092 for k in ev) == 7
    for k, e in ev.items():
        if k[3] in (3068, 3092):
            assert "reached" in e and "cancelled" not in e and "unresolved" not in e
    first_3092 = min(e["candidate"].sample for k, e in ev.items() if k[3] == 3092)
    last_3068 = max(e["reached"].sample for k, e in ev.items() if k[3] == 3068)
    assert last_3068 < first_3092


@pytest.mark.parametrize("eps", [TIME_EPS, 0.0])
def test_the_float_tolerance_does_not_change_the_counts(eps):
    _, events, settlement, _ = run_rows(rows_of(groups()), eps=eps)
    c = replay.counts(events, settlement)
    assert (c["candidates"], c["warnings"], c["reached"], c["late"]) == (13, 11, 11, 0)


# ------------------------------------------------------------------------------------------------- causality, determinism


def test_every_prefix_gives_the_full_runs_events(full):
    assert replay.prefix_divergence(full.samples, LEAD_MS) is None


def test_same_input_same_events():
    a, b = replay.run(FIXTURE, LEAD_MS), replay.run(FIXTURE, LEAD_MS)
    assert a.events == b.events and a.settlement == b.settlement and a.stats == b.stats


# ------------------------------------------------------------------------------------------------- changed input


def test_repeated_rows_and_samples_change_nothing(full):
    gs = groups()
    doubled, times = [], []
    for g, t in zip(gs, times_of(gs)):
        doubled += [g + [r for r in g if r["who"] == "boss"], g]      # a boss row twice, then the whole sample again
        times += [t, t + 0.0001]
    samples, events, settlement, stats = run_rows(rows_of(doubled, times))
    assert [(sig(e), round(e.t, 4)) for e in events] == [(sig(e), round(e.t, 4)) for e in full.events]
    assert stats["repeated"] == full.stats["repeated"] + 2 * 1200


def test_a_pause_emits_nothing_by_the_wall_clock(full):
    gs, F = groups(), 1 / 60
    warn = next(e for e in full.events if e.kind == "warning" and e.threat[3] == 3092)
    k = warn.sample                                     # pause right after a warning, inside the lead zone
    times = times_of(gs)
    pause = 600
    paused = gs[:k + 1] + [gs[k]] * pause + gs[k + 1:]
    new_times = times[:k + 1] + [times[k] + (i + 1) * F for i in range(pause)] + [t + pause * F for t in times[k + 1:]]
    samples, events, settlement, stats = run_rows(rows_of(paused, new_times))
    assert not [e for e in events if k < e.sample <= k + pause]
    assert [sig(e) for e in events] == [sig(e) for e in full.events]
    reached = next(e for e in events if e.kind == "reached" and e.threat == warn.threat)
    assert reached.t - warn.t > 10                      # the window came after the pause, by animation time


def test_dropped_samples_without_a_gap_keep_every_outcome():
    gs = groups()
    kept = gs[:402] + gs[402::2]                        # every other sample once the game runs: <= 6 entries lost
    samples, events, settlement, stats = run_rows(rows_of(kept))
    assert stats["gaps"] == 0
    assert_outcomes(samples, events, settlement, EXPECTED)
    for e in events:
        if e.kind == "warning":
            assert 0 < e.window_s - e.elapsed_s <= LEAD_MS / 1000 + TIME_EPS


@pytest.mark.parametrize("stride, phase", [(2, 0), (2, 1), (3, 0), (3, 1), (3, 2)])
def test_sparse_warnings_use_the_first_available_sample(full, stride, phase):
    """Keep the clock origin. Only after replay, compare each warning with the full log's window.
    Measuring both ends on the sparse stream can hide time lost before the warning.
    """
    gs = groups()
    kept = [i for i in range(len(gs)) if i == 0 or i % stride == phase]
    samples, events, settlement, stats = run_rows(rows_of([gs[i] for i in kept]))
    assert stats["gaps"] == 0
    assert_outcomes(samples, events, settlement, EXPECTED)

    sparse = replay.threats(events, settlement)
    margins = []
    for key, ref in replay.threats(full.events, full.settlement).items():
        if "warning" not in ref:
            continue
        first = next(i for i in kept if i >= ref["warning"].sample)
        warn = sparse[key]["warning"]
        assert kept[warn.sample] == first, (key, warn, first)
        assert warn.t == full.samples[first].t, (key, warn)
        margin = ref["reached"].t - warn.t
        assert margin > 0, (key, warn, ref["reached"])
        margins.append(margin)
    print(f"stride={stride} phase={phase} shortest lead to full-log window={min(margins) * 1000:.1f} ms")


def test_a_gap_over_a_window_is_late_not_backfilled(full):
    warn = next(e for e in full.events if e.kind == "warning" and e.threat[3] == 3092)
    reach = next(e for e in full.events if e.kind == "reached" and e.threat == warn.threat)
    gs = groups()
    kept = gs[:warn.sample - 5] + gs[reach.sample + 2:]     # the lead zone and the window fall in the gap
    samples, events, settlement, stats = run_rows(rows_of(kept))
    assert stats["gaps"] >= 1
    ev = {k: e for k, e in replay.threats(events, settlement).items() if k[3:] == warn.threat[3:]}
    (e,) = ev.values()
    assert "warning" not in e and e["late"].note == "gap" and "reached" in e
    assert not [x for x in events if x.kind in ("cancelled", "unresolved") and x.threat[3] == 3092]


def test_a_play_lost_in_a_gap_is_unresolved_not_cancelled(full):
    start = next(e for e in full.events if e.threat[3] == 3004).sample
    stop = next(e for e in full.events if e.kind == "cancelled" and e.threat[3] == 3004).sample
    gs = groups()
    kept = gs[:start + 5] + gs[stop + 15:]              # 3004's end and the parry's start are not in the log
    samples, events, settlement, stats = run_rows(rows_of(kept))
    assert stats["gaps"] >= 1
    ends = [e for e in events if e.threat[3] == 3004 and e.kind in ("cancelled", "unresolved", "reached")]
    assert [(e.kind, e.note) for e in ends] == [("unresolved", "gap"), ("unresolved", "gap")]


def test_a_log_that_starts_mid_combo_does_not_backfill_warnings(full):
    first_3092 = next(e for e in full.events if e.threat[3] == 3092).sample
    gs = groups()
    start = first_3092 + 106                            # 3092 is about 1.77 s in: past hits 1 and 2
    samples, events, settlement, stats = run_rows(rows_of(gs[start:]))
    ev = replay.threats(events, settlement)
    late = {k[4]: e["late"].note for k, e in ev.items() if "late" in e}
    assert late == {1: "before_first_observation", 2: "before_first_observation"}
    assert all("warning" in e for k, e in ev.items() if k[4] not in late)
    assert all("reached" in e for e in ev.values())


def test_a_cut_log_leaves_open_windows_unresolved(full):
    cut = 1100                                          # inside 3092, before its hits 4-7
    gs = groups()
    samples, events, settlement, stats = run_rows(rows_of(gs[:cut]))
    assert events == [e for e in full.events if e.sample < cut]
    # hit 4 had its warning before the cut: the warning stays on the unresolved end
    assert {(e.threat[3], e.threat[4], e.note) for e in settlement} == \
        {(3092, 4, "end_of_input,after_warning")} | {(3092, h, "end_of_input") for h in (5, 6, 7)}
    assert all(e.kind == "unresolved" for e in settlement)


def test_a_truncated_gzip_is_read_up_to_the_cut(tmp_path, full):
    data = FIXTURE.read_bytes()
    cut = tmp_path / "cut.csv.gz"
    cut.write_bytes(data[:int(len(data) * 0.6)])
    r = replay.run(cut, LEAD_MS)
    assert r.truncated and r.error
    assert 0 < len(r.samples) < 1200
    assert_same_up_to_the_cut(r, full)


def test_a_csv_cut_inside_its_last_row_is_marked_truncated(tmp_path, full):
    text = gzip.decompress(FIXTURE.read_bytes()).decode("utf-8")
    cut = tmp_path / "cut.csv"
    cut.write_text(text[:text.index("\n", len(text) // 2) + 40], encoding="utf-8", newline="")   # 40 chars into a row
    r = replay.run(cut, LEAD_MS)
    assert r.truncated and r.stats["invalid_rows"] == 1
    assert_same_up_to_the_cut(r, full)


def test_a_stale_read_is_skipped(full):
    gs = groups()
    k = 1050
    times = times_of(gs)
    stale = [r for r in gs[k - 2] if r["who"] == "boss"]   # the boss record as it was two samples earlier
    changed = gs[:k + 1] + [stale] + gs[k + 1:]
    new_times = times[:k + 1] + [(times[k] + times[k + 1]) / 2] + times[k + 1:]
    samples, events, settlement, stats = run_rows(rows_of(changed, new_times))
    assert stats["stale"] == 1
    assert [(sig(e), round(e.t, 4)) for e in events] == [(sig(e), round(e.t, 4)) for e in full.events]


def test_an_out_of_order_sample_is_skipped(full):
    gs = groups()
    k = 1050
    times = times_of(gs)
    changed = gs[:k + 1] + [gs[k + 5]] + gs[k + 1:]         # a later record stamped earlier than the last sample
    new_times = times[:k + 1] + [times[k] - 0.5] + times[k + 1:]
    samples, events, settlement, stats = run_rows(rows_of(changed, new_times))
    assert stats["out_of_order"] == 1
    assert [sig(e) for e in events] == [sig(e) for e in full.events]


def test_rows_of_another_c7110_entity_are_ignored(full):
    gs = groups()
    castle = []                                         # castle Genichiro's phase 3 is c7110 too (entity 1110801)
    for g in gs:
        boss = next(r for r in g if r["who"] == "boss")
        castle.append(g + [dict(boss, entity="1110801", chr="0xC0FFEE")])
    samples, events, settlement, stats = run_rows(rows_of(castle))
    assert stats["other_entity_rows"] == 1200
    assert events == full.events
