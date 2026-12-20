"""Wolf's game status from the running game, read-only: whether Kuro's Charm is surrendered and the Demon Bell is active, the
new-game cycle, whether Flowing Water's effects are on him, the special effects (SpEffects) on him, and the bosses that are
loaded with the difficulty effects on them (V4 M8 plan B, prototype, 2026-12-18).

Usage (Sekiro 1.06 running; standard library only):
    python -I game_status.py watch <seconds> [<out.jsonl> [<recording ID>]]
                                                             a snapshot 30 times a second (the bosses twice a second);
                                                               written whenever a status, the load or Wolf's effect list
                                                               changes, whenever the bosses were read, and once a second;
                                                               printed when Wolf's status or a boss's difficulty changes.
                                                               The file starts with a header: the recording ID
                                                               (record_session.py binds it to the log), the version check

Read-only, as the research reader (sekiro_state.py): ReadProcessMemory only, nothing written to the game, nothing injected.

Where it reads (game 1.06; SekiroTool's 1.6.0 constants for the first two, checked against the game on 2026-12-18):
    Wolf's ChrIns     [[base + 0x3D7A1E0] + 0x88]   (WorldChrMan.PlayerIns); also the reader's lock-on chain, which must agree
    effect manager    [ChrIns + 0x11D0]; its +0x8 is the first record of a doubly linked list of 0x90-byte records:
                      +0x00 time left (f32, -1 = no limit), +0x04 duration, +0x58 the effect's ID (int32), +0x70 next,
                      +0x78 previous (found 2026-12-18: 27 records on the owner's main save, every back-link consistent)
    new-game cycle    [[base + 0x3D5AAC0] + 0x70]    (GameDataMan; 7 on the owner's eighth playthrough, 0 on the first)
What the effects mean (the game's event scripts, common.emevd): event 801 puts 8600 on Wolf while flag 9830 (Demon Bell) is
on, event 800 puts 8610 on him while flag 6911 (Kuro's Charm given back) is on; SekiroTool names the two flags
IsDemonBellActivated and IsNoKurosCharm. On 2026-12-18 the owner's main save (charm given, bell rung) had both, the charm
save neither.
Flowing Water (skill 280, SkillParam) puts 150420 and 150421 on Wolf: both cut the posture damage he takes to 0.75 (the ten
posture fields of SpEffectParam, which Gokan's Sugar sets to 0.33). On 2026-12-18 they showed on the main save only when he
left a non-combat area or entered a map, so they are reported as there or not, never as the skill learned or not.
The bosses (entity IDs from analysis/sekiro_analysis/gamelog/bosses.py; Inner Genichiro's from m11_01_71_01): each loaded
one's NpcParam, HP and posture, and the effects on it. The difficulty effects of 心中的战场 are 7950-7961 (castle Genichiro,
Isshin, Owl) and 7986-7997 (Tomoe), one of a main and one of a second group (the map events). In each block of twelve the first four are the main
effect and the next eight the second, both by the four states of the save: neither, both, charm given only, bell only
(the second's other four by further flags). Read live on 2026-12-18, castle Genichiro: 7950 + 7954 (charm save), 7951 +
7955 (main save), 7952 + 7956 (main save, bell turned off), 7953 + 7957 (charm save, bell rung); Isshin and Owl 7951 +
7955. While a boss spawns, for about two seconds, it carries other effects (7040 / 7540 / 7903 or 7041 / 7541 / 7903) and
placeholder maxima; a reading counts only with exactly one effect of each group of the boss's block and no other.

A status is True, False or None (unknown) with its reason. Both True and False need a complete read of a settled Wolf: the game version
the reader was built for; Wolf's ChrIns the same by both routes and unchanged for SETTLE_S; the effect list read to its end
with every back-link consistent and at least MIN_EFFECTS records (around a load the game holds a stand-in character with an
empty list for about 0.1 s, and the player data shows the title screen's values). Anything else is unknown, and no earlier
value is carried over.
"""
import json
import struct
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sekiro_state as ss  # noqa: E402

WORLD_CHR_MAN, PLAYER_INS, SPEFFECT_MANAGER = 0x3D7A1E0, 0x88, 0x11D0
FIRST, ID, NEXT, PREV, TIME_LEFT, RECORD = 0x8, 0x58, 0x70, 0x78, 0x0, 0x90
NEW_GAME = 0x70                                     # GameDataMan + this: the new-game cycle (0 = the first playthrough)
CHARMLESS, DEMON_BELL = 8610, 8600                  # the effects events 800 and 801 put on Wolf
FLOWING_WATER = (150420, 150421)                    # SkillParam 280's two effects
OFFSETS = {"entity": 0x1A24, "npc_param": 0x68}     # in a character's ChrIns (read live on 2026-12-18)
BOSSES = {1110800: "castle Genichiro (phases 1-2)", 1110801: "castle Genichiro (phase 3)",
          1110890: "Inner Genichiro (phases 1-2, not analysed)", 1110891: "Inner Genichiro (phase 3, not analysed)",
          1120830: "Genichiro, Way of Tomoe", 1120860: "Sword Saint Isshin", 1000900: "Owl (Father)"}
