using System.Globalization;
using System.IO.Compression;
using System.Text.Json;
using SekiroCompanion.Core;

namespace SekiroCompanion.Tests;

/// <summary>
/// The app against the Python reader and analysis it ports, on reference data written by tests/make_fixtures.py from
/// a log the owner recorded: the animation records it reads, the numbers it writes, and where it splits fights must be
/// the Python ones exactly, so the site's analysis reads the app's logs as it read the research logs.
/// </summary>
public class ParityTests
{
    private static string Fixture(string name) => Path.Combine(AppContext.BaseDirectory, "Fixtures", name);

    private static string ReadGz(string name)
    {
        using var gz = new GZipStream(File.OpenRead(Fixture(name)), CompressionMode.Decompress);
        using var r = new StreamReader(gz);
        return r.ReadToEnd();
    }

    [Fact]
    public void AnimationRecordsParseAsInPython()
    {
        using var doc = JsonDocument.Parse(ReadGz("entries.json.gz"));
        int n = 0;
        foreach (var item in doc.RootElement.EnumerateArray())
        {
            var got = AnimationRecord.Entries(Convert.FromHexString(item.GetProperty("raw").GetString()!));
            var want = item.GetProperty("entries").EnumerateArray().ToList();
            Assert.Equal(want.Count, got.Count);
            for (int i = 0; i < want.Count; i++)
            {
                Assert.Equal(want[i][0].GetInt32(), got[i].Animation);
                Assert.Equal(want[i][1].GetDouble(), (double)got[i].TimeBefore);
                Assert.Equal(want[i][2].GetDouble(), (double)got[i].TimeAfter);
            }
            n++;
        }
        Assert.Equal(400, n);
    }

    [Fact]
    public void NumbersAreWrittenAsPythonWritesThem()
    {
        using var doc = JsonDocument.Parse(ReadGz("floats.json.gz"));
        foreach (var item in doc.RootElement.EnumerateArray())
        {
            float v = BitConverter.Int32BitsToSingle((int)item.GetProperty("bits").GetUInt32());
            Assert.Equal(item.GetProperty("f3").GetString(), LogFormat.Fixed(v, 3));
            Assert.Equal(item.GetProperty("f4").GetString(), LogFormat.Fixed(v, 4));
        }
    }

    [Fact]
    public void FightsAreSplitAsTheAnalysisSplitsThem()
    {
        var frames = ReadGz("frames.csv.gz").Split('\n', StringSplitOptions.RemoveEmptyEntries)
            .Select(line => line.Split(','))
            .Select(f => (T: double.Parse(f[0], CultureInfo.InvariantCulture), Present: f[1] == "1",
                          C7100: f[2].Length > 0 ? Convert.ToUInt64(f[2], 16) : (ulong?)null))
            .ToList();
        using var doc = JsonDocument.Parse(ReadGz("fights.json.gz"));
        var want = doc.RootElement.EnumerateArray().Select(a => (a[0].GetInt32(), a[1].GetInt32())).ToList();

        var seg = new FightSegmenter();
        var got = new List<(int, int)>();
        int? start = null;
        for (int k = 0; k < frames.Count; k++)
        {
            var d = seg.Next(frames[k].T, frames[k].Present, frames[k].C7100);
            if (d.EndBefore && start is not null) { got.Add((start.Value, k)); start = null; }
            if (d.StartBefore) start = k;
        }
        if (start is not null) got.Add((start.Value, frames.Count));
        Assert.NotEmpty(want);
        Assert.Equal(want, got);
    }

    [Fact]
    public void TheHeaderIsTheAnalysisColumns()
    {
        Assert.Equal("t_perf,t_unix,who,chr,entity,npc_param,think_param,locked,hp,hpmax,post,postmax,x,y,z,raw\r\n",
                     LogFormat.Header);
    }

    [Fact]
    public void RowsAreWrittenAsThePythonLoggerWritesThem()
    {
        // a wolf row and a boss row of the 2026-11-30 log, rebuilt from their values
        var player = new PlayerState(0x7ff4a3c2b010, 1120, 1120, 420, 420, [-212.11f, -48.396f, 268.519f]);
        Assert.Equal("1.0000,1796000000.5000,wolf,0x7ff4a3c2b010,,,,,1120,1120,420,420,-212.110,-48.396,268.519,\r\n",
                     LogFormat.WolfRow(1.0, 1796000000.5, player, null));
        Assert.Equal("1.0000,1796000000.5000,wolf,,,,,,,,,,,,,\r\n", LogFormat.WolfRow(1.0, 1796000000.5, null, null));
        var t = new Tracked(0x7ff4a7b176a0, 1110800, 71001000, 71000000);
        var c = new Character(0x7ff4a7b176a0, 13183, 13183, 3100, 3100, [1f, 2f, 3f], 0);
        Assert.Equal("2.5000,1796000001.0000,boss,0x7ff4a7b176a0,1110800,71001000,71000000,1,13183,13183,3100,3100,1.000,2.000,3.000,0aff\r\n",
                     LogFormat.BossRow(2.5, 1796000001.0, t, c, true, [0x0a, 0xff]));
    }
}

public class SegmenterTests
{
    [Fact]
    public void AGapOfUpToThreeSecondsIsTheSameFight()
    {
        var s = new FightSegmenter();
        Assert.True(s.Next(0, true, 1).StartBefore);
        Assert.True(s.Next(2.99, false, null).Write);
        Assert.False(s.Next(3.0, false, null).EndBefore);       // 3.0 s is not more than Gone
        Assert.True(s.Next(3.01, false, null).EndBefore);
        Assert.False(s.InFight);
    }

    [Fact]
    public void ANewPhaseOneCharacterIsANewFight()
    {
        var s = new FightSegmenter();
        s.Next(0, true, 1);
        s.Next(1, true, null);                                   // phase 3: no phase-1/2 character
        var d = s.Next(2, true, 2);
        Assert.True(d.EndBefore && d.StartBefore && d.Write);
    }

    [Fact]
    public void NothingIsWrittenOutsideAFight()
    {
        var s = new FightSegmenter();
        Assert.False(s.Next(0, false, null).Write);
        Assert.False(s.Stop());
    }
}
