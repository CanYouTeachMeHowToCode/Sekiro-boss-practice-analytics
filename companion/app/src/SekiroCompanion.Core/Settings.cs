using System.Security.Cryptography;
using System.Text;
using System.Text.Json;

namespace SekiroCompanion.Core;

/// <summary>
/// The app's local state, in %LOCALAPPDATA%\SekiroCompanion: the site's address and the connection token (the token
/// encrypted with Windows DPAPI for this user, so it is useless if copied to another account or computer), the logs
/// waiting to be uploaded, and the recent fights. Nothing else is stored; uninstalling is deleting the app and this
/// folder.
/// </summary>
public sealed class Settings
{
    public string? Site { get; set; }
    /// <summary>"en" or "zh" once the user picked a language in the window; null follows Windows.</summary>
    public string? Language { get; set; }
    public string? ProtectedToken { get; set; }
    public List<RecentFight> Recent { get; set; } = [];

    public sealed record RecentFight(string Id, DateTimeOffset StartedAt, string ReportUrl);

    public static string Folder { get; set; } =
        Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "SekiroCompanion");

    public static string PendingFolder => Path.Combine(Folder, "pending");
    private static string FilePath => Path.Combine(Folder, "settings.json");
    private static readonly byte[] Entropy = Encoding.UTF8.GetBytes("SekiroCompanion connection token");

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

    public void AddRecent(RecentFight fight)
    {
        Recent.RemoveAll(r => r.Id == fight.Id);
        Recent.Insert(0, fight);
        if (Recent.Count > 20) Recent.RemoveRange(20, Recent.Count - 20);
        Save();
    }
}
