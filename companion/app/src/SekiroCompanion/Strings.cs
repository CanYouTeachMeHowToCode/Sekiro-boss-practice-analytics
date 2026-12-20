using System.Globalization;

namespace SekiroCompanion;

/// <summary>The window's text in English and Chinese: Windows's language at first, then the one the user picks. The
/// site's pages inside the window have their own language switch.</summary>
internal static class Strings
{
    public static bool Chinese { get; set; } = CultureInfo.CurrentUICulture.TwoLetterISOLanguageName == "zh";

    /// <summary>The button that switches to the other language, named in that language.</summary>
    public static string OtherLanguage => Chinese ? "English" : "中文";

    private static string T(string en, string zh) => Chinese ? zh : en;

    /// <summary>Dates in the window's language, not Windows's.</summary>
    public static CultureInfo Culture => CultureInfo.GetCultureInfo(Chinese ? "zh-CN" : "en-US");

    public static string Title => T("Sekiro Practice Companion", "只狼练习助手");

    /// <summary>"Game: found", one item of the status bar.</summary>
    public static string Field(string label, string value) => T($"{label}: {value}", $"{label}：{value}");

    public static string GameLabel => T("Game", "游戏");
    public static string RecordingLabel => T("Recording", "记录");
    public static string UploadLabel => T("Upload", "上传");
    public static string ConnectionLabel => T("Account", "账号");

    public static string GameNotRunning => T("not running (connects when you start it)", "没有运行（打开游戏后自动连接）");
    public static string GameSupported => T("connected to Sekiro 1.06", "已连接只狼 1.06");
    public static string GameUnsupportedVersion => T("this version of Sekiro is not supported (1.06 only)", "不支持这个版本的只狼（只支持 1.06）");
    public static string GameModEngine => T("Mod Engine is loaded: mods are not supported", "检测到 Mod Engine：不支持 mod");
    public static string GameUnknownMod => T("an unknown dinput8.dll is loaded: mods are not supported", "检测到不认识的 dinput8.dll：不支持 mod");

    /// <summary>A boss the app records, by its slug (Bosses).</summary>
    public static string BossName(string slug) => slug switch
    {
        "genichiro-ashina" => T("castle Genichiro", "天守阁弦一郎"),
        "owl-father" => T("Owl (Father)", "义父"),
        "genichiro-way-of-tomoe" => T("Genichiro, Way of Tomoe", "巴流弦一郎"),
        "isshin-sword-saint" => T("Isshin, the Sword Saint", "剑圣一心"),
        _ => slug,
    };

    public static string Waiting => T("waiting for castle Genichiro, Owl (Father), Genichiro (Way of Tomoe) or Isshin (the Sword Saint)",
                                      "等天守阁弦一郎、义父、巴流弦一郎或剑圣一心出现");
    public static string Recording(string boss) => T($"recording this fight ({BossName(boss)})", $"正在记录这一场（{BossName(boss)}）");
    public static string UnsupportedFight(string boss) => boss switch
    {
        "owl-father" => T("this Owl is not supported (Owl (Father) at Hirata Estate only)",
                          "这个枭不支持（只支持平田宅邸的义父）"),
        "isshin-sword-saint" => T("this Isshin is not supported (Isshin, the Sword Saint only)",
                                  "这个一心不支持（只支持剑圣一心）"),
        _ => T("this Genichiro is not supported (castle Genichiro and Genichiro, Way of Tomoe only)",
               "这个弦一郎不支持（只支持天守阁弦一郎和巴流弦一郎）"),
    };
    public static string NotRecording => T("—", "—");

    public static string Uploaded(int n) => T($"all fights sent ({n} this session)", $"都已上传（这次打开后 {n} 场）");
    public static string WaitingUploads(int n) => T($"{n} fight(s) waiting to be sent", $"{n} 场等待上传");
    public static string Sending(int n) => T($"sending ({n} fight(s) waiting)…", $"正在上传（{n} 场等待）…");
    public static string UploadFailed(int n, string time, string reason) => T(
        $"{n} fight(s) waiting · {time} failed: {reason}; trying again within a minute",
        $"{n} 场等待上传 · {time} 上传失败：{reason}，1 分钟内重试");
    public static string FailReason(int? status, string? code) => status switch
    {
        null => T("could not reach the site", "连不上网站"),
        _ when code == "app_too_old" => T("this app is too old: download the new one", "程序太旧，请下载新版"),
        413 => T("the server refused it as too large (413)", "服务器以太大为由拒收（413）"),
        >= 500 => T($"server error ({status})", $"服务器出错（{status}）"),
        _ => T($"the server refused it ({status}{(code is null ? "" : $" {code}")})", $"服务器拒收（{status}{(code is null ? "" : $" {code}")}）"),
    };
    public static string NotConnectedUploads(int n) => T($"{n} fight(s) kept until you log in", $"{n} 场先存在本机，登录后上传");
    public static string Unauthorized => T("the connection was revoked", "连接已被撤销");
    public static string Refused(string code) => T($"the site refused a fight ({code})", $"网站拒收了一场（{code}）");

