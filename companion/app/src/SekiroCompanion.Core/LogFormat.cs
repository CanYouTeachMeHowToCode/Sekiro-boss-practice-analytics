using System.Globalization;
using System.Text;

namespace SekiroCompanion.Core;

/// <summary>
/// The fight log, as research/game_state/sekiro_state.py `fights` writes it and the site's analysis
/// (analysis/sekiro_analysis/gamelog/fights.py) reads it: CSV, one row for Wolf and one for each castle Genichiro
/// character per frame, CRLF line ends. Numbers are written exactly as the Python logger writes them (times to 4
/// decimals, positions to 3, addresses as 0x-prefixed lowercase hex, the animation record as lowercase hex), so the
/// two readers can be compared row by row.
/// </summary>
public static class LogFormat
{
    public static readonly string[] Columns =
        ["t_perf", "t_unix", "who", "chr", "entity", "npc_param", "think_param", "locked", "hp", "hpmax", "post",
         "postmax", "x", "y", "z", "raw"];

    public const string Newline = "\r\n";
    public static string Header => string.Join(",", Columns) + Newline;

    private static readonly CultureInfo Inv = CultureInfo.InvariantCulture;

    public static string Fixed(double v, int decimals) => v.ToString("F" + decimals, Inv);

    public static string Hex(ulong? address) => address is ulong a and not 0 ? "0x" + a.ToString("x", Inv) : "";

    private static string Int(int? v) => v?.ToString(Inv) ?? "";

    private static IEnumerable<string> PosFields(float[]? pos) =>
        pos is null ? ["", "", ""] : pos.Select(v => Fixed(v, 3));

    public static string WolfRow(double tPerf, double tUnix, PlayerState? p, byte[]? raw)
    {
        var f = new List<string> { Fixed(tPerf, 4), Fixed(tUnix, 4), "wolf", Hex(p?.Chr), "", "", "", "",
                                   Int(p?.Hp), Int(p?.HpMax), Int(p?.Post), Int(p?.PostMax) };
        f.AddRange(PosFields(p?.Pos));
        f.Add(raw is null ? "" : Convert.ToHexStringLower(raw));
        return string.Join(",", f) + Newline;
    }

    public static string BossRow(double tPerf, double tUnix, Tracked t, Character c, bool locked, byte[]? raw)
    {
        var f = new List<string> { Fixed(tPerf, 4), Fixed(tUnix, 4), "boss", Hex(t.Chr), t.Entity.ToString(Inv),
                                   Int(t.NpcParam), Int(t.ThinkParam), locked ? "1" : "0",
                                   Int(c.Hp), Int(c.HpMax), Int(c.Post), Int(c.PostMax) };
        f.AddRange(PosFields(c.Pos));
        f.Add(raw is null ? "" : Convert.ToHexStringLower(raw));
        return string.Join(",", f) + Newline;
    }

    public static double Distance(float[] a, float[] b)
    {
        double s = 0;
        for (int i = 0; i < 3; i++) s += (a[i] - b[i]) * (double)(a[i] - b[i]);
        return Math.Sqrt(s);
    }
}

/// <summary>The animation record's entries, newest first: (animation ID, time into it before and after that frame's
/// update). A port of fights.entries(); the app does not interpret them (the site does), this is for the tests and
/// for recognising an empty record.</summary>
public static class AnimationRecord
{
    public readonly record struct Entry(int Animation, float TimeBefore, float TimeAfter);

    public static List<Entry> Entries(byte[] raw)
    {
        int pos = BitConverter.ToInt32(raw, 0xE8);
        var list = new List<Entry>();
        for (int d = 1; d <= 10; d++)
        {
            int at = 0x20 + 0x14 * (((pos - d) % 10 + 10) % 10);
            int a = BitConverter.ToInt32(raw, at);
            if (a != -1) list.Add(new Entry(a, BitConverter.ToSingle(raw, at + 4), BitConverter.ToSingle(raw, at + 8)));
        }
        return list;
    }
}
