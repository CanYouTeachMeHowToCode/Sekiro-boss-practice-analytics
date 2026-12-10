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
        var w = new FightLogWriter(_dir, "genichiro-ashina", DateTimeOffset.UnixEpoch, "abc", ["lead\r\n"]);
        for (int i = 0; i < FightLogWriter.MinFrames; i++) w.WriteFrame([$"frame {i}\r\n"]);
        var log = w.Finish();
        Assert.NotNull(log);
        string text = Read(log!.Path);
        Assert.StartsWith(LogFormat.Header + "lead\r\nframe 0\r\n", text);
        Assert.False(File.Exists(log.Path + ".part"));
        var meta = FightLog.ReadMeta(log.MetaPath);
        Assert.Equal(log, meta);
        Assert.Equal("abc", meta!.GameSha256);
        Assert.Equal("genichiro-ashina", meta.Boss);
    }

    [Fact]
    public void ALogAnOlderAppLeftWaitingHasNoBoss()
    {
        // 0.2.x wrote no Boss; the site takes such a fight as castle Genichiro
        string meta = Path.Combine(_dir, "old.csv.gz.json");
        File.WriteAllText(meta, "{\"Path\":\"old.csv.gz\",\"ClientFightId\":\"0123456789abcdef\"," +
                                "\"StartedAt\":\"2026-11-30T10:00:00+00:00\",\"Frames\":600,\"GameSha256\":\"abc\"}");
        var log = FightLog.ReadMeta(meta);
        Assert.NotNull(log);
        Assert.Null(log!.Boss);
    }

    [Fact]
    public void ATooShortFightIsDropped()
    {
        var w = new FightLogWriter(_dir, "genichiro-ashina", DateTimeOffset.UnixEpoch, "abc", []);
        w.WriteFrame(["x\r\n"]);
        Assert.Null(w.Finish());
        Assert.Empty(Directory.GetFiles(_dir));
    }
}

public class SiteAddressTests
{
    [Theory]
    [InlineData("https://site.example", "https://site.example/")]
    [InlineData("  site.example  ", "https://site.example/")]                       // https added
    [InlineData("https://site.example/recordings?x=1#y", "https://site.example/")]  // only the origin kept
    [InlineData("https://site.example:8443", "https://site.example:8443/")]
    [InlineData("http://localhost:5173", "http://localhost:5173/")]                 // plain http on this computer
    public void TheOriginIsKept(string text, string site) => Assert.Equal(site, SiteAddress.Parse(text)!.ToString());

    [Theory]
    [InlineData("")]
    [InlineData("http://site.example")]                                              // a login never travels in clear
    [InlineData("ftp://site.example")]
    [InlineData("https://user:pass@site.example")]
    [InlineData("not a site")]
    public void AnythingElseIsRefused(string text) => Assert.Null(SiteAddress.Parse(text));

    [Fact]
    public void PagesOfTheSiteAreTold()
    {
        var site = new Uri("https://site.example/");
        Assert.True(SiteAddress.IsOn(site, "https://SITE.example/fights/3"));
        Assert.False(SiteAddress.IsOn(site, "https://site.example.evil/"));
        Assert.False(SiteAddress.IsOn(site, "http://site.example/"));
        Assert.False(SiteAddress.IsOn(site, "https://site.example:8443/"));
    }
}

public class SiteLoginTests
{
    private const string Token = "sbpa_abcdefghijklmnopqrstuvwxyz0123456789-_AB";
    private static readonly Uri Site = new("https://site.example/");

    private sealed class FakeSite(HttpStatusCodeAndBody answer) : HttpMessageHandler
    {
        public HttpRequestMessage? Asked;