    public static string Connected(string host) => T($"connected ({host})", $"已连接（{host}）");
    public static string LogInToConnect => T("log in below to connect", "在下面登录网站后自动连接");
    public static string NoSite => T("no site yet", "还没有填网址");
    public static string Reconnect => T("Connect again", "重新连接");
    public static string LatestReport(string time) => T($"Latest report ({time})", $"最新报告（{time}）");

    public static string NavRecordings => T("My Fights", "我的战斗");
    public static string NavSummary => T("Summary", "战斗汇总");
    public static string NavUpload => T("Upload a Recording", "上传录像");
    public static string NavMoveset => T("Moveset", "招式表");
    public static string NavBack => T("Back", "后退");
    public static string NavReload => T("Reload", "刷新");
    public static string NavBrowser => T("Open in Browser", "用浏览器打开");
    public static string NavMore => T("More ▾", "更多 ▾");
    public static string SendLog => T("Send the Log to the Administrator", "把日志发给管理员");
    public static string OpenLogFolder => T("Open the Log Folder", "打开日志文件夹");
    public static string SendLogConfirm => T(
        "Send this app's log to the private test's administrator? It says what the app did (the game it found, fights, uploads) and holds no password, token or Windows user name.",
        "把辅助程序的日志发给内测管理员吗？日志里是程序做了什么（找到的游戏、每场战斗、每次上传），没有密码、令牌和 Windows 用户名。");
    public static string SendLogNeedsConnection => T(
        "Log in on the site in this window first: the log is sent with that connection. You can also open the log folder and send the files yourself.",
        "请先在这个窗口里登录网站，日志要通过这个连接发送。你也可以打开日志文件夹，自己把文件发过去。");
    public static string LogSent(string id) => T($"The log was sent (#{id}). You can tell the administrator this number.", $"日志已发送（编号 {id}）。可以把这个编号告诉管理员。");
    public static string LogNotSent(int? status) => T(
        $"The log could not be sent ({(status is null ? "no answer from the site" : $"HTTP {status}")}). You can open the log folder and send the files yourself.",
        $"日志没有发出去（{(status is null ? "连不上网站" : $"HTTP {status}")}）。你可以打开日志文件夹，自己把文件发过去。");
    public static string NavChangeSite => T("Change Site", "更换网址");

    public static string SitePrompt => T(
        "Enter the private test's address from your invitation (it starts with https://). The site then opens in this window: log in there, and the app connects by itself.",
        "输入邀请里给你的内测网址（以 https:// 开头）。网站会在这个窗口里打开：在里面登录，程序就自动连上了。");
    public static string SiteOpen => T("Open", "打开");
    public static string BadSite => T("That is not a site address: it should look like https://example.com", "这不是网址：应该像 https://example.com 这样");

    public static string PasswordTitle => T("Shared password", "共享密码");
    public static string PasswordPrompt(string host) => T(
        $"{host} asks for the private test's shared password (sent to you with the invitation).",
        $"{host} 需要内测的共享密码（和邀请一起发给你的）。");
    public static string UserLabel => T("User name", "用户名");
    public static string PasswordLabel => T("Password", "密码");
    public static string RememberPassword => T("Remember it (kept encrypted on this computer)", "记住（加密保存在这台电脑上）");
    public static string Ok => T("OK", "确定");
    public static string PasswordWrong => T("That password did not work. Check it and try again.", "密码不对，请检查后再输一次。");
    public static string KeptPasswordWrong => T("The remembered password no longer works.", "记住的密码已经不对了。");
    public static string PasswordNeeded => T("This site needs the private test's shared password.", "这个网站需要内测的共享密码。");
    public static string PasswordAgain => T("Enter the password", "输入密码");
    public static string Cancel => T("Cancel", "取消");

    public static string WebViewMissing => T(
        "This computer lacks the Microsoft Edge WebView2 Runtime, which shows the site in this window. Choose OK to open Microsoft's download page; install it, then open the app again.",
        "这台电脑缺少 Microsoft Edge WebView2 运行库，窗口里显示网站要用它。点“确定”打开微软的下载页，装好后重新打开程序。");
    public static string TooOld(string min) => T($"This app is too old; the site needs version {min} or newer. Download the new one from the site.", $"这个版本太旧了，网站需要 {min} 或更新的版本。请到网站下载新版。");
}
