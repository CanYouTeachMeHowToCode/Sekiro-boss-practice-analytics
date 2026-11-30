using System.Globalization;

namespace SekiroCompanion;

/// <summary>The window's text in English and Chinese: Windows's language at first, then the one the user picks.</summary>
internal static class Strings
{
    public static bool Chinese { get; set; } = CultureInfo.CurrentUICulture.TwoLetterISOLanguageName == "zh";

    /// <summary>The button that switches to the other language, named in that language.</summary>
    public static string OtherLanguage => Chinese ? "English" : "中文";

    private static string T(string en, string zh) => Chinese ? zh : en;

    public static string Title => T("Sekiro Practice Companion", "只狼练习助手");
    public static string Intro => T(
        "Keep this window open while you fight Genichiro at Ashina Castle. It reads the game's memory (read-only) and sends each fight to the site for your report. Sekiro 1.06 without mods only.",
        "打天守阁弦一郎时开着这个窗口。它只读游戏内存，每打完一场把这一场传到网站，生成你的报告。只支持没装 mod 的只狼 1.06。");

    public static string GameLabel => T("Game", "游戏");
    public static string RecordingLabel => T("Recording", "记录");
    public static string UploadLabel => T("Upload", "上传");
    public static string SiteLabel => T("Site", "网站");

    public static string GameNotRunning => T("not running", "没有运行");
    public static string GameSupported => T("Sekiro 1.06 found", "已找到只狼 1.06");
    public static string GameUnsupportedVersion => T("this version of Sekiro is not supported (1.06 only)", "不支持这个版本的只狼（只支持 1.06）");
    public static string GameModEngine => T("Mod Engine is loaded: mods are not supported", "检测到 Mod Engine：不支持 mod");
    public static string GameUnknownMod => T("an unknown dinput8.dll is loaded: mods are not supported", "检测到不认识的 dinput8.dll：不支持 mod");

    public static string Waiting => T("waiting for castle Genichiro", "等弦一郎（天守阁）出现");
    public static string Recording => T("recording this fight", "正在记录这一场");
    public static string UnsupportedFight => T("this Genichiro is not supported (castle Genichiro only)", "这个弦一郎不支持（只支持天守阁弦一郎）");
    public static string NotRecording => T("—", "—");

    public static string Uploaded(int n) => T($"all fights sent ({n} this session)", $"都已上传（这次打开后 {n} 场）");
    public static string WaitingUploads(int n) => T($"{n} fight(s) waiting to be sent", $"{n} 场等待上传");
    public static string NotConnectedUploads(int n) => T($"{n} fight(s) kept until you connect", $"{n} 场先存在本机，连接后上传");
    public static string Unauthorized => T("the connection was revoked: connect again", "连接已失效：请重新连接");
    public static string Refused(string code) => T($"the site refused a fight ({code})", $"网站拒收了一场（{code}）");

    public static string Connected(string host) => T($"connected to {host}", $"已连接 {host}");
    public static string NotConnected => T("not connected", "没有连接");
    public static string Connect => T("Connect", "连接");
    public static string Disconnect => T("Disconnect", "断开");
    public static string CodePrompt => T("Connection code from the site's Companion App page:", "网站「辅助程序」页上的连接码：");
    public static string BadCode => T("That is not a connection code. Copy it again from the site's Companion App page.", "这不是连接码。请从网站「辅助程序」页重新复制。");
    public static string SiteUnreachable => T("Could not reach the site. Check the code and your connection.", "连不上网站。请检查连接码和网络。");
    public static string TooOld(string min) => T($"This app is too old; the site needs version {min} or newer. Download the new one from the site.", $"这个版本太旧了，网站需要 {min} 或更新的版本。请到网站下载新版。");

    public static string Recent => T("Recent fights (double-click for the report):", "最近的战斗（双击看报告）：");
}
