using System.Diagnostics;

namespace SekiroCompanion.Core;

/// <summary>
/// Uploads the logs waiting in the pending folder, oldest first. A log the site stored is deleted locally (the site
/// keeps it); one the site says it will never take (SiteClient.NeverTaken) is deleted too and reported. Anything else
/// keeps the log: it is tried again RetrySeconds later, also after a restart of the app. A revoked connection stops the
/// queue until the user connects again. Every attempt is written to the app's log, and the last one is shown in the
/// window, with the HTTP status (0.2.1: a proxy's 413 showed only "1 fight waiting" for an hour).
/// </summary>
public sealed class UploadQueue : IDisposable
{
    public const int RetrySeconds = 60;

    /// <summary>One upload attempt: when, how it ended, the site's error code and the HTTP status (null: no answer).</summary>
    public sealed record Attempt(DateTimeOffset At, SiteClient.UploadOutcome Outcome, string? Code, int? Status);

    /// <summary>The queue as the window shows it: fights waiting, whether one is being sent now, the connection
    /// revoked, the last refusal, and the last attempt.</summary>
    public sealed record State(int Waiting, bool Unauthorized, string? LastRefusal, bool Sending = false, Attempt? Last = null);

    public event Action<State>? Changed;
    public event Action<Settings.RecentFight>? Uploaded;

    private readonly Settings _settings;
    private readonly SemaphoreSlim _wake = new(0);
    private readonly CancellationTokenSource _cts = new();
    private Task? _loop;
    private bool _unauthorized, _sending;
    private string? _lastRefusal;
    private Attempt? _last;

    public UploadQueue(Settings settings) => _settings = settings;

    public void Start() => _loop = Task.Run(Loop);

    /// <summary>Upload now (a fight just finished, or the user connected).</summary>
    public void Wake()
    {
        _unauthorized = false;
        _wake.Release();
    }

    public static List<FightLog> Waiting()
    {
        if (!Directory.Exists(Settings.PendingFolder)) return [];
        return Directory.GetFiles(Settings.PendingFolder, "*.csv.gz.json")
            .Select(FightLog.ReadMeta).OfType<FightLog>().Where(l => File.Exists(l.Path))
            .OrderBy(l => l.StartedAt).ToList();
    }

    private void Publish() => Changed?.Invoke(new State(Waiting().Count, _unauthorized, _lastRefusal, _sending, _last));

    private async Task Loop()
    {
        while (!_cts.IsCancellationRequested)
        {
            await UploadAll();
            Publish();
            try { await _wake.WaitAsync(TimeSpan.FromSeconds(RetrySeconds), _cts.Token); }
            catch (OperationCanceledException) { return; }
        }
    }

    private async Task UploadAll()
    {
        var connection = _settings.Connection;
        if (connection is null || _unauthorized) return;
        var client = new SiteClient(connection);
        foreach (var log in Waiting())
        {
            long size = File.Exists(log.Path) ? new FileInfo(log.Path).Length : 0;
            _sending = true;
            Publish();
            var watch = Stopwatch.StartNew();
            SiteClient.UploadResult result;
            try
            {
                result = await client.UploadAsync(log, log.GameSha256, _cts.Token);
            }
            finally
            {
                _sending = false;
            }
            _last = new Attempt(DateTimeOffset.Now, result.Outcome, result.Code, result.Status);
            AppLog.Write($"upload {log.ClientFightId} ({size} bytes): {result.Outcome}, " +
                         $"HTTP {result.Status?.ToString() ?? "no answer"}{(result.Code is null ? "" : $", {result.Code}")}, " +
                         $"{watch.ElapsedMilliseconds} ms");
            switch (result.Outcome)
            {
                case SiteClient.UploadOutcome.Stored:
                    log.Delete();
                    var recent = new Settings.RecentFight(result.Fight!.Id, log.StartedAt,
                                                          client.ReportUrl(result.Fight.ReportPath).ToString());
                    _settings.AddRecent(recent);
                    Uploaded?.Invoke(recent);
                    break;
                case SiteClient.UploadOutcome.Refused:
                    log.Delete();
                    AppLog.Write($"deleted {log.ClientFightId}: the site will never take it ({result.Code})");
                    _lastRefusal = result.Code ?? "refused";
                    break;
                case SiteClient.UploadOutcome.Unauthorized:
                    _unauthorized = true;
                    AppLog.Write("the connection was revoked: uploads stop until the app connects again");
                    return;
                default:
                    return;                                   // kept: tried again later
            }
            Publish();
        }
    }

    public void Dispose()
    {
        _cts.Cancel();
        try { _loop?.Wait(TimeSpan.FromSeconds(3)); } catch (AggregateException) { }
    }
}
