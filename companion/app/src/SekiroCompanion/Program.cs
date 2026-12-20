using System.Security.Cryptography;
using System.Text;
using SekiroCompanion.Core;

namespace SekiroCompanion;

internal static class Program
{
    [STAThread]
    private static void Main(string[] args)
    {
        // --data <folder>: keep the settings, the waiting logs and the window's browser data in another folder, to try a
        // first run without touching the real ones (companion/app/README.md); that folder gets its own instance lock
        string lockName = "SekiroCompanion-single-instance";
        int data = Array.IndexOf(args, "--data");
        if (data >= 0 && data + 1 < args.Length)
        {
            Settings.Folder = Path.GetFullPath(args[data + 1]);
            lockName += "-" + Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(Settings.Folder)))[..12];
        }
        using var single = new Mutex(true, lockName, out bool first);
        if (!first) return;                    // already running: one app writes the logs
        ApplicationConfiguration.Initialize();
        Application.Run(new MainForm());
    }
}
