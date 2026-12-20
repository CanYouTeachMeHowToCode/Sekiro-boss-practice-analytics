"""The status reader's rules on a made-up game in memory (game_status.py): True and False only from a complete read of a
settled Wolf, unknown otherwise, nothing carried over a load; the same for a boss's difficulty effects.
Run: python -m pytest research/game_state/tests"""
import struct
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "research/game_state"))
import game_status as gs  # noqa: E402
import sekiro_state as ss  # noqa: E402

BASE = 0x140000000
MAIN = [127000, 141000, 9280, 9480, 900300, 118600, 5221, 150000, 8610, 8600, 3999]    # the main save's kind of list
CHARM = [127000, 141000, 9280, 9480, 900300, 118600, 5221, 150000, 3999]
ARENA = MAIN + [150420, 150421]                                                          # Flowing Water's two effects
BOSS_MAIN = [5325, 5375, 6021, 7951, 7955, 200004, 200050]                               # castle Genichiro, read 2026-12-18


class FakeGame:
    """Pointers and records at made-up addresses; the reader's Game interface."""

    def __init__(self, version=True):
        self.mem, self.version, self.lock_on, self.chars = {}, version, None, []
        self.put_u64(BASE + gs.WORLD_CHR_MAN, 0x7000_0000_0000)
        self.put_u64(BASE + ss.PLAYER, 0x7100_0000_0000)
        self.put_i32(0x7100_0000_0000 + gs.NEW_GAME, 7)

    def put_u64(self, addr, v):
        self.mem[addr] = struct.pack("<Q", v)

    def put_i32(self, addr, v):
        self.mem[addr] = struct.pack("<i", v)

    def wolf(self, chr_ins, ids, break_link=False, loop=False):
        """Wolf at chr_ins with a list of these effects (0 ids: an empty list)."""
        self.put_u64(0x7000_0000_0000 + gs.PLAYER_INS, chr_ins)
        self.lock_on = chr_ins
        self.effects(chr_ins, ids, break_link, loop)

    def boss(self, chr_ins, entity, ids, hpmax=13183, postmax=5445, break_link=False):
        """A character with this entity ID and these effects among the loaded ones."""
        self.put_i32(chr_ins + gs.OFFSETS["entity"], entity)
        self.put_i32(chr_ins + gs.OFFSETS["npc_param"], 71001000)
        self.effects(chr_ins, ids, break_link)
        self.chars = [c for c in self.chars if c["chr"] != chr_ins]
        self.chars.append({"chr": chr_ins, "hp": hpmax, "hpmax": hpmax, "post": postmax, "postmax": postmax, "pos": (0, 0, 0)})

    def effects(self, chr_ins, ids, break_link=False, loop=False):
        mgr = chr_ins + 0x10_0000
        self.put_u64(chr_ins + gs.SPEFFECT_MANAGER, mgr)
        recs = [chr_ins + 0x20_0000 + gs.RECORD * k for k in range(len(ids))]
        self.put_u64(mgr + gs.FIRST, recs[0] if recs else 0)
        for k, (r, i) in enumerate(zip(recs, ids)):
            raw = bytearray(gs.RECORD)
            struct.pack_into("<f", raw, gs.TIME_LEFT, -1.0)
            struct.pack_into("<i", raw, gs.ID, i)
            nxt = recs[k + 1] if k + 1 < len(recs) else (recs[0] if loop else 0)
            struct.pack_into("<Q", raw, gs.NEXT, nxt)
            struct.pack_into("<Q", raw, gs.PREV, (recs[k - 1] if k else 0) + (8 if break_link and k == 3 else 0))
            self.mem[r] = bytes(raw)

    def none(self):
        self.put_u64(0x7000_0000_0000 + gs.PLAYER_INS, 0)
        self.lock_on = None

    def enemies(self):
        return [dict(c) for c in self.chars]

    # the reader's Game interface
    def static(self, off):
        return BASE + off

    def read(self, addr, n):
        if addr in self.mem and len(self.mem[addr]) >= n:
            return self.mem[addr][:n]
        for a, b in self.mem.items():
            if a <= addr and addr + n <= a + len(b):
                return b[addr - a:addr - a + n]
        return None

    def u64(self, addr):
        b = self.read(addr, 8)
        return struct.unpack("<Q", b)[0] if b else None

    def i32(self, addr):
        b = self.read(addr, 4)
        return struct.unpack("<i", b)[0] if b else None

    def chain(self, offs):
        return self.lock_on

    def version_ok(self):
        return self.version


