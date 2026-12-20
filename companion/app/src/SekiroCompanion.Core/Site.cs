using System.Net;
using System.Text.Json;

namespace SekiroCompanion.Core;

/// <summary>The site's address as the user types it on the first run (the invitation gives it; no address is built into
/// the app, since the private test's address holds the server's IP). Only the origin is kept: https, or plain http on
/// this computer for local testing, the same rule as a connection code.</summary>
public static class SiteAddress
{
    public static Uri? Parse(string? text)
    {
        text = text?.Trim();
        if (string.IsNullOrEmpty(text) || text.Any(char.IsWhiteSpace)) return null;
        if (!text.Contains("://", StringComparison.Ordinal)) text = "https://" + text;
        if (!Uri.TryCreate(text, UriKind.Absolute, out var uri) || string.IsNullOrEmpty(uri.Host)) return null;
        bool local = uri.IsLoopback && uri.Scheme == Uri.UriSchemeHttp;
        if (uri.Scheme != Uri.UriSchemeHttps && !local) return null;           // logins and tokens never travel in clear
        if (!string.IsNullOrEmpty(uri.UserInfo)) return null;
        return new Uri(uri.GetLeftPart(UriPartial.Authority));
    }

    /// <summary>Whether `url` is a page of `site` (same scheme, host and port).</summary>
    public static bool IsOn(Uri site, string? url) =>
        Uri.TryCreate(url, UriKind.Absolute, out var u) &&
        Uri.Compare(u, site, UriComponents.SchemeAndServer, UriFormat.Unescaped, StringComparison.OrdinalIgnoreCase) == 0;
}

/// <summary>Connecting the app to the account logged in on the site in the app's window: with that login's cookie the
/// app asks the site for a connection token (POST /api/companion/tokens, as the Companion App page does), so the user no
/// longer copies a connection code.</summary>
public static class SiteLogin
{
    /// <summary>The name of the site's session cookie (backend/app/auth.py).</summary>
    public const string SessionCookie = "session";

    /// <summary>What asking for a token gave: the token; or NotLoggedIn (the site said no to this login, so the same
    /// cookie is not tried again); or neither (the site could not be reached: try again later).</summary>
    public sealed record TokenResult(string? Token, bool NotLoggedIn);

    /// <summary>A new connection token for the user logged in with the session cookie `session`.</summary>
    public static async Task<TokenResult> CreateTokenAsync(Uri site, string session, HttpClient? http = null,
                                                           CancellationToken ct = default)
    {
        if (SiteAddress.Parse(site.ToString()) is null || string.IsNullOrEmpty(session)) return new(null, true);
        http ??= new HttpClient { Timeout = TimeSpan.FromSeconds(30) };
        try
        {
            using var req = new HttpRequestMessage(HttpMethod.Post, new Uri(site, "/api/companion/tokens"));
            req.Headers.Add("Cookie", $"{SessionCookie}={session}");
            using var resp = await http.SendAsync(req, ct);
            if (resp.StatusCode is HttpStatusCode.Unauthorized or HttpStatusCode.Forbidden) return new(null, true);
            if (resp.StatusCode != HttpStatusCode.Created && resp.StatusCode != HttpStatusCode.OK) return new(null, false);
            using var doc = await JsonDocument.ParseAsync(await resp.Content.ReadAsStreamAsync(ct), cancellationToken: ct);
            string? token = doc.RootElement.GetProperty("token").GetString();
            // the same check as a pasted code: a token of the site's form, nothing else
            return token is not null && ConnectionCode.Parse($"{site}#{token}") is not null
                ? new(token, false)
                : new(null, false);
        }
        catch (Exception e) when (e is HttpRequestException or TaskCanceledException or JsonException
                                      or KeyNotFoundException or InvalidOperationException)
        {
            return new(null, false);
        }
    }

    /// <summary>Whether the site takes this shared password: true, false (401: wrong), or null (no answer, so it cannot
    /// be told). The window checks a password before giving it to the page, since WebView2 asks only once a page: a
    /// wrong one would leave the page blank with no second chance (2026-11-30).</summary>
    public static async Task<bool?> SitePasswordWorksAsync(Uri site, string user, string password, HttpClient? http = null,
                                                           CancellationToken ct = default)
    {
        if (SiteAddress.Parse(site.ToString()) is null) return false;          // never sent in clear
        http ??= new HttpClient { Timeout = TimeSpan.FromSeconds(20) };
        try
        {
            using var req = new HttpRequestMessage(HttpMethod.Get, site);
            req.Headers.Authorization = new System.Net.Http.Headers.AuthenticationHeaderValue(
                "Basic", Convert.ToBase64String(System.Text.Encoding.UTF8.GetBytes($"{user}:{password}")));
            using var resp = await http.SendAsync(req, HttpCompletionOption.ResponseHeadersRead, ct);
            return resp.StatusCode != HttpStatusCode.Unauthorized;
        }
        catch (Exception e) when (e is HttpRequestException or TaskCanceledException)
        {
            return null;
        }
    }
}