DIFFICULTY = range(7900, 8000)                      # the difficulty effects of 心中的战场 fall in this range
BLOCK = {1110800: 7950, 1110801: 7950, 1120860: 7950, 1000900: 7950, 1120830: 7986}   # each boss's block (map events)
BOSS_EVERY_S = 0.5                                  # the bosses are read this often
SETTLE_S = 1.0                                      # Wolf's ChrIns unchanged this long before an absence counts
MIN_EFFECTS = 5                                     # a loaded Wolf had 11 (charm save) and 26-31 (main save) on 2026-12-18
LIMIT = 512                                         # a list longer than this is taken as a broken read
FORMAT = 2                                          # the snapshot format (2: Flowing Water and the bosses)


def read_effects(g, chr_ins):
    """([(id, time left)], None) for the whole list, or (None, why) when it cannot be read completely."""
    mgr = g.u64(chr_ins + SPEFFECT_MANAGER)
    if not ss.pointer_like(mgr):
        return None, "no effect manager"
    p, prev, out, seen = g.u64(mgr + FIRST), None, [], set()
    while p:
        if not ss.pointer_like(p) or p in seen:
            return None, "broken link"
        raw = g.read(p, RECORD)
        if raw is None:
            return None, "unreadable record"
        back = struct.unpack_from("<Q", raw, PREV)[0]
        if prev is not None and back != prev:
            return None, "back-link does not match"
        seen.add(p)
        out.append((struct.unpack_from("<i", raw, ID)[0], round(struct.unpack_from("<f", raw, TIME_LEFT)[0], 3)))
        if len(out) > LIMIT:
            return None, "list too long"
        prev, p = p, struct.unpack_from("<Q", raw, NEXT)[0]
    return out, None


def difficulty_of(entity, ids):
    """(the boss's difficulty effects [main, second], None) from the effects on it, or (None, why): exactly one effect of
    each group of the boss's block (BLOCK) and no other in DIFFICULTY. m8_measure.py reads the state file's raw effects
    by this rule too, whatever the file's own conclusion (a file written by an earlier rule)."""
    if entity not in BLOCK:
        return None, "no difficulty effects known for this boss"
    start, d = BLOCK[entity], sorted(i for i in ids if i in DIFFICULTY)
    main = [i for i in d if start <= i < start + 4]
    second = [i for i in d if start + 4 <= i < start + 12]
    if len(main) == 1 and len(second) == 1 and len(d) == 2:
        return main + second, None
    return None, f"difficulty effects not applied yet ({d})"


class StatusReader:
    """Snapshots of Wolf's status, each standing on its own: the reasons travel with the values."""

    def __init__(self, game, clock=time.perf_counter):
        self.g, self.clock = game, clock
        self.version_ok = game.version_ok()
        self.seq, self.load, self.chr_ins, self.since = 0, 0, None, None
        self.boss_since, self.boss_read = {}, None          # a boss's ChrIns -> when first seen; when last read

    def snapshot(self):
        g, t = self.g, self.clock()
        self.seq += 1
        snap = {"format": FORMAT, "seq": self.seq, "t_perf": round(t, 4), "load": None, "settled": False,
                "charmless_active": None, "demon_bell_active": None, "flowing_water_effect": None, "flowing_water_why": None,
                "ng_cycle": None, "effects": None, "why": None, "bosses": None}
        if self.boss_read is None or t - self.boss_read >= BOSS_EVERY_S:
            snap["bosses"], self.boss_read = self.bosses(t), t
        wcm = g.u64(g.static(WORLD_CHR_MAN))
        a = g.u64(wcm + PLAYER_INS) if ss.pointer_like(wcm) else None
        b = g.chain(ss.PLAYER_CHR)
        chr_ins = a if ss.pointer_like(a) and a == b else None
        if chr_ins != self.chr_ins:                 # a new character (a load, a return to the title): start over
            self.chr_ins, self.since = chr_ins, t
            if chr_ins:
                self.load += 1
        if not chr_ins:
            snap["why"] = "no Wolf" if not (ss.pointer_like(a) or ss.pointer_like(b)) else "the two routes to Wolf disagree"
            return snap
        snap["load"] = self.load
        effects, why = read_effects(g, chr_ins)
        gdm = g.u64(g.static(ss.PLAYER))
        ng = g.i32(gdm + NEW_GAME) if ss.pointer_like(gdm) else None
        settled = self.version_ok and t - self.since >= SETTLE_S
        snap.update(settled=settled, effects=[i for i, _ in effects] if effects is not None else None,
                    ng_cycle=ng if settled and ng is not None and 0 <= ng < 100 else None)
        if not self.version_ok:
            snap["why"] = "not the game version the reader was built for"
        elif effects is None:
            snap["why"] = why
        elif len(effects) < MIN_EFFECTS:
            snap["why"] = f"only {len(effects)} effects: Wolf not loaded yet"
        if snap["why"] is None and not settled:
            snap["why"] = "Wolf not settled yet"
        snap["flowing_water_why"] = snap["why"]
        if snap["why"] is None:                     # a complete read of a settled Wolf: present or absent both count
            ids = {i for i, _ in effects}
            snap["charmless_active"], snap["demon_bell_active"] = CHARMLESS in ids, DEMON_BELL in ids
            fw = [i in ids for i in FLOWING_WATER]
            if all(fw) or not any(fw):
                snap["flowing_water_effect"] = all(fw)
            else:
                snap["flowing_water_why"] = "only one of Flowing Water's two effects"
        return snap

    def bosses(self, t):
        """[{entity, boss, chr, npc_param, hp, hpmax, post, postmax, seen_s, effects, difficulty_effects, why}] of every loaded
        boss: difficulty_effects ([main, second] of its block) only from a complete read of a boss seen for SETTLE_S, by the
        game version the reader was built for, with exactly one effect of each group and no other in DIFFICULTY; else None
        with the reason. A boss that leaves and comes back starts over."""
        g, out, here = self.g, [], set()
        for ch in g.enemies():
            ent = g.i32(ch["chr"] + OFFSETS["entity"])
            if ent not in BOSSES:
                continue
            here.add(ch["chr"])
            since = self.boss_since.setdefault(ch["chr"], t)
            effects, why = read_effects(g, ch["chr"])
            b = {"entity": ent, "boss": BOSSES[ent], "chr": hex(ch["chr"]), "npc_param": g.i32(ch["chr"] + OFFSETS["npc_param"]),
                 "hp": ch["hp"], "hpmax": ch["hpmax"], "post": ch["post"], "postmax": ch["postmax"],
                 "seen_s": round(t - since, 3), "effects": sorted(i for i, _ in effects) if effects is not None else None,
                 "difficulty_effects": None, "why": None}
            if not self.version_ok:
                b["why"] = "not the game version the reader was built for"
            elif effects is None:
                b["why"] = why
            elif t - since < SETTLE_S:
                b["why"] = "boss not settled yet"
            else:
                b["difficulty_effects"], b["why"] = difficulty_of(ent, [i for i, _ in effects])
            out.append(b)
        self.boss_since = {c: s for c, s in self.boss_since.items() if c in here}
        return out