class Clock:
    def __init__(self):
        self.t = 100.0

    def __call__(self):
        return self.t


def reader(game):
    clock = Clock()
    return gs.StatusReader(game, clock), clock


def states(s):
    return s["charmless_active"], s["demon_bell_active"]


def test_both_statuses_from_a_settled_complete_read():
    g = FakeGame()
    g.wolf(0x7ff4_a516_1870, MAIN)
    r, clock = reader(g)
    first = r.snapshot()
    assert states(first) == (None, None) and first["why"] == "Wolf not settled yet" and first["load"] == 1
    clock.t += gs.SETTLE_S
    s = r.snapshot()
    assert states(s) == (True, True) and s["why"] is None and s["ng_cycle"] == 7 and s["settled"]
    g.wolf(0x7ff4_a3ab_4fa0, CHARM)             # another save: a new load, settled again before anything counts
    s = r.snapshot()
    assert s["load"] == 2 and states(s) == (None, None)
    clock.t += gs.SETTLE_S
    assert states(r.snapshot()) == (False, False)


def test_the_stand_in_around_a_load_is_unknown_not_absent():
    """2026-12-18: around each load the game holds a character with an empty list for about 0.1 s."""
    g = FakeGame()
    g.wolf(0x7ff4_1a02_ce30, [])
    r, clock = reader(g)
    clock.t += 5 * gs.SETTLE_S                  # even if it stayed
    s = r.snapshot()
    clock.t += gs.SETTLE_S
    s = r.snapshot()
    assert states(s) == (None, None) and s["why"].startswith("only 0 effects")


def test_no_wolf_or_two_routes_that_disagree_are_unknown():
    g = FakeGame()
    g.none()
    r, clock = reader(g)
    s = r.snapshot()
    assert states(s) == (None, None) and s["why"] == "no Wolf" and s["load"] is None
    g.wolf(0x7ff4_a516_1870, MAIN)
    g.lock_on = 0x7ff4_0000_1000                # the lock-on chain says another character
    clock.t += 2 * gs.SETTLE_S
    s = r.snapshot()
    assert states(s) == (None, None) and s["why"] == "the two routes to Wolf disagree"


def test_a_list_that_cannot_be_read_to_its_end_is_unknown():
    for kwargs, why in (({"break_link": True}, "back-link does not match"), ({"loop": True}, "broken link")):
        g = FakeGame()
        g.wolf(0x7ff4_a516_1870, MAIN, **kwargs)
        r, clock = reader(g)
        r.snapshot()
        clock.t += gs.SETTLE_S
        s = r.snapshot()
        assert states(s) == (None, None) and s["why"] == why and s["effects"] is None


def test_another_game_version_is_unknown_even_with_the_effects_there():
    g = FakeGame(version=False)
    g.wolf(0x7ff4_a516_1870, MAIN)
    r, clock = reader(g)
    r.snapshot()
    clock.t += gs.SETTLE_S
    s = r.snapshot()
    assert states(s) == (None, None) and s["ng_cycle"] is None and "version" in s["why"]


def test_nothing_is_carried_over_a_return_to_the_title():
    g = FakeGame()
    g.wolf(0x7ff4_a516_1870, MAIN)
    r, clock = reader(g)
    r.snapshot()
    clock.t += gs.SETTLE_S
    assert states(r.snapshot()) == (True, True)
    g.none()
    assert states(r.snapshot()) == (None, None)
    g.wolf(0x7ff4_a516_1870, MAIN)              # the same address again after a load: still a new load
    s = r.snapshot()
    assert s["load"] == 2 and states(s) == (None, None)


def settled_snapshot(g):
    r, clock = reader(g)
    r.snapshot()
    clock.t += gs.SETTLE_S
    return r, clock, r.snapshot()


def test_flowing_waters_effects_there_or_not_and_one_alone_is_unknown():
    for ids, want, why in ((ARENA, True, None), (MAIN, False, None), (MAIN + [150420], None, "only one of Flowing Water's two effects")):
        g = FakeGame()
        g.wolf(0x7ff4_a516_1870, ids)
        s = settled_snapshot(g)[2]
        assert s["flowing_water_effect"] is want and s["flowing_water_why"] == why
        assert states(s) == (True, True) and s["why"] is None       # the other statuses stand


