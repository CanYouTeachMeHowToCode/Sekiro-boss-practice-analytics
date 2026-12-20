using System.Net;
using System.Net.Http.Headers;
using System.Text.Json;
using System.Text.Json.Serialization;

namespace SekiroCompanion.Core;

/// <summary>The site's companion endpoints (backend/app/routers/companion.py): the oldest app version it accepts, the
/// upload of a fight's log, and the list of the user's fights. Only the connection token is sent, over HTTPS.</summary>
public sealed class SiteClient(ConnectionCode connection, HttpClient? http = null)
{
    private readonly HttpClient _http = http ?? new HttpClient { Timeout = TimeSpan.FromMinutes(2) };

    public sealed record VersionInfo([property: JsonPropertyName("min_version")] string MinVersion,
                                     [property: JsonPropertyName("download_url")] string? DownloadUrl);

    public sealed record Uploaded([property: JsonPropertyName("id")] string Id,
                                  [property: JsonPropertyName("status")] string Status,
                                  [property: JsonPropertyName("report_path")] string ReportPath);

    public enum UploadOutcome { Stored, Refused, Unauthorized, TryLater }

    /// <summary>What an upload got: the outcome, the fight the site stored, the site's error code, and the HTTP status
    /// (null when no answer came: no network).</summary>
    public sealed record UploadResult(UploadOutcome Outcome, Uploaded? Fight = null, string? Code = null, int? Status = null);

    /// <summary>The site's refusals that mean it will never take this log, so it may be deleted here. Anything else keeps
    /// the log for later: a proxy's 413 without the site's code, app_too_old (the update will send it), a malformed
    /// request, a server error (2026-12-01: 0.2.0 deleted a log on any 400 or 413).</summary>
    public static readonly IReadOnlySet<string> NeverTaken = new HashSet<string> { "not_a_log", "unsupported_game", "too_large" };

    private Uri Url(string path) => new(connection.Site, path);

    public async Task<VersionInfo?> GetVersionAsync(CancellationToken ct = default)
    {
        try
        {
            using var resp = await _http.GetAsync(Url("/api/companion/version"), ct);
            if (!resp.IsSuccessStatusCode) return null;
            return await JsonSerializer.DeserializeAsync<VersionInfo>(await resp.Content.ReadAsStreamAsync(ct), cancellationToken: ct);
        }
        catch (Exception e) when (e is HttpRequestException or TaskCanceledException or JsonException)
        {
            return null;
        }
    }

    /// <summary>Uploads one fight's log. Stored (or already stored: a retry with the same fight id), Refused (the site
    /// said it will never take it, one of NeverTaken; `Code` says why), Unauthorized (the token was revoked), or
    /// TryLater (anything else: no network, a server error, a proxy's refusal, an app too old).</summary>
    public async Task<UploadResult> UploadAsync(FightLog log, string gameSha256, CancellationToken ct = default)
    {
        string query = $"client_fight_id={log.ClientFightId}&app_version={AppVersion.Current}" +
                       $"&game_sha256={gameSha256}&started_at={Uri.EscapeDataString(log.StartedAt.UtcDateTime.ToString("yyyy-MM-ddTHH:mm:ssZ"))}" +
                       (log.Boss is null ? "" : $"&boss={Uri.EscapeDataString(log.Boss)}");
        try
        {
            await using var file = File.OpenRead(log.Path);
            using var req = new HttpRequestMessage(HttpMethod.Post, Url("/api/companion/fights?" + query))
            {
                Content = new StreamContent(file),
            };
            req.Content.Headers.ContentType = new MediaTypeHeaderValue("application/gzip");
            req.Headers.Authorization = new AuthenticationHeaderValue("Bearer", connection.Token);
            using var resp = await _http.SendAsync(req, ct);
            int status = (int)resp.StatusCode;
            if (resp.IsSuccessStatusCode)
            {
                var fight = await JsonSerializer.DeserializeAsync<Uploaded>(await resp.Content.ReadAsStreamAsync(ct), cancellationToken: ct);
                return new UploadResult(UploadOutcome.Stored, fight, Status: status);
            }
            if (resp.StatusCode == HttpStatusCode.Unauthorized) return new UploadResult(UploadOutcome.Unauthorized, Status: status);
            string? code = await ErrorCode(resp, ct);
            if (resp.StatusCode is HttpStatusCode.BadRequest or HttpStatusCode.RequestEntityTooLarge &&
                code is not null && NeverTaken.Contains(code))
                return new UploadResult(UploadOutcome.Refused, Code: code, Status: status);
            return new UploadResult(UploadOutcome.TryLater, Code: code, Status: status);
        }
        catch (Exception e) when (e is HttpRequestException or TaskCanceledException or IOException or JsonException)
        {
            return new UploadResult(UploadOutcome.TryLater);
        }
    }

    /// <summary>Sends the app's log (gzip) to the site for the private test's administrator: the id it got, or null when
    /// it could not be sent (and why: the HTTP status, null with no answer).</summary>
    public async Task<(string? Id, int? Status)> SendLogAsync(byte[] gzipped, CancellationToken ct = default)
    {
        try
        {
            using var req = new HttpRequestMessage(HttpMethod.Post,
                                                   Url($"/api/companion/logs?app_version={AppVersion.Current}"))
            {
                Content = new ByteArrayContent(gzipped),
            };
            req.Content.Headers.ContentType = new MediaTypeHeaderValue("application/gzip");
            req.Headers.Authorization = new AuthenticationHeaderValue("Bearer", connection.Token);
            using var resp = await _http.SendAsync(req, ct);
            if (!resp.IsSuccessStatusCode) return (null, (int)resp.StatusCode);
            using var doc = await JsonDocument.ParseAsync(await resp.Content.ReadAsStreamAsync(ct), cancellationToken: ct);
            return (doc.RootElement.GetProperty("id").GetString(), (int)resp.StatusCode);
        }
        catch (Exception e) when (e is HttpRequestException or TaskCanceledException or JsonException
                                      or KeyNotFoundException or InvalidOperationException)
        {
            return (null, null);
        }
    }

    private static async Task<string?> ErrorCode(HttpResponseMessage resp, CancellationToken ct)
    {
        try
        {
            using var doc = await JsonDocument.ParseAsync(await resp.Content.ReadAsStreamAsync(ct), cancellationToken: ct);
            return doc.RootElement.GetProperty("detail").GetProperty("code").GetString();
        }
        catch (Exception e) when (e is JsonException or KeyNotFoundException or InvalidOperationException)
        {
            return null;
        }
    }

    public Uri ReportUrl(string reportPath) => Url(reportPath);
}