def watch(seconds, out=None, recording_id=None):
    g = ss.Game()
    reader, last, last_bosses, beat = StatusReader(g), None, None, 0.0
    print(f"{time.strftime('%H:%M:%S')} attached; game version the reader was built for: {reader.version_ok}", flush=True)
    fh = open(out, "a", encoding="utf-8") if out else None
    if fh:
        fh.write(json.dumps({"type": "header", "format": FORMAT, "recording_id": recording_id, "started_unix": round(time.time(), 3),
                             "t_perf": round(time.perf_counter(), 4), "version_ok": reader.version_ok}) + "\n")
        fh.flush()
    end = time.perf_counter() + seconds
    while time.perf_counter() < end and g.running():
        s = reader.snapshot()
        key = (s["load"], s["settled"], s["charmless_active"], s["demon_bell_active"], s["flowing_water_effect"], s["ng_cycle"],
               s["why"] or s["flowing_water_why"], tuple(sorted(s["effects"])) if s["effects"] is not None else None)
        bkey = tuple((b["entity"], b["chr"], b["npc_param"], b["hpmax"], b["postmax"], b["why"],
                      tuple(b["difficulty_effects"] or ())) for b in s["bosses"]) if s["bosses"] is not None else last_bosses
        if key != last or s["bosses"] is not None or s["t_perf"] - beat >= 1.0:        # the bosses: every read is kept
            line = json.dumps(s, ensure_ascii=False)
            if fh:
                fh.write(line + "\n")
                fh.flush()
            now = time.strftime("%H:%M:%S")
            if key[:7] != (last or ())[:7]:                  # in a fight his effects change all the time: file only
                print(f"{now} Wolf load {s['load']} settled {s['settled']} charmless {s['charmless_active']} "
                      f"bell {s['demon_bell_active']} Flowing Water effects {s['flowing_water_effect']}"
                      f"{' (' + s['flowing_water_why'] + ')' if s['flowing_water_why'] and not s['why'] else ''} NG {s['ng_cycle']} "
                      f"effects {len(s['effects']) if s['effects'] is not None else '-'} why {s['why']}"
                      + (f" ids {sorted(s['effects'])}" if s["effects"] else ""), flush=True)
            if bkey != last_bosses:
                for b in s["bosses"]:
                    print(f"{now} boss {b['boss']} entity {b['entity']} NpcParam {b['npc_param']} HP {b['hpmax']} posture "
                          f"{b['postmax']} difficulty {b['difficulty_effects']} why {b['why']} | effects {b['effects']}", flush=True)
                if not s["bosses"]:
                    print(f"{now} no boss loaded", flush=True)
            last, last_bosses, beat = key, bkey, s["t_perf"]
        time.sleep(1 / 30)
    if fh:
        fh.close()


if __name__ == "__main__":
    if len(sys.argv) < 3 or sys.argv[1] != "watch":
        raise SystemExit(__doc__)
    watch(float(sys.argv[2]), sys.argv[3] if len(sys.argv) > 3 else None, sys.argv[4] if len(sys.argv) > 4 else None)
