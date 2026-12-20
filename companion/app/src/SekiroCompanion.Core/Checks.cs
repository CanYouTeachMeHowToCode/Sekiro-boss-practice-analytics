using System.Security.Cryptography;

namespace SekiroCompanion.Core;

/// <summary>Which game the app will record (companion/plan.md, decision 6): Sekiro 1.06 without mods. The debug menu
/// (a dinput8.dll in the game folder) is allowed; Mod Engine (Resurrection and other mods) and any other dinput8.dll
/// are not, since the analysis knows only vanilla 1.06 (CLAUDE.md section 20).</summary>
public static class GameChecks
{
    /// <summary>sekiro.exe by SHA-256 (lowercase): the versions the site's analysis supports.</summary>
    public static readonly IReadOnlyDictionary<string, string> SupportedGames = new Dictionary<string, string>
    {
        ["637aca527538c0ec6e1f136c8ed66046e95dfbdbb1f51926e134d9916398b856"] = "1.06",
    };

    /// <summary>dinput8.dll files by SHA-256: the debug menu the owner uses (yuiamoroll's Sekiro Debug Menu, NexusMods
    /// build of 2020-11-21) is allowed; Mod Engine is named so the app can say what it found.</summary>
    public static readonly IReadOnlyDictionary<string, bool> KnownDinput8 = new Dictionary<string, bool>
    {
        ["6bc7cc38647fb9a4297ea7e6f91b57e6be8e44183adf30d66c6d406e0e59d8f9"] = true,    // Sekiro Debug Menu
        ["6eeedbdaf656495922268d458e106ed9e646c350fbc57724a42cebc0c3385505"] = false,   // Mod Engine (the owner's copy, for Resurrection)
    };

    public enum Verdict { Supported, UnsupportedVersion, ModEngine, UnknownMod }

    /// <param name="exeSha256">sekiro.exe's SHA-256</param>
    /// <param name="modules">the modules the game has loaded (name, path)</param>
    /// <param name="fileSha256">SHA-256 of a file (lowercase hex); a parameter so tests need no files</param>
    public static Verdict Check(string exeSha256, IEnumerable<(string Name, string Path)> modules,
                                Func<string, string?> fileSha256)
    {
        if (!SupportedGames.ContainsKey(exeSha256.ToLowerInvariant())) return Verdict.UnsupportedVersion;
        foreach (var (name, path) in modules)
        {
            if (!string.Equals(name, "dinput8.dll", StringComparison.OrdinalIgnoreCase)) continue;
            if (path.StartsWith(Environment.SystemDirectory, StringComparison.OrdinalIgnoreCase)) continue;
            string? hash = fileSha256(path);
            if (hash is null || !KnownDinput8.TryGetValue(hash, out bool allowed)) return Verdict.UnknownMod;
            if (!allowed) return Verdict.ModEngine;
        }
        return Verdict.Supported;
    }

    public static string? Sha256OfFile(string path)
    {
        try
        {
            using var f = File.OpenRead(path);
            return Convert.ToHexStringLower(SHA256.HashData(f));
        }
        catch (IOException) { return null; }
        catch (UnauthorizedAccessException) { return null; }
    }
}

/// <summary>The connection code the site's Companion App page gives: the site's address and a connection token, as
/// "https://site.example#sbpa_...". The app needs nothing else to reach the site, so no server address is built in.</summary>
public sealed record ConnectionCode(Uri Site, string Token)
{
    public const string TokenPrefix = "sbpa_";

    public static ConnectionCode? Parse(string? text)
    {
        text = text?.Trim();
        if (string.IsNullOrEmpty(text)) return null;
        int hash = text.LastIndexOf('#');
        if (hash <= 0) return null;
        string site = text[..hash], token = text[(hash + 1)..];
        if (!token.StartsWith(TokenPrefix, StringComparison.Ordinal) || token.Length < TokenPrefix.Length + 20) return null;
        if (token.Any(c => !(char.IsAsciiLetterOrDigit(c) || c is '_' or '-'))) return null;
        if (!Uri.TryCreate(site, UriKind.Absolute, out var uri)) return null;
        bool local = uri.IsLoopback && uri.Scheme == Uri.UriSchemeHttp;
        if (uri.Scheme != Uri.UriSchemeHttps && !local) return null;          // the token never travels in clear text
        if (uri.AbsolutePath != "/" || !string.IsNullOrEmpty(uri.Query)) return null;
        return new ConnectionCode(new Uri(uri.GetLeftPart(UriPartial.Authority)), token);
    }
}

public static class AppVersion
{
    public const string Current = "0.4.0";

    /// <summary>Whether `version` (x.y.z) is older than `minimum`.</summary>
    public static bool Older(string version, string minimum) =>
        Version.TryParse(version, out var v) && Version.TryParse(minimum, out var m) && v < m;
}