        protected override Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken ct)
        {
            Asked = request;
            if (answer.Throw) throw new HttpRequestException("no network");
            return Task.FromResult(new HttpResponseMessage(answer.Code) { Content = new StringContent(answer.Body) });
        }
    }

    public sealed record HttpStatusCodeAndBody(System.Net.HttpStatusCode Code, string Body = "", bool Throw = false);

    private static async Task<(SiteLogin.TokenResult, HttpRequestMessage?)> Ask(HttpStatusCodeAndBody answer)
    {
        var fake = new FakeSite(answer);
        var result = await SiteLogin.CreateTokenAsync(Site, "abc123", new HttpClient(fake));
        return (result, fake.Asked);
    }

    [Fact]
    public async Task ALoggedInUserGetsAToken()
    {
        var (result, asked) = await Ask(new(System.Net.HttpStatusCode.Created, $"{{\"id\":\"4\",\"token\":\"{Token}\"}}"));
        Assert.Equal(Token, result.Token);
        Assert.Equal("https://site.example/api/companion/tokens", asked!.RequestUri!.ToString());
        Assert.Equal(HttpMethod.Post, asked.Method);
        Assert.Equal("session=abc123", Assert.Single(asked.Headers.GetValues("Cookie")));
    }

    [Fact]
    public async Task NoOneLoggedInIsNotAskedAgain()
    {
        var (result, _) = await Ask(new(System.Net.HttpStatusCode.Unauthorized));
        Assert.Null(result.Token);
        Assert.True(result.NotLoggedIn);
    }

    [Theory]
    [InlineData(System.Net.HttpStatusCode.BadGateway, "", false)]
    [InlineData(System.Net.HttpStatusCode.OK, "", true)]
    [InlineData(System.Net.HttpStatusCode.Created, "{\"token\":\"not a token\"}", false)]
    public async Task AnythingElseIsTriedAgainLater(System.Net.HttpStatusCode code, string body, bool fail)
    {
        var (result, _) = await Ask(new(code, body, fail));
        Assert.Null(result.Token);
        Assert.False(result.NotLoggedIn);
    }

    [Fact]
    public async Task NoCookieGoesToAPlainHttpSite()
    {
        var fake = new FakeSite(new(System.Net.HttpStatusCode.Created, $"{{\"token\":\"{Token}\"}}"));
        var result = await SiteLogin.CreateTokenAsync(new Uri("http://site.example/"), "abc123", new HttpClient(fake));
        Assert.Null(result.Token);
        Assert.Null(fake.Asked);
    }
}

public class SitePasswordTests
{
    private static readonly Uri Site = new("https://site.example/");

    private sealed class Answer(System.Net.HttpStatusCode code, bool fail = false) : HttpMessageHandler
    {
        public HttpRequestMessage? Asked;

        protected override Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken ct)
        {
            Asked = request;
            if (fail) throw new HttpRequestException("no network");
            return Task.FromResult(new HttpResponseMessage(code));
        }
    }

    [Theory]
    [InlineData(System.Net.HttpStatusCode.OK, true)]
    [InlineData(System.Net.HttpStatusCode.NotFound, true)]          // past the password: the page is the site's business
    [InlineData(System.Net.HttpStatusCode.Unauthorized, false)]
    public async Task ThePasswordIsCheckedWithTheSite(System.Net.HttpStatusCode code, bool works)
    {
        var answer = new Answer(code);
        Assert.Equal(works, await SiteLogin.SitePasswordWorksAsync(Site, "tester", "secret", new HttpClient(answer)));
        Assert.Equal("https://site.example/", answer.Asked!.RequestUri!.ToString());
        Assert.Equal("Basic", answer.Asked.Headers.Authorization!.Scheme);
        Assert.Equal("tester:secret",
            System.Text.Encoding.UTF8.GetString(Convert.FromBase64String(answer.Asked.Headers.Authorization.Parameter!)));
    }

    [Fact]
    public async Task NoAnswerCannotTell()
    {
        Assert.Null(await SiteLogin.SitePasswordWorksAsync(Site, "tester", "secret",
                                                           new HttpClient(new Answer(System.Net.HttpStatusCode.OK, fail: true))));
    }

    [Fact]
    public async Task NoPasswordGoesToAPlainHttpSite()
    {
        var answer = new Answer(System.Net.HttpStatusCode.OK);
        Assert.False(await SiteLogin.SitePasswordWorksAsync(new Uri("http://site.example/"), "tester", "secret",
                                                            new HttpClient(answer)));
        Assert.Null(answer.Asked);
    }
}