def test_flowing_water_is_unknown_while_wolf_is():
    g = FakeGame()
    g.wolf(0x7ff4_a516_1870, ARENA)
    r, clock = reader(g)
    s = r.snapshot()
    assert s["flowing_water_effect"] is None and s["flowing_water_why"] == "Wolf not settled yet"


def test_a_bosss_difficulty_effects_from_a_settled_complete_read():
    g = FakeGame()
    g.wolf(0x7ff4_a516_1870, ARENA)
    g.boss(0x7ff4_b000_0000, 1110800, BOSS_MAIN)
    g.boss(0x7ff4_b100_0000, 9999999, [7950, 7954])           # not a boss: left out
    r, clock = reader(g)
    first = r.snapshot()
    assert [b["entity"] for b in first["bosses"]] == [1110800]
    assert first["bosses"][0]["difficulty_effects"] is None and first["bosses"][0]["why"] == "boss not settled yet"
    clock.t += gs.BOSS_EVERY_S / 2
    assert r.snapshot()["bosses"] is None                        # not read this time, and nothing carried over
    clock.t += gs.SETTLE_S
    b = r.snapshot()["bosses"][0]
    assert b["difficulty_effects"] == [7951, 7955] and b["why"] is None and (b["hpmax"], b["postmax"]) == (13183, 5445)


def test_a_bosss_list_that_cannot_be_read_or_another_version_is_unknown():
    g = FakeGame()
    g.wolf(0x7ff4_a516_1870, MAIN)
    g.boss(0x7ff4_b000_0000, 1110800, BOSS_MAIN, break_link=True)
    r, clock, s = settled_snapshot(g)
    clock.t += gs.SETTLE_S
    b = r.snapshot()["bosses"][0]
    assert b["difficulty_effects"] is None and b["why"] == "back-link does not match"
    g = FakeGame(version=False)
    g.boss(0x7ff4_b000_0000, 1110800, BOSS_MAIN)
    r, clock, s = settled_snapshot(g)
    clock.t += gs.SETTLE_S
    b = r.snapshot()["bosses"][0]
    assert b["difficulty_effects"] is None and "version" in b["why"]


def test_a_boss_that_leaves_and_comes_back_starts_over():
    g = FakeGame()
    g.boss(0x7ff4_b000_0000, 1110800, BOSS_MAIN)
    r, clock, s = settled_snapshot(g)
    assert s["bosses"][0]["difficulty_effects"] == [7951, 7955]
    g.chars = []
    clock.t += gs.BOSS_EVERY_S
    assert r.snapshot()["bosses"] == []
    g.boss(0x7ff4_b000_0000, 1110800, [7950, 7954], hpmax=8389, postmax=3465)
    clock.t += gs.BOSS_EVERY_S
    b = r.snapshot()["bosses"][0]
    assert b["difficulty_effects"] is None and b["why"] == "boss not settled yet" and b["seen_s"] == 0


def test_a_spawning_bosss_placeholder_effects_are_unknown():
    """2026-12-18: for about two seconds a spawning boss carries 7040 / 7540 / 7903 (or 7041 / 7541 / 7903) and placeholder
    maxima; once read as [7903] or [] (no difficulty), which must be unknown."""
    for ids in ([5325, 7040, 7540, 7903, 9461], [5325, 7041, 7541, 9461], [7951, 7955, 7903], [7951, 7952, 7955]):
        g = FakeGame()
        g.boss(0x7ff4_b000_0000, 1110801, ids, hpmax=23371, postmax=8229)
        r, clock, s = settled_snapshot(g)
        b = s["bosses"][0]
        assert b["difficulty_effects"] is None and b["why"].startswith("difficulty effects not applied yet")


def test_each_boss_reads_its_own_block():
    g = FakeGame()
    g.boss(0x7ff4_b000_0000, 1120830, [7987, 7991])           # Tomoe: the 7986 block
    g.boss(0x7ff4_b100_0000, 1000900, [7987, 7991])           # Owl with Tomoe's effects: not its block
    g.boss(0x7ff4_b200_0000, 1110890, [7951, 7955])           # Inner Genichiro: no block known
    r, clock, s = settled_snapshot(g)
    got = {b["entity"]: (b["difficulty_effects"], b["why"]) for b in s["bosses"]}
    assert got[1120830] == ([7987, 7991], None)
    assert got[1000900][0] is None and got[1110890] == (None, "no difficulty effects known for this boss")
