using System.Security.Cryptography;
using System.Text;
using System.Text.Json;

namespace SekiroCompanion.Core;

/// <summary>
/// The app's local state, in %LOCALAPPDATA%\SekiroCompanion: the site's address, the connection token and, when the
/// user asks, the private test's shared password (both encrypted with Windows DPAPI for this user, so they are useless if
/// copied to another account or computer), the logs waiting to be uploaded, the recent fights, and the window's browser
/// data (WebView2/: the site's login cookie). Uninstalling is deleting the app and this folder.
/// </summary>
public sealed class Settings
{
    public string? Site { get; set; }
    /// <summary>"en" or "zh" once the user picked a language in the window; null follows Windows.</summary>
    public string? Language { get; set; }
    public string? ProtectedToken { get; set; }
    /// <summary>The shared password in front of the private test's site, the user name and the password on two lines,
    /// when the user chose to keep it.</summary>
    public string? ProtectedSitePassword { get; set; }
    public List<RecentFight> Recent { get; set; } = [];

    public sealed record RecentFight(string Id, DateTimeOffset StartedAt, string ReportUrl);

    public static string Folder { get; set; } =
        Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "SekiroCompanion");

    public static string PendingFolder => Path.Combine(Folder, "pending");
    private static string FilePath => Path.Combine(Folder, "settings.json");
    public static string BrowserFolder => Path.Combine(Folder, "WebView2");
    private static readonly byte[] Entropy = Encoding.UTF8.GetBytes("SekiroCompanion connection token");
    private static readonly byte[] PasswordEntropy = Encoding.UTF8.GetBytes("SekiroCompanion site password");

    public static Settings Load()
    {
        try
        {
            return File.Exists(FilePath)
                ? JsonSerializer.Deserialize<Settings>(File.ReadAllText(FilePath)) ?? new Settings()
                : new Settings();
        }
        catch (JsonException)
        {
            return new Settings();
        }
    }

    public void Save()
    {
        Directory.CreateDirectory(Folder);
        string tmp = FilePath + ".tmp";
        File.WriteAllText(tmp, JsonSerializer.Serialize(this, new JsonSerializerOptions { WriteIndented = true }));
        File.Move(tmp, FilePath, overwrite: true);
    }

    public ConnectionCode? Connection
    {
        get
        {
            if (Site is null || ProtectedToken is null) return null;
            try
            {
                byte[] token = ProtectedData.Unprotect(Convert.FromBase64String(ProtectedToken), Entropy,
                                                       DataProtectionScope.CurrentUser);
                return new ConnectionCode(new Uri(Site), Encoding.UTF8.GetString(token));
            }
            catch (Exception e) when (e is CryptographicException or FormatException)
            {
                return null;
            }
        }
    }

    public void Connect(ConnectionCode code)
    {
        Site = code.Site.ToString();
        ProtectedToken = Convert.ToBase64String(
            ProtectedData.Protect(Encoding.UTF8.GetBytes(code.Token), Entropy, DataProtectionScope.CurrentUser));
        Save();
    }

    public void Disconnect()
    {
        Site = null;
        ProtectedToken = null;
        Save();
    }

    /// <summary>The site the window shows. A different site drops the token and the kept password, which were for the
    /// old one.</summary>
    public void SetSite(Uri site)
    {
        if (Site != site.ToString())
        {
            Site = site.ToString();
            ProtectedToken = null;
            ProtectedSitePassword = null;
        }
        Save();
    }

    /// <summary>Forgets the token (it was revoked), keeping the site, so the window connects again.</summary>
    public void ForgetToken()
    {
        ProtectedToken = null;
        Save();
    }

    public (string User, string Password)? SitePassword
    {
        get
        {
            if (ProtectedSitePassword is null) return null;
            try
            {
                string both = Encoding.UTF8.GetString(ProtectedData.Unprotect(
                    Convert.FromBase64String(ProtectedSitePassword), PasswordEntropy, DataProtectionScope.CurrentUser));
                int nl = both.IndexOf('\n');
                return nl < 0 ? null : (both[..nl], both[(nl + 1)..]);
            }
            catch (Exception e) when (e is CryptographicException or FormatException)
            {
                return null;
            }
        }
    }

    public void KeepSitePassword(string user, string password)
    {
        ProtectedSitePassword = Convert.ToBase64String(ProtectedData.Protect(
            Encoding.UTF8.GetBytes(user + "\n" + password), PasswordEntropy, DataProtectionScope.CurrentUser));
        Save();
    }

    public void ForgetSitePassword()
    {
        ProtectedSitePassword = null;
        Save();
    }

    public void AddRecent(RecentFight fight)
    {
        Recent.RemoveAll(r => r.Id == fight.Id);
        Recent.Insert(0, fight);
        if (Recent.Count > 20) Recent.RemoveRange(20, Recent.Count - 20);
        Save();
    }
}