public class UploadOutcomeTests : IDisposable
{
    private readonly string _dir = Path.Combine(Path.GetTempPath(), "sekiro-upload-" + Guid.NewGuid().ToString("N"));
    private const string Token = "sbpa_abcdefghijklmnopqrstuvwxyz0123456789-_AB";

    public UploadOutcomeTests() => Directory.CreateDirectory(_dir);

    public void Dispose() => Directory.Delete(_dir, recursive: true);

    private sealed class Answer(System.Net.HttpStatusCode code, string body, string type) : HttpMessageHandler
    {
        protected override Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken ct) =>
            Task.FromResult(new HttpResponseMessage(code) { Content = new StringContent(body, System.Text.Encoding.UTF8, type) });
    }

    private async Task<SiteClient.UploadResult> Upload(System.Net.HttpStatusCode code, string body, string type = "application/json")
    {
        string path = Path.Combine(_dir, "fight.csv.gz");
        File.WriteAllBytes(path, [1, 2, 3]);
        var log = new FightLog(path, "0123456789abcdef", DateTimeOffset.UtcNow, 10, new string('0', 64));
        var client = new SiteClient(new ConnectionCode(new Uri("https://site.example/"), Token), new HttpClient(new Answer(code, body, type)));
        return await client.UploadAsync(log, log.GameSha256);
    }

    private sealed class Asked : HttpMessageHandler
    {
        public Uri? Uri;

        protected override Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken ct)
        {
            Uri = request.RequestUri;
            return Task.FromResult(new HttpResponseMessage(System.Net.HttpStatusCode.Created)
            {
                Content = new StringContent("{\"id\":\"1\",\"status\":\"queued\",\"report_path\":\"/fights/1\"}",
                                            System.Text.Encoding.UTF8, "application/json"),
            });
        }
    }

    [Theory]
    [InlineData("genichiro-ashina", "&boss=genichiro-ashina")]
    [InlineData(null, "")]
    public async Task AnUploadNamesItsBossWhenItKnowsIt(string? boss, string expected)
    {
        string path = Path.Combine(_dir, "fight.csv.gz");
        File.WriteAllBytes(path, [1, 2, 3]);
        var log = new FightLog(path, "0123456789abcdef", DateTimeOffset.UnixEpoch, 10, new string('0', 64), boss);
        var asked = new Asked();
        var client = new SiteClient(new ConnectionCode(new Uri("https://site.example/"), Token), new HttpClient(asked));
        await client.UploadAsync(log, log.GameSha256);
        string query = asked.Uri!.Query;
        Assert.Contains("client_fight_id=0123456789abcdef", query);
        Assert.Equal(expected.Length > 0, query.Contains("&boss="));
        if (expected.Length > 0) Assert.EndsWith(expected, query);
    }

    [Fact]
    public async Task ABossTheSiteDoesNotKnowYetKeepsTheFight()
    {
        var result = await Upload(System.Net.HttpStatusCode.BadRequest,
                                  "{\"detail\":{\"code\":\"unsupported_boss\",\"message\":\"x\"}}");
        Assert.NotEqual(SiteClient.UploadOutcome.Refused, result.Outcome);
    }

    [Theory]
    [InlineData("not_a_log")]
    [InlineData("unsupported_game")]
    [InlineData("too_large")]
    public async Task OnlyTheSitesOwnFinalRefusalsAreRefused(string code)
    {
        var result = await Upload(System.Net.HttpStatusCode.BadRequest, $"{{\"detail\":{{\"code\":\"{code}\",\"message\":\"x\"}}}}");
        Assert.Equal(SiteClient.UploadOutcome.Refused, result.Outcome);
        Assert.Equal(code, result.Code);
        Assert.Equal(400, result.Status);
    }

    [Fact]
    public async Task AProxysTooLargeKeepsTheFight()
    {
        // 2026-12-01: the test server's nginx answered 413 with an HTML page, and 0.2.0 deleted such logs
        var result = await Upload(System.Net.HttpStatusCode.RequestEntityTooLarge,
                                  "<html><body>413 Request Entity Too Large</body></html>", "text/html");
        Assert.Equal(SiteClient.UploadOutcome.TryLater, result.Outcome);
        Assert.Equal(413, result.Status);
        Assert.Null(result.Code);
    }

    [Theory]
    [InlineData(System.Net.HttpStatusCode.BadRequest, "app_too_old")]     // the update will send it
    [InlineData(System.Net.HttpStatusCode.BadRequest, "bad_request")]
    [InlineData(System.Net.HttpStatusCode.InternalServerError, null)]
    public async Task AnythingElseKeepsTheFight(System.Net.HttpStatusCode status, string? code)
    {
        var result = await Upload(status, code is null ? "oops" : $"{{\"detail\":{{\"code\":\"{code}\"}}}}");
        Assert.Equal(SiteClient.UploadOutcome.TryLater, result.Outcome);
        Assert.Equal((int)status, result.Status);
        Assert.Equal(code, result.Code);
    }
}

