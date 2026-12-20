using System.IO.Compression;
using System.Text;

namespace SekiroCompanion.Core;

/// <summary>
/// Where one fight ends and the next begins, frame by frame: the rule of the site's analysis
/// (analysis/sekiro_analysis/gamelog/fights.py split_fights), so that each log the app uploads holds exactly one fight.
/// A fight starts when the boss is there (one of its characters with an animation record); it ends when he has not
/// been there for more than Gone seconds, or when a different attempt character appears (BossFight.Attempt; castle
/// Genichiro: a new phase-1/2 character, a new attempt).
/// </summary>
public sealed class FightSegmenter
{
    public const double Gone = 3.0;

    public readonly record struct Decision(bool EndBefore, bool StartBefore, bool Write);

    private bool _inFight;
    private double _lastSeen;
    private ulong? _attempt;

    public bool InFight => _inFight;

    /// <param name="t">seconds, any origin</param>
    /// <param name="present">one of the boss's characters with an animation record this frame</param>
    /// <param name="attempt">the attempt character (BossFight.Attempt; castle Genichiro: entity 1110800) this frame, if
    /// there</param>
    public Decision Next(double t, bool present, ulong? attempt)
    {
        if (present)
        {
            bool end = false, start = false;
            if (!_inFight)
            {
                start = true;
            }
            else if (attempt is not null && _attempt is not null && attempt != _attempt)
            {
                end = start = true;
            }
            if (start)
            {
                _inFight = true;
                _attempt = null;
            }
            _attempt = attempt ?? _attempt;
            _lastSeen = t;
            return new Decision(end, start, true);
        }
        if (_inFight && t - _lastSeen > Gone)
        {
            _inFight = false;
            _attempt = null;
            return new Decision(true, false, false);
        }
        return new Decision(false, false, _inFight);
    }

    /// <summary>The fight in progress ends now (the game closed).</summary>
    public bool Stop()
    {
        bool was = _inFight;
        _inFight = false;
        _attempt = null;
        return was;
    }
}

/// <summary>One fight's log, finished and waiting to be uploaded. Boss: the site's slug of the boss fought; null in the
/// metadata of a log an app before 0.3.0 left waiting, which was castle Genichiro (the site's default).</summary>
public sealed record FightLog(string Path, string ClientFightId, DateTimeOffset StartedAt, int Frames, string GameSha256,
                              string? Boss = null)
{
    /// <summary>The metadata kept beside a waiting log (name.json), so an upload can be retried after a restart.</summary>
    public string MetaPath => Path + ".json";

    public void WriteMeta() => File.WriteAllText(MetaPath, System.Text.Json.JsonSerializer.Serialize(this));

    public static FightLog? ReadMeta(string metaPath)
    {
        try { return System.Text.Json.JsonSerializer.Deserialize<FightLog>(File.ReadAllText(metaPath)); }
        catch (Exception e) when (e is IOException or System.Text.Json.JsonException) { return null; }
    }

    public void Delete()
    {
        File.Delete(Path);
        File.Delete(MetaPath);
    }
}

/// <summary>Writes one fight's log: gzip-compressed CSV (LogFormat), into a folder of logs waiting to be uploaded.
/// The file is written as .part and renamed when the fight ends, so the uploader only ever sees whole logs.</summary>
public sealed class FightLogWriter : IDisposable
{
    /// <summary>Fewer frames than this is no fight for the analysis (fights.MIN_FRAMES): such a log is dropped.</summary>
    public const int MinFrames = 60;

    private readonly StreamWriter _writer;
    private readonly string _part, _final;
    public string Boss { get; }
    public string ClientFightId { get; }
    public DateTimeOffset StartedAt { get; }
    public int Frames { get; private set; }

    /// <param name="leadIn">Wolf's rows of the frames just before the fight (Recorder keeps the last LeadInFrames):
    /// with them the log's first frame has no boss, which tells the analysis the fight's start is in the log; a log that
    /// begins with the boss there means the app was started mid-fight (fights.Fight.from_log_start).</param>
    private readonly string _gameSha256;

    public FightLogWriter(string folder, string boss, DateTimeOffset startedAt, string gameSha256,
                          IEnumerable<string> leadIn)
    {
        Boss = boss;
        _gameSha256 = gameSha256;
        Directory.CreateDirectory(folder);
        ClientFightId = Guid.NewGuid().ToString("N");
        StartedAt = startedAt;
        _final = System.IO.Path.Combine(folder, $"{startedAt.UtcDateTime:yyyyMMdd-HHmmss}-{ClientFightId}.csv.gz");
        _part = _final + ".part";
        var gz = new GZipStream(File.Create(_part), CompressionLevel.Optimal);
        _writer = new StreamWriter(gz, new UTF8Encoding(false), 1 << 16);
        _writer.Write(LogFormat.Header);
        foreach (var r in leadIn) _writer.Write(r);
    }

    public void WriteFrame(IEnumerable<string> rows)
    {
        foreach (var r in rows) _writer.Write(r);
        Frames++;
    }

    /// <summary>The finished log, or null when it was too short to be a fight (and is deleted).</summary>
    public FightLog? Finish()
    {
        _writer.Dispose();
        if (Frames < MinFrames)
        {
            File.Delete(_part);
            return null;
        }
        File.Move(_part, _final, overwrite: true);
        var log = new FightLog(_final, ClientFightId, StartedAt, Frames, _gameSha256, Boss);
        log.WriteMeta();
        return log;
    }

    public void Dispose()
    {
        try { _writer.Dispose(); } catch (ObjectDisposedException) { }
    }
}
