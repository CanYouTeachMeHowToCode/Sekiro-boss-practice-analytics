using System.Diagnostics;

namespace SekiroCompanion.Core;

/// <summary>
/// The app's recording loop, on its own thread: finds the game, checks it is a supported one (GameChecks), and while
/// a boss the app records (Bosses: castle Genichiro, Owl (Father), the Way of Tomoe Genichiro, Sword Saint Isshin) is there
/// writes each frame to the fight's log, 60 times a second, as research/game_state/sekiro_state.py `fights` does. A finished
/// fight's log goes to the pending folder for the UploadQueue. When a boss that follows the one being recorded appears
/// (BossFight.Follows: Isshin after Tomoe in the final fight), that fight ends and the follower's starts.
/// </summary>
public sealed class Recorder : IDisposable
{
    public enum GameState { NotRunning, Supported, UnsupportedVersion, ModEngine, UnknownMod }

    /// <param name="Recording">the slug of the boss whose fight is being recorded, or null</param>
    /// <param name="Unsupported">the slug of the boss of which a placement the app does not record is here (Inner
    /// Genichiro, Inner Father, ...), or null; only while nothing is recorded</param>
    public sealed record Status(GameState Game, string? Recording, string? Unsupported);

    public const double FrameSeconds = 1.0 / 60;
    public const int LeadInFrames = 30;

    public event Action<Status>? Changed;
    public event Action<FightLog>? FightFinished;

    private readonly Thread _thread;
    private volatile bool _stop;
    private Status _status = new(GameState.NotRunning, null, null);

    public Recorder()
    {
        _thread = new Thread(Run) { IsBackground = true, Name = "recorder", Priority = ThreadPriority.AboveNormal };
    }

    public Status Current => _status;

    public void Start() => _thread.Start();

    private void Publish(Status s)
    {
        if (s == _status) return;
        _status = s;
        Changed?.Invoke(s);
    }

    private void Run()
    {
        Native.timeBeginPeriod(1);
        try
        {
            while (!_stop)
            {
                using var game = GameProcess.TryOpen();
                if (game is null)
                {
                    Publish(new Status(GameState.NotRunning, null, null));
                    Sleep(2.0);
                    continue;
                }
                try
                {
                    Record(game);
                }
                catch (Exception e)
                {
                    // the recording thread must not end silently: say why in the log and look for the game again
                    AppLog.Write($"recording stopped by an error: {e.GetType().Name}: {e.Message}");
                    Sleep(2.0);
                }
            }
        }
        finally
        {
            Native.timeEndPeriod(1);
        }
    }

    private void Sleep(double seconds)
    {
        var until = Stopwatch.GetTimestamp() + (long)(seconds * Stopwatch.Frequency);
        while (!_stop && Stopwatch.GetTimestamp() < until) Thread.Sleep(50);
    }

    private static GameState Check(GameProcess game, out string exeSha256)
    {
        exeSha256 = game.ExeSha256();
        var verdict = GameChecks.Check(exeSha256, game.Modules().Select(m => (m.Name, m.Path)), GameChecks.Sha256OfFile);
        return verdict switch
        {
            GameChecks.Verdict.Supported => GameState.Supported,
            GameChecks.Verdict.UnsupportedVersion => GameState.UnsupportedVersion,
            GameChecks.Verdict.ModEngine => GameState.ModEngine,
            _ => GameState.UnknownMod,
        };
    }