public class AppLogTests : IDisposable
{
    private readonly string _folder = Settings.Folder;
    private readonly string _dir = Path.Combine(Path.GetTempPath(), "sekiro-applog-" + Guid.NewGuid().ToString("N"));

    public AppLogTests() => Settings.Folder = _dir;

    public void Dispose()
    {
        Settings.Folder = _folder;
        if (Directory.Exists(_dir)) Directory.Delete(_dir, recursive: true);
    }

    [Fact]
    public void TheUsersFoldersAndNameAreMasked()
    {
        string local = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
        string home = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
        string scrubbed = AppLog.Scrub($"pending {Path.Combine(local, "SekiroCompanion", "pending")}, exe {Path.Combine(home, "Downloads", "app.exe")}");
        Assert.Equal($"pending {Path.Combine("%LOCALAPPDATA%", "SekiroCompanion", "pending")}, exe {Path.Combine("%USERPROFILE%", "Downloads", "app.exe")}",
                     scrubbed);
        if (Environment.UserName.Length >= 3) Assert.DoesNotContain(Environment.UserName, AppLog.Scrub($"user {Environment.UserName}"));
    }

    [Fact]
    public void TheLogRotatesAndKeepsThreeFiles()
    {
        string line = new('x', 200_000);
        for (int i = 0; i < 25; i++) AppLog.Write($"{i} {line}");
        Assert.True(File.Exists(AppLog.FilePath));
        Assert.True(File.Exists(AppLog.FilePath + ".1"));
        Assert.True(File.Exists(AppLog.FilePath + ".2"));
        Assert.False(File.Exists(AppLog.FilePath + ".3"));
        Assert.True(new FileInfo(AppLog.FilePath).Length <= AppLog.MaxBytes + 300_000);
    }

    [Fact]
    public void TheTailIsTheNewestWholeLinesInOrder()
    {
        for (int i = 0; i < 100; i++) AppLog.Write($"line {i:D3}");
        string tail = AppLog.Tail(200);
        string[] lines = tail.TrimEnd().Split('\n');
        Assert.EndsWith("line 099", lines[^1].TrimEnd('\r'));
        Assert.All(lines, l => Assert.Matches(@"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d\.\d{3}Z line \d{3}\r?$", l));
        using var gz = new GZipStream(new MemoryStream(AppLog.Compressed(200)), CompressionMode.Decompress);
        using var reader = new StreamReader(gz);
        Assert.Equal(tail, reader.ReadToEnd());
    }
}

public class BossesTests
{
    [Fact]
    public void CastleGenichiroIsRecordedAndTheOtherGenichirosAreRecognised()
    {
        var castle = Bosses.CastleGenichiro;
        Assert.Equal("genichiro-ashina", castle.Slug);
        Assert.Equal(new HashSet<int> { 1110800, 1110801 }, castle.Entities.ToHashSet());
        Assert.Equal(1110800, castle.Attempt);
        Assert.Same(castle, Bosses.Of(1110801));
        Assert.Null(Bosses.Of(1110890));
        Assert.True(Bosses.IsUnsupported(1110890));
        Assert.False(Bosses.IsUnsupported(1110800));
        Assert.Subset(Bosses.Watched.ToHashSet(), new HashSet<int> { 1110800, 1110801, 1110890, 1110891, 1120800, 1100727 });
        Assert.Null(Bosses.UnsupportedOf(1120830));            // the Way of Tomoe is recorded since 0.4.0
    }

