namespace SekiroCompanion.Core;

/// <summary>
/// Sekiro 1.06 memory layout (offsets relative to the sekiro.exe module), as research/game_state/sekiro_state.py reads
/// it. The HP, posture, position, enemy-list and lock-on offsets come from GrigLog's SekiroNumbersMod
/// (github.com/GrigLog/SekiroNumbersMod, NumbersModDll/data.h); it has no license, so only these facts are used, none of
/// its code. The entity / NpcParam / NpcThinkParam fields and the animation record (module slot 2) were found in this
/// project's research (companion plan step 1).
/// </summary>
public static class Layout
{
    public const int Player = 0x3D5AAC0;
    public static readonly int[] PlayerPos = [0x3D94970, 0x10, 0x5E8, 0xD8];
    public const int Map = 0x3D7A1E0, Areas = 0x518, NAreas = 19, Entry = 0x38;
    public const int Modules = 0x1FF8, Data = 0x18, Hp = 0x130, Post = 0x148;
    public const int Pos = 0x98;
    public static readonly int[] PlayerChr = [0x3D92828, 0x8, 0x0, 0x28, 0x0, 0x28];
    public static readonly int[] Lock = [0x3D92828, 0x8, 0x0, 0x28, 0x0, 0x28, 0x1FF8, 0x108, 0x60];
    public static readonly int[] LockXyz = [0x13C, 0x14C, 0x15C];
    public const int Entity = 0x1A24, NpcParam = 0x68, ThinkParam = 0x2018;
    public const int NSlots = 64;
    public const int RawSlot = 2, RawLen = 0x120;     // the animation record: ten 0x14-byte entries from 0x20, index at 0xE8
}

/// <summary>
/// A boss fight the app records, by entity ID (research/ground_truth/characters/&lt;boss&gt;.json, owner-confirmed), as
/// the site's analysis knows it (analysis/sekiro_analysis/gamelog/bosses.py).
/// </summary>
/// <param name="Slug">the site's boss, sent with each upload</param>
/// <param name="Entities">the fight's characters: each is written to the log every frame</param>
/// <param name="Attempt">a new character with this entity is a new attempt (FightSegmenter; bosses.Boss.attempt)</param>
/// <param name="Unsupported">other placements of the same boss: recognised so the app can say they are not supported,
/// never recorded</param>
public sealed record BossFight(string Slug, IReadOnlySet<int> Entities, int Attempt, IReadOnlySet<int> Unsupported);

/// <summary>The boss fights the app records: castle Genichiro, and Owl (Father) since 0.3.0 (the site analyses his fights
/// since his measurement, research/ground_truth/plan_owl_father.md step 7).</summary>
public static class Bosses
{
    public static readonly BossFight CastleGenichiro = new(
        "genichiro-ashina",
        new HashSet<int> { 1110800, 1110801 },    // phases 1-2 (c7100), phase 3 (c7110)
        1110800,
        new HashSet<int>
        {
            1110890, 1110891,   // Inner Genichiro (Reflection of Strength)
            1120800, 1120830,   // the Sword Saint fight's Genichiro, Way of Tomoe phase
            1100727,            // the prologue
        });

    public static readonly BossFight OwlFather = new(
        "owl-father",
        new HashSet<int> { 1000900, 1000901 },    // Owl (c5060; his Reflection of Strength is the same entity), his bird (c5070)
        1000900,
        new HashSet<int>
        {
            1000990, 1000991,   // Inner Father and his bird
            1110850,            // the Great Shinobi Owl at Ashina Castle
        });

    public static readonly IReadOnlyList<BossFight> All = [CastleGenichiro, OwlFather];

    /// <summary>Every entity the app looks for: the recorded fights' characters and the unsupported placements.</summary>
    public static readonly IReadOnlySet<int> Watched =
        All.SelectMany(b => b.Entities.Concat(b.Unsupported)).ToHashSet();

    /// <summary>The boss whose fight this entity belongs to, or null (an unsupported placement or anything else).</summary>
    public static BossFight? Of(int entity) => All.FirstOrDefault(b => b.Entities.Contains(entity));

    /// <summary>The boss of which this entity is a placement the app does not record, or null.</summary>
    public static BossFight? UnsupportedOf(int entity) => All.FirstOrDefault(b => b.Unsupported.Contains(entity));

    public static bool IsUnsupported(int entity) => UnsupportedOf(entity) is not null;
}

