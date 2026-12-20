using System.IO.Compression;
using System.Text;

namespace SekiroCompanion.Core;

/// <summary>
/// The app's own log (0.2.1; tester feedback, 2026-12-01: send the owner a log when something goes wrong), in
/// %LOCALAPPDATA%\SekiroCompanion\logs: app.log, rotated at MaxBytes into app.log.1 and app.log.2. It records what the
/// app did (its version, the game it found, fights, upload attempts with their HTTP status) and never the connection
/// token, the shared password or the login cookie, which are never passed to it. Paths are written with %LOCALAPPDATA%
/// and %USERPROFILE% in place of the user's folders, and the Windows user name is masked, since a log may be shared.
/// </summary>
public static class AppLog
{
    public const long MaxBytes = 1_000_000;
    public const int Files = 3;                       // app.log, app.log.1, app.log.2

    private static readonly object Gate = new();

    public static string Folder => Path.Combine(Settings.Folder, "logs");
    public static string FilePath => Path.Combine(Folder, "app.log");

    public static void Write(string message)
    {
        string line = $"{DateTimeOffset.UtcNow:yyyy-MM-dd HH:mm:ss.fff}Z {Scrub(message)}{Environment.NewLine}";
        lock (Gate)
        {
            try
            {
                Directory.CreateDirectory(Folder);
                Rotate();
                File.AppendAllText(FilePath, line, Encoding.UTF8);
            }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException)
            {
                // a log that cannot be written must never stop the app
            }
        }
    }

    private static void Rotate()
    {
        var current = new FileInfo(FilePath);
        if (!current.Exists || current.Length < MaxBytes) return;
        string Old(int n) => $"{FilePath}.{n}";
        File.Delete(Old(Files - 1));
        for (int n = Files - 2; n >= 1; n--)
            if (File.Exists(Old(n))) File.Move(Old(n), Old(n + 1));
        File.Move(FilePath, Old(1));
    }

    /// <summary>A message with the user's folders and Windows user name masked.</summary>
    public static string Scrub(string message)
    {
        foreach (var (folder, name) in new[]
                 {
                     (Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "%LOCALAPPDATA%"),
                     (Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData), "%APPDATA%"),
                     (Environment.GetFolderPath(Environment.SpecialFolder.UserProfile), "%USERPROFILE%"),
                 })
        {
            if (!string.IsNullOrEmpty(folder)) message = message.Replace(folder, name, StringComparison.OrdinalIgnoreCase);
        }
        string user = Environment.UserName;
        if (user.Length >= 3) message = message.Replace(user, "<user>", StringComparison.OrdinalIgnoreCase);
        return message;
    }

    /// <summary>The newest part of the log, oldest line first, at most `maxChars` characters, across the rotated
    /// files.</summary>
    public static string Tail(int maxChars)
    {
        var parts = new List<string>();
        int total = 0;
        lock (Gate)
        {
            foreach (string path in new[] { FilePath, $"{FilePath}.1", $"{FilePath}.2" })
            {
                if (total >= maxChars) break;
                string text;
                try
                {
                    if (!File.Exists(path)) continue;
                    text = File.ReadAllText(path, Encoding.UTF8);
                }
                catch (Exception e) when (e is IOException or UnauthorizedAccessException)
                {
                    continue;
                }
                if (text.Length > maxChars - total)
                {
                    text = text[^(maxChars - total)..];
                    int nl = text.IndexOf('\n');
                    if (nl >= 0) text = text[(nl + 1)..];            // start at a whole line
                }
                parts.Insert(0, text);
                total += text.Length;
            }
        }
        return string.Concat(parts);
    }

    /// <summary>The tail of the log, gzip-compressed, to send to the site.</summary>
    public static byte[] Compressed(int maxChars)
    {
        using var buffer = new MemoryStream();
        using (var gz = new GZipStream(buffer, CompressionLevel.Optimal, leaveOpen: true))
        {
            byte[] bytes = Encoding.UTF8.GetBytes(Tail(maxChars));
            gz.Write(bytes, 0, bytes.Length);
        }
        return buffer.ToArray();
    }
}
