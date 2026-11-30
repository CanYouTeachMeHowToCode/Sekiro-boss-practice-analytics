namespace SekiroCompanion.Core;

/// <summary>
/// Uploads the logs waiting in the pending folder, oldest first. A log the site stored is deleted locally (the site
/// keeps it); one it will never take (wrong game version, not a log) is deleted too and reported; on no network or a
/// server error the logs stay and are tried again RetrySeconds later, also after a restart of the app. A revoked
/// connection stops the queue until the user connects again.
/// </summary>
public sealed class UploadQueue : IDisposable
{
    public const int RetrySeconds = 60;

    public sealed record State(int Waiting, bool Unauthorized, string? LastRefusal);

    public event Action<State>? Changed;
    public event Action<Settings.RecentFight>? Uploaded;

    private readonly Settings _settings;
    private readonly SemaphoreSlim _wake = new(0);
    private readonly CancellationTokenSource _cts = new();
    private Task? _loop;
    private bool _unauthorized;
    private string? _lastRefusal;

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

    private void Publish() => Changed?.Invoke(new State(Waiting().Count, _unauthorized, _lastRefusal));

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
            var result = await client.UploadAsync(log, log.GameSha256, _cts.Token);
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
                    _lastRefusal = result.Code ?? "refused";
                    break;
                case SiteClient.UploadOutcome.Unauthorized:
                    _unauthorized = true;
                    return;
                default:
                    return;                                   // no network or a server error: try again later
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
