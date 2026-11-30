namespace SekiroCompanion;

internal static class Program
{
    [STAThread]
    private static void Main()
    {
        using var single = new Mutex(true, "SekiroCompanion-single-instance", out bool first);
        if (!first) return;                    // already running: one app writes the logs
        ApplicationConfiguration.Initialize();
        Application.Run(new MainForm());
    }
}
