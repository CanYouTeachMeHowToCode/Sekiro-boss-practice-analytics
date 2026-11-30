using System.IO.Compression;
using SekiroCompanion.Core;

namespace SekiroCompanion.Tests;

public class GameCheckTests
{
    private const string Game106 = "637ACA527538C0EC6E1F136C8ED66046E95DFBDBB1F51926E134D9916398B856";
    private const string DebugMenu = "6bc7cc38647fb9a4297ea7e6f91b57e6be8e44183adf30d66c6d406e0e59d8f9";
    private const string ModEngine = "6eeedbdaf656495922268d458e106ed9e646c350fbc57724a42cebc0c3385505";
    private static readonly (string, string)[] Base = [("sekiro.exe", @"D:\Games\Sekiro\sekiro.exe"),
                                                       ("KERNEL32.DLL", @"C:\Windows\System32\KERNEL32.DLL")];

    private static GameChecks.Verdict Check(string exe, params (string, string, string?)[] extra) =>
        GameChecks.Check(exe, Base.Concat(extra.Select(e => (e.Item1, e.Item2))),
                         path => extra.FirstOrDefault(e => e.Item2 == path).Item3);

    [Fact]
    public void VanillaOneOhSixIsSupported() => Assert.Equal(GameChecks.Verdict.Supported, Check(Game106));

    [Fact]
    public void AnotherVersionIsNot() => Assert.Equal(GameChecks.Verdict.UnsupportedVersion, Check(new string('0', 64)));

    [Fact]
    public void TheDebugMenuIsAllowed() =>
        Assert.Equal(GameChecks.Verdict.Supported, Check(Game106, ("dinput8.dll", @"D:\Games\Sekiro\dinput8.dll", DebugMenu)));

    [Fact]
    public void ModEngineIsNot() =>
        Assert.Equal(GameChecks.Verdict.ModEngine, Check(Game106, ("dinput8.dll", @"D:\Games\Sekiro\dinput8.dll", ModEngine)));

    [Fact]
    public void AnUnknownDinput8IsNot() =>
        Assert.Equal(GameChecks.Verdict.UnknownMod, Check(Game106, ("DINPUT8.dll", @"D:\Games\Sekiro\dinput8.dll", new string('1', 64))));

    [Fact]
    public void WindowsOwnDinput8IsFine() =>
        Assert.Equal(GameChecks.Verdict.Supported,
                     Check(Game106, ("dinput8.dll", Path.Combine(Environment.SystemDirectory, "dinput8.dll"), null)));
}

public class ConnectionCodeTests
{
    private const string Token = "sbpa_abcdefghijklmnopqrstuvwxyz0123456789-_AB";

    [Fact]
    public void AnHttpsSiteAndATokenAreRead()
    {
        var code = ConnectionCode.Parse($"  https://site.example#{Token}\n");
        Assert.NotNull(code);
        Assert.Equal("https://site.example/", code!.Site.ToString());
        Assert.Equal(Token, code.Token);
    }

    [Fact]
    public void PlainHttpOnlyForThisComputer()
    {
        Assert.NotNull(ConnectionCode.Parse($"http://localhost:8080#{Token}"));
        Assert.Null(ConnectionCode.Parse($"http://site.example#{Token}"));
    }

    [Theory]
    [InlineData("")]
    [InlineData("https://site.example")]
    [InlineData("https://site.example#short")]
    [InlineData("https://site.example#sbpa_has spaces in it 0123456789")]
    [InlineData("https://site.example/account#sbpa_abcdefghijklmnopqrstuvwxyz")]
    [InlineData("ftp://site.example#sbpa_abcdefghijklmnopqrstuvwxyz")]
    [InlineData("#sbpa_abcdefghijklmnopqrstuvwxyz")]
    public void AnythingElseIsRefused(string text) => Assert.Null(ConnectionCode.Parse(text));

    [Fact]
    public void VersionsCompareByNumber()
    {
        Assert.True(AppVersion.Older("0.1.0", "0.2.0"));
        Assert.True(AppVersion.Older("0.9.0", "0.10.0"));
        Assert.False(AppVersion.Older("0.1.0", "0.1.0"));
    }
}

public class LogWriterTests : IDisposable
{
    private readonly string _dir = Directory.CreateTempSubdirectory("sekiro-companion-test-").FullName;

    public void Dispose() => Directory.Delete(_dir, recursive: true);

    private static string Read(string gz)
    {
        using var s = new GZipStream(File.OpenRead(gz), CompressionMode.Decompress);
        return new StreamReader(s).ReadToEnd();
    }

    [Fact]
    public void AFightIsWrittenWithItsLeadInAndKeptForUpload()
    {
        var w = new FightLogWriter(_dir, DateTimeOffset.UnixEpoch, "abc", ["lead\r\n"]);
        for (int i = 0; i < FightLogWriter.MinFrames; i++) w.WriteFrame([$"frame {i}\r\n"]);
        var log = w.Finish();
        Assert.NotNull(log);
        string text = Read(log!.Path);
        Assert.StartsWith(LogFormat.Header + "lead\r\nframe 0\r\n", text);
        Assert.False(File.Exists(log.Path + ".part"));
        var meta = FightLog.ReadMeta(log.MetaPath);
        Assert.Equal(log, meta);
        Assert.Equal("abc", meta!.GameSha256);
    }

    [Fact]
    public void ATooShortFightIsDropped()
    {
        var w = new FightLogWriter(_dir, DateTimeOffset.UnixEpoch, "abc", []);
        w.WriteFrame(["x\r\n"]);
        Assert.Null(w.Finish());
        Assert.Empty(Directory.GetFiles(_dir));
    }
}