    [Fact]
    public void OwlFatherIsRecordedWithHisBirdAndTheOtherOwlsAreRecognised()
    {
        var owl = Bosses.OwlFather;
        Assert.Equal("owl-father", owl.Slug);
        Assert.Equal(new HashSet<int> { 1000900, 1000901 }, owl.Entities.ToHashSet());
        Assert.Equal(1000900, owl.Attempt);
        Assert.Same(owl, Bosses.Of(1000901));                 // the bird belongs to his fight
        foreach (int other in new[] { 1000990, 1000991, 1110850 })      // Inner Father, his bird, the Great Shinobi Owl
        {
            Assert.Null(Bosses.Of(other));
            Assert.Same(owl, Bosses.UnsupportedOf(other));
        }
        Assert.Null(Bosses.UnsupportedOf(1000900));
        Assert.Same(Bosses.CastleGenichiro, Bosses.UnsupportedOf(1110890));
    }

    [Fact]
    public void TomoeAndIsshinAreRecordedApartAndTheOtherIsshinsAreRecognised()
    {
        var tomoe = Bosses.WayOfTomoe;
        var isshin = Bosses.SwordSaintIsshin;
        Assert.Equal(("genichiro-way-of-tomoe", 1120830), (tomoe.Slug, tomoe.Attempt));
        Assert.Equal(("isshin-sword-saint", 1120860), (isshin.Slug, isshin.Attempt));
        Assert.Same(tomoe, Bosses.Of(1120830));
        Assert.Same(isshin, Bosses.Of(1120860));
        foreach (int other in new[] { 1120890, 1110920 })      // Inner Isshin, the Shura ending's Isshin
        {
            Assert.Null(Bosses.Of(other));
            Assert.Same(isshin, Bosses.UnsupportedOf(other));
        }
    }

    [Fact]
    public void IsshinEndsTomoesFightWhenHeAppearsAndNothingElseTakesOver()
    {
        Assert.Same(Bosses.SwordSaintIsshin, Bosses.TakingOver(Bosses.WayOfTomoe, [1120830, 1120860]));
        Assert.Null(Bosses.TakingOver(Bosses.WayOfTomoe, [1120830]));             // Tomoe alone: his fight goes on
        Assert.Null(Bosses.TakingOver(Bosses.SwordSaintIsshin, [1120860, 1120830]));   // Tomoe never ends Isshin's
        Assert.Null(Bosses.TakingOver(Bosses.CastleGenichiro, [1110800, 1120860]));
        Assert.Single(Bosses.All, b => b.Follows is not null);
    }

    [Fact]
    public void AFightStartsWithTheFirstLoadedBossLeavingOutTheCharactersHandedOver()
    {
        var tomoe = new Tracked(0x10, 1120830, null, null);
        var isshin = new Tracked(0x20, 1120860, null, null);
        Assert.Same(Bosses.WayOfTomoe, Bosses.Starting([tomoe, isshin], new HashSet<ulong>()));
        Assert.Same(Bosses.SwordSaintIsshin, Bosses.Starting([tomoe, isshin], new HashSet<ulong> { 0x10 }));
        Assert.Null(Bosses.Starting([tomoe], new HashSet<ulong> { 0x10 }));        // after Isshin's fight: no Tomoe fight
        Assert.Null(Bosses.Starting([new Tracked(0x30, 1120890, null, null)], new HashSet<ulong>()));   // Inner Isshin
    }

    [Fact]
    public void NoEntityBelongsToTwoBosses()
    {
        var all = Bosses.All.SelectMany(b => b.Entities.Concat(b.Unsupported)).ToList();
        Assert.Equal(all.Count, all.Distinct().Count());
        Assert.All(Bosses.All, b => Assert.Contains(b.Attempt, b.Entities));
    }
}