    private void Record(GameProcess game)
    {
        GameState state;
        string exeSha256;
        try
        {
            state = Check(game, out exeSha256);
        }
        catch (IOException)
        {
            Sleep(2.0);
            return;
        }
        AppLog.Write($"game found: {state}, sekiro.exe SHA-256 {exeSha256}");
        if (state != GameState.Supported)
        {
            Publish(new Status(state, null, null));
            while (!_stop && game.Running) Sleep(2.0);
            AppLog.Write("game closed");
            return;
        }
        var reader = new StateReader(game);
        var segmenter = new FightSegmenter();
        var leadIn = new Queue<string>();
        var recentWolf = new Queue<string>();               // Wolf's last LeadInFrames rows, written or not
        var handedOver = new HashSet<ulong>();              // characters whose fight a following boss took over
        FightLogWriter? writer = null;
        List<Tracked> tracked = [];
        BossFight? fightBoss = null;
        BossFight? unsupportedBoss = null;
        double lastList = double.NegativeInfinity;
        long t0 = Stopwatch.GetTimestamp();
        double next = 0;
        Publish(new Status(GameState.Supported, null, null));
        try
        {
            while (!_stop && game.Running)
            {
                double now = (Stopwatch.GetTimestamp() - t0) / (double)Stopwatch.Frequency;
                if (now - lastList > 1.0)                    // the character list changes rarely: once a second
                {
                    tracked = reader.Watched();
                    handedOver.IntersectWith(tracked.Select(t => t.Chr));      // gone (a reload): may fight again
                    var unsupported = tracked.Select(t => Bosses.UnsupportedOf(t.Entity)).FirstOrDefault(b => b is not null);
                    if (unsupported is not null && unsupportedBoss is null)
                        AppLog.Write($"a placement of a boss the app does not record is here ({unsupported.Slug}): not recorded");
                    unsupportedBoss = unsupported;
                    lastList = now;
                }
                double unix = DateTimeOffset.UtcNow.ToUnixTimeMilliseconds() / 1000.0;
                var player = reader.Player();
                string wolfRow = LogFormat.WolfRow(now, unix, player, reader.Raw(player?.Chr));
                var lockPoint = reader.LockPoint();
                var bossRows = new List<string>();
                bool present = false;
                ulong? attempt = null;
                // a boss that follows the one being recorded is here: that fight ends, the follower's starts
                if (segmenter.InFight && fightBoss is { } current)
                {
                    var follower = Bosses.TakingOver(current, tracked.Where(t => Bosses.Of(t.Entity)?.Follows == current.Slug
                                                                             && reader.Raw(t.Chr) is not null)
                                                                 .Select(t => t.Entity));
                    if (follower is not null)
                    {
                        AppLog.Write($"{follower.Slug} appeared: the {current.Slug} fight ends here");
                        handedOver.UnionWith(tracked.Where(t => current.Entities.Contains(t.Entity)).Select(t => t.Chr));
                        segmenter.Stop();
                        Finish(ref writer);
                        leadIn = new Queue<string>(recentWolf);    // the follower's log starts before he is there
                        fightBoss = follower;
                    }
                }
                // the boss of the fight in progress, or the first one whose character is loaded
                fightBoss = segmenter.InFight && fightBoss is not null ? fightBoss : Bosses.Starting(tracked, handedOver);
                foreach (var t in tracked)
                {
                    if (fightBoss is null || !fightBoss.Entities.Contains(t.Entity) || handedOver.Contains(t.Chr)) continue;
                    var c = reader.Character(t.Chr);
                    if (c is null) continue;
                    byte[]? raw = reader.Raw(t.Chr);
                    bool locked = lockPoint is not null && c.Pos is not null && LogFormat.Distance(c.Pos, lockPoint) < 3.0;
                    bossRows.Add(LogFormat.BossRow(now, unix, t, c, locked, raw));
                    if (raw is not null)
                    {
                        present = true;
                        if (t.Entity == fightBoss.Attempt) attempt = t.Chr;
                    }
                }
                var d = segmenter.Next(now, present, attempt);
                if (d.EndBefore) Finish(ref writer);
                if (d.StartBefore)
                {
                    writer = new FightLogWriter(Settings.PendingFolder, fightBoss!.Slug, DateTimeOffset.UtcNow, exeSha256,
                                                leadIn);
                    AppLog.Write($"fight started: {writer.ClientFightId} ({writer.Boss})");
                }
                if (d.Write)
                {
                    writer!.WriteFrame([wolfRow, .. bossRows]);
                    leadIn.Clear();
                }
                else
                {
                    leadIn.Enqueue(wolfRow);
                    while (leadIn.Count > LeadInFrames) leadIn.Dequeue();
                }
                recentWolf.Enqueue(wolfRow);
                while (recentWolf.Count > LeadInFrames) recentWolf.Dequeue();
                Publish(new Status(GameState.Supported, segmenter.InFight ? fightBoss?.Slug : null,
                                   segmenter.InFight ? null : unsupportedBoss?.Slug));
                next += FrameSeconds;
                double wait = next - (Stopwatch.GetTimestamp() - t0) / (double)Stopwatch.Frequency;
                if (wait > 0) Thread.Sleep(TimeSpan.FromSeconds(wait));
                else if (wait < -0.5) next = (Stopwatch.GetTimestamp() - t0) / (double)Stopwatch.Frequency;   // fell behind
            }
        }
        finally
        {
            segmenter.Stop();
            Finish(ref writer);                               // the game closed mid-fight: keep what was logged
            if (!_stop) AppLog.Write("game closed");
        }
    }

    private void Finish(ref FightLogWriter? writer)
    {
        if (writer is null) return;
        string id = writer.ClientFightId;
        var log = writer.Finish();
        writer = null;
        if (log is null)
        {
            AppLog.Write($"fight ended: {id}, nothing to keep");
            return;
        }
        long bytes = File.Exists(log.Path) ? new FileInfo(log.Path).Length : 0;
        AppLog.Write($"fight ended: {id}, {log.Frames} frames ({log.Frames * FrameSeconds:F0} s), {bytes} bytes, waiting to be sent");
        FightFinished?.Invoke(log);
    }

    public void Dispose()
    {
        _stop = true;
        if (_thread.IsAlive) _thread.Join(TimeSpan.FromSeconds(3));
    }
}
