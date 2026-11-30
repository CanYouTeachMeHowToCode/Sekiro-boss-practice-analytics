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

    public sealed record UploadResult(UploadOutcome Outcome, Uploaded? Fight = null, string? Code = null);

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
    /// will never take it: wrong game version, not a log; `Code` says why), Unauthorized (the token was revoked), or
    /// TryLater (no network, server error).</summary>
    public async Task<UploadResult> UploadAsync(FightLog log, string gameSha256, CancellationToken ct = default)
    {
        string query = $"client_fight_id={log.ClientFightId}&app_version={AppVersion.Current}" +
                       $"&game_sha256={gameSha256}&started_at={Uri.EscapeDataString(log.StartedAt.UtcDateTime.ToString("yyyy-MM-ddTHH:mm:ssZ"))}";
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
            if (resp.IsSuccessStatusCode)
            {
                var fight = await JsonSerializer.DeserializeAsync<Uploaded>(await resp.Content.ReadAsStreamAsync(ct), cancellationToken: ct);
                return new UploadResult(UploadOutcome.Stored, fight);
            }
            if (resp.StatusCode == HttpStatusCode.Unauthorized) return new UploadResult(UploadOutcome.Unauthorized);
            if (resp.StatusCode is HttpStatusCode.BadRequest or HttpStatusCode.RequestEntityTooLarge)
                return new UploadResult(UploadOutcome.Refused, Code: await ErrorCode(resp, ct));
            return new UploadResult(UploadOutcome.TryLater);
        }
        catch (Exception e) when (e is HttpRequestException or TaskCanceledException or IOException or JsonException)
        {
            return new UploadResult(UploadOutcome.TryLater);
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