public sealed record Character(ulong Chr, int? Hp, int? HpMax, int? Post, int? PostMax, float[]? Pos, ulong Modules);

public sealed record PlayerState(ulong? Chr, int? Hp, int? HpMax, int? Post, int? PostMax, float[]? Pos);

public sealed record Tracked(ulong Chr, int Entity, int? NpcParam, int? ThinkParam);

/// <summary>Reads the fight state from the game. A port of the Python reader's player(), character(), enemies(),
/// lock_point() and module_regions().</summary>
public sealed class StateReader(GameProcess g)
{
    public PlayerState? Player()
    {
        ulong? p = g.U64(g.Static(Layout.Player));
        ulong? stats = GameProcess.PointerLike(p) ? g.U64(p!.Value + 0x8) : null;
        if (!GameProcess.PointerLike(stats)) return null;
        ulong s = stats!.Value;
        ulong? posPtr = g.Chain(Layout.PlayerPos);
        float[]? pos = posPtr is null ? null : g.F32s(posPtr, 0x40, 0x44, 0x48);
        return new PlayerState(g.Chain(Layout.PlayerChr), g.I32(s + 0x18), g.I32(s + 0x1C), g.I32(s + 0x34),
                               g.I32(s + 0x38), pos);
    }

    public Character? Character(ulong chr)
    {
        ulong? mods = g.U64(chr + Layout.Modules);
        ulong? data = GameProcess.PointerLike(mods) ? g.U64(mods!.Value + Layout.Data) : null;
        ulong? posPtr = g.U64(chr + Layout.Pos);
        if (!GameProcess.PointerLike(data) || !GameProcess.PointerLike(posPtr)) return null;
        ulong d = data!.Value;
        return new Character(chr, g.I32(d + Layout.Hp), g.I32(d + Layout.Hp + 4), g.I32(d + Layout.Post),
                             g.I32(d + Layout.Post + 4), g.F32s(posPtr, 0xC, 0x1C, 0x2C), mods!.Value);
    }

    /// <summary>Every loaded character with a position, in the enemy list's order.</summary>
    public List<Character> Enemies()
    {
        var list = new List<Character>();
        ulong? m = g.U64(g.Static(Layout.Map));
        if (!GameProcess.PointerLike(m)) return list;
        for (int i = 0; i < Layout.NAreas; i++)
        {
            ulong? area = g.U64(m!.Value + Layout.Areas + 8 * (ulong)i);
            if (!GameProcess.PointerLike(area)) continue;
            int? n = g.I32(area);
            ulong? arr = g.U64(area!.Value + 8);
            if (n is null or 0 || !GameProcess.PointerLike(arr) || n > 2000) continue;
            for (int j = 0; j < n; j++)
            {
                ulong? c = g.U64(arr!.Value + (ulong)(j * Layout.Entry));
                var ch = GameProcess.PointerLike(c) ? Character(c!.Value) : null;
                if (ch?.Pos is not null) list.Add(ch);
            }
        }
        return list;
    }

    /// <summary>The loaded characters the app looks for (Bosses.Watched), by entity ID.</summary>
    public List<Tracked> Watched()
    {
        var list = new List<Tracked>();
        foreach (var e in Enemies())
        {
            int? ent = g.I32(e.Chr + Layout.Entity);
            if (ent is int id && Bosses.Watched.Contains(id))
                list.Add(new Tracked(e.Chr, id, g.I32(e.Chr + Layout.NpcParam), g.I32(e.Chr + Layout.ThinkParam)));
        }
        return list;
    }

    public float[]? LockPoint()
    {
        ulong? p = g.Chain(Layout.Lock);
        float[]? xyz = p is null ? null : g.F32s(p, Layout.LockXyz);
        return xyz is not null && xyz.Any(v => Math.Abs(v) > 1e-3) ? xyz : null;
    }

    /// <summary>The animation record (module slot 2) of a character, Layout.RawLen bytes, or null.</summary>
    public byte[]? Raw(ulong? chr)
    {
        if (chr is null) return null;
        ulong? mods = g.U64(chr.Value + Layout.Modules);
        byte[]? table = GameProcess.PointerLike(mods) ? g.Read(mods, 8 * Layout.NSlots) : null;
        if (table is null) return null;
        ulong slot = BitConverter.ToUInt64(table, 8 * Layout.RawSlot);
        return GameProcess.PointerLike(slot) ? g.Read(slot, Layout.RawLen) : null;
    }
}
