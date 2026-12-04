using System.Diagnostics;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;
using SekiroCompanion.Core;

namespace SekiroCompanion;

/// <summary>The app's one window (0.2.0; tester feedback, 2026-11-30: one app for everything). The app's own status on
/// top (game, recording, uploads, account), a row of shortcuts, and the site itself below in Microsoft Edge WebView2,
/// where the user logs in, reads the reports and the summary, and uploads recordings. Logging in there connects the app:
/// it asks the site for a connection token with that login (SiteLogin), so no code is copied. The recording and the
/// uploads run in the background as before (Recorder, UploadQueue).</summary>
internal sealed class MainForm : Form
{
    // the site's style B colours (frontend/src/index.css), so the window and the page look like one thing
    private static readonly Color Bg = ColorTranslator.FromHtml("#0f1218");
    private static readonly Color Surface = ColorTranslator.FromHtml("#161b24");
    private static readonly Color Border = ColorTranslator.FromHtml("#2a3140");
    private static readonly Color Ink = ColorTranslator.FromHtml("#e8e3d6");
    private static readonly Color Gold = ColorTranslator.FromHtml("#d8b86e");
    private static readonly Color Failed = ColorTranslator.FromHtml("#ee7a63");
    private static readonly Color Good = ColorTranslator.FromHtml("#6fbf8e");
    private static readonly Color Off = ColorTranslator.FromHtml("#6b7385");

    /// <summary>How much of the log "Send the log" sends (the newest part): about 2 MB of text, a few hundred KB
    /// compressed, under the site's limit.</summary>
    private const int LogCharsToSend = 2_000_000;

    /// <summary>The smallest window, at 100% scaling: it fits a 1280×720 screen, and below it the site's pages (860 px
    /// wide) and the two bars no longer fit. The largest a new window opens at is Largest; the user may make it bigger.</summary>
    private static readonly Size Smallest = new(960, 640), Largest = new(1440, 960);

    private const string FirstPage = "/recordings";
    // the moves only, not the boss page with its hand-recorded attempts (owner, 2026-11-30); of the boss last recorded
    // since the app started (castle Genichiro before any)
    private static string MovesetPage(string boss) => $"/bosses/{boss}/moves";
    private string _lastBoss = Bosses.CastleGenichiro.Slug;

    private readonly Settings _settings = Settings.Load();
    private readonly Recorder _recorder = new();
    private readonly UploadQueue _uploads;
    private readonly WebView2 _web = new() { Dock = DockStyle.Fill };
    private readonly Label _game = new(), _recording = new(), _upload = new(), _account = new();
    // a coloured dot before each status: green fine, gold busy or waiting, red a problem, grey off
    private readonly Label _gameDot = Dot(), _uploadDot = Dot(), _accountDot = Dot();
    private readonly ContextMenuStrip _moreMenu = new();
    private readonly ToolStripMenuItem _browserItem = new(), _changeSiteItem = new(), _sendLogItem = new(), _logFolderItem = new();
    private readonly FlowLayoutPanel _status = new();
    private readonly LinkLabel _latest = new();
    private readonly Button _reconnect = new(), _language = new();
    private readonly Button _recordings = new(), _summary = new(), _uploadVideo = new(), _moveset = new(),
                            _back = new(), _reload = new(), _more = new();
    private readonly Panel _content = new() { Dock = DockStyle.Fill };
    private readonly TableLayoutPanel _sitePanel = new();
    private readonly Label _sitePrompt = new(), _siteError = new();
    private readonly TextBox _siteBox = new();
    private readonly Button _siteOpen = new();
    private readonly System.Windows.Forms.Timer _connectTimer = new() { Interval = 5000 };
    private int _sent;
    private UploadQueue.State _uploadState = new(0, false, null);
    private bool _webReady, _connecting;
    private string? _refusedSession;              // a login cookie the site said no to: not sent again

    public MainForm()
    {
        _uploads = new UploadQueue(_settings);
        if (_settings.Language is "en" or "zh") Strings.Chinese = _settings.Language == "zh";
        // The sizes are worked out here for the screen's scaling; WinForms must not scale them again for the font (it
        // grew the smallest window 1.6 times for Microsoft YaHei UI).
        AutoScaleMode = AutoScaleMode.None;
        Font = new Font("Microsoft YaHei UI", 9f);
        BackColor = Bg;
        ForeColor = Ink;
        float scale = DeviceDpi / 96f;
        var area = Screen.FromPoint(Cursor.Position).WorkingArea;
        MinimumSize = new Size(Math.Min((int)(Smallest.Width * scale), area.Width),
                               Math.Min((int)(Smallest.Height * scale), area.Height));
        Size = new Size(Math.Clamp(area.Width * 9 / 10, MinimumSize.Width, Math.Max(MinimumSize.Width, (int)(Largest.Width * scale))),
                        Math.Clamp(area.Height * 9 / 10, MinimumSize.Height, Math.Max(MinimumSize.Height, (int)(Largest.Height * scale))));
        StartPosition = FormStartPosition.CenterScreen;
        _web.DefaultBackgroundColor = Bg;                   // no white flash before the first page

        var root = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 1, RowCount = 3, Margin = Padding.Empty };
        root.RowStyles.Add(new RowStyle(SizeType.AutoSize));
        root.RowStyles.Add(new RowStyle(SizeType.AutoSize));
        root.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
        root.Controls.Add(StatusBar(), 0, 0);
        root.Controls.Add(NavBar(), 0, 1);
        root.Controls.Add(_content, 0, 2);
        Controls.Add(root);
        BuildSitePanel();
        _content.Controls.Add(_web);
        _content.Controls.Add(_sitePanel);

        _language.Click += (_, _) =>
        {
            Strings.Chinese = !Strings.Chinese;
            _settings.Language = Strings.Chinese ? "zh" : "en";
            _settings.Save();
            ApplyTexts();
        };
        _recordings.Click += (_, _) => Go(FirstPage);
        _summary.Click += (_, _) => Go("/fights/summary");
        _uploadVideo.Click += (_, _) => Go("/recordings/upload");
        _moveset.Click += (_, _) => Go(MovesetPage(_lastBoss));
        _back.Click += (_, _) => { if (_webReady && _web.CanGoBack) _web.GoBack(); };
        _reload.Click += (_, _) => { if (_webReady) _web.Reload(); };
        _more.Click += (_, _) => _moreMenu.Show(_more, new Point(0, _more.Height));
        _browserItem.Click += (_, _) => { if (_webReady) OpenOutside(_web.Source.ToString()); };
        _changeSiteItem.Click += (_, _) => ShowSitePrompt();
        _sendLogItem.Click += async (_, _) => await SendLogAsync();
        _logFolderItem.Click += (_, _) => OpenLogFolder();
        _moreMenu.Items.AddRange([_browserItem, _changeSiteItem, new ToolStripSeparator(), _sendLogItem, _logFolderItem]);
        _latest.LinkClicked += (_, _) => { if (_latest.Tag is string url) OpenInside(url); };
        _reconnect.Click += (_, _) =>
        {
            AppLog.Write("the user asked to connect again");
            _settings.ForgetToken();
            _refusedSession = null;
            ShowAccount();
            _ = TryConnectAsync();
        };
        _connectTimer.Tick += (_, _) => _ = TryConnectAsync();

        _recorder.Changed += s => UI(() => ShowRecorder(s));
        _recorder.FightFinished += _ => _uploads.Wake();
        _uploads.Changed += s => UI(() => { _uploadState = s; ShowUploads(); ShowAccount(); });
        _uploads.Uploaded += _ => UI(() => { _sent++; ShowLatest(); ShowUploads(); RefreshFightPages(); });
        FormClosing += (_, _) =>
        {
            AppLog.Write("app closed");
            _connectTimer.Stop();
            _recorder.Dispose();
            _uploads.Dispose();
        };
        Shown += async (_, _) => await InitBrowserAsync();

        ApplyTexts();
        ShowLatest();
        AppLog.Write($"app {AppVersion.Current} started; Windows {Environment.OSVersion.Version}; " +
                     $"language {(Strings.Chinese ? "zh" : "en")}; site {CurrentSite?.Host ?? "none"}; " +
                     $"connected {(_settings.Connection is null ? "no" : "yes")}; {UploadQueue.Waiting().Count} fight(s) waiting");
        _recorder.Start();
        _uploads.Start();
    }

    private static Label Dot() => new() { Text = "●", AutoSize = true, Margin = new Padding(0, 7, 4, 7), ForeColor = Off };

    private Uri? CurrentSite => _settings.Site is string s ? SiteAddress.Parse(s) : null;

    // ------------------------------------------------------------------------------------------------- the layout

    private Control StatusBar()
    {
        var bar = new TableLayoutPanel
        {
            Dock = DockStyle.Fill, ColumnCount = 2, AutoSize = true, BackColor = Surface,
            Padding = new Padding(12, 6, 12, 6), Margin = Padding.Empty,
        };
        bar.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));
        bar.ColumnStyles.Add(new ColumnStyle(SizeType.AutoSize));
        // The items wrap when the window is narrow. A wrapping FlowLayoutPanel that sizes itself measures as if it had no
        // width (one item a line), so its height is set from its real width instead (FitStatus).
        var items = _status;
        items.Dock = DockStyle.Fill;
        items.WrapContents = true;
        items.Margin = Padding.Empty;
        bar.Resize += (_, _) => FitStatus();
        foreach (var (dot, label) in new (Label?, Label)[] { (_gameDot, _game), (null, _recording), (_uploadDot, _upload), (_accountDot, _account) })
        {
            if (dot is not null) items.Controls.Add(dot);
            label.AutoSize = true;
            label.Margin = new Padding(0, 7, 24, 7);
            items.Controls.Add(label);
        }
        _latest.AutoSize = true;
        _latest.Margin = new Padding(0, 7, 12, 7);
        _latest.LinkColor = Gold;
        _latest.ActiveLinkColor = Ink;
        _latest.VisitedLinkColor = Gold;
        _latest.Visible = false;
        items.Controls.Add(_latest);
        Style(_reconnect);
        _reconnect.Visible = false;
        items.Controls.Add(_reconnect);
        bar.Controls.Add(items, 0, 0);
        Style(_language);
        _language.Anchor = AnchorStyles.Top | AnchorStyles.Right;
        bar.Controls.Add(_language, 1, 0);
        return bar;
    }

    private Control NavBar()
    {
        var bar = new TableLayoutPanel
        {
            Dock = DockStyle.Fill, ColumnCount = 2, AutoSize = true, Padding = new Padding(12, 8, 12, 8), Margin = Padding.Empty,
        };
        bar.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));
        bar.ColumnStyles.Add(new ColumnStyle(SizeType.AutoSize));
        bar.Controls.Add(Row(_recordings, _summary, _uploadVideo, _moveset), 0, 0);
        bar.Controls.Add(Row(_back, _reload, _more), 1, 0);
        return bar;
    }

    private static FlowLayoutPanel Row(params Button[] buttons)
    {
        var row = new FlowLayoutPanel { AutoSize = true, WrapContents = false, Margin = Padding.Empty, Dock = DockStyle.Fill };
        foreach (var b in buttons)
        {
            Style(b);
            row.Controls.Add(b);
        }
        return row;
    }

    private static void Style(Button b)
    {
        b.AutoSize = true;
        b.FlatStyle = FlatStyle.Flat;
        b.BackColor = Surface;
        b.ForeColor = Ink;
        b.UseVisualStyleBackColor = false;
        b.FlatAppearance.BorderColor = Border;
        b.FlatAppearance.MouseOverBackColor = Border;
        b.Margin = new Padding(0, 0, 6, 0);
        b.Padding = new Padding(6, 2, 6, 2);
    }

    /// <summary>The first run (or Change CurrentSite): the address from the invitation, in the middle of the window.</summary>
    private void BuildSitePanel()
    {
        _sitePanel.Dock = DockStyle.Fill;
        _sitePanel.ColumnCount = 3;
        _sitePanel.RowCount = 3;
        _sitePanel.Visible = false;
        _sitePanel.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 50));
        _sitePanel.ColumnStyles.Add(new ColumnStyle(SizeType.AutoSize));
        _sitePanel.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 50));
        _sitePanel.RowStyles.Add(new RowStyle(SizeType.Percent, 35));
        _sitePanel.RowStyles.Add(new RowStyle(SizeType.AutoSize));
        _sitePanel.RowStyles.Add(new RowStyle(SizeType.Percent, 65));

        var box = new TableLayoutPanel { AutoSize = true, ColumnCount = 2 };
        _sitePrompt.AutoSize = true;
        _sitePrompt.MaximumSize = new Size(520, 0);
        _sitePrompt.Margin = new Padding(0, 0, 0, 10);
        box.Controls.Add(_sitePrompt, 0, 0);
        box.SetColumnSpan(_sitePrompt, 2);
        _siteBox.Width = 420;
        _siteBox.PlaceholderText = "https://…";
        _siteBox.BackColor = Surface;
        _siteBox.ForeColor = Ink;
        _siteBox.BorderStyle = BorderStyle.FixedSingle;
        box.Controls.Add(_siteBox, 0, 1);
        Style(_siteOpen);
        _siteOpen.Margin = new Padding(8, 0, 0, 0);
        box.Controls.Add(_siteOpen, 1, 1);
        _siteError.AutoSize = true;
        _siteError.ForeColor = Failed;
        _siteError.MaximumSize = new Size(520, 0);
        _siteError.Margin = new Padding(0, 8, 0, 0);
        box.Controls.Add(_siteError, 0, 2);
        box.SetColumnSpan(_siteError, 2);
        _sitePanel.Controls.Add(box, 1, 1);

        _siteOpen.Click += (_, _) => OpenTypedSite();
        _siteBox.KeyDown += (_, e) =>
        {
            if (e.KeyCode != Keys.Enter) return;
            e.SuppressKeyPress = true;
            OpenTypedSite();
        };
    }

    /// <summary>Every text in the window, in the current language.</summary>
    private void ApplyTexts()
    {
        Text = $"{Strings.Title} {AppVersion.Current}";
        _language.Text = Strings.OtherLanguage;
        _recordings.Text = Strings.NavRecordings;
        _summary.Text = Strings.NavSummary;
        _uploadVideo.Text = Strings.NavUpload;
        _moveset.Text = Strings.NavMoveset;
        _back.Text = Strings.NavBack;
        _reload.Text = Strings.NavReload;
        _more.Text = Strings.NavMore;
        _browserItem.Text = Strings.NavBrowser;
        _changeSiteItem.Text = Strings.NavChangeSite;
        _sendLogItem.Text = Strings.SendLog;
        _logFolderItem.Text = Strings.OpenLogFolder;
        _reconnect.Text = Strings.Reconnect;
        _sitePrompt.Text = Strings.SitePrompt;
        _siteOpen.Text = Strings.SiteOpen;
        ShowLatest();
        ShowRecorder(_recorder.Current);
        ShowUploads();
        ShowAccount();
    }

    private void FitStatus()
    {
        if (_status.Width <= 0) return;
        int height = _status.GetPreferredSize(new Size(_status.Width, 0)).Height;
        if (_status.Height != height) _status.Height = height;
    }

    private void UI(Action a)
    {
        if (IsDisposed) return;
        if (InvokeRequired) BeginInvoke(a);
        else a();
    }

    // ------------------------------------------------------------------------------------------------- the status

    private void ShowRecorder(Recorder.Status s)
    {
        _game.Text = Strings.Field(Strings.GameLabel, s.Game switch
        {
            Recorder.GameState.Supported => Strings.GameSupported,
            Recorder.GameState.UnsupportedVersion => Strings.GameUnsupportedVersion,
            Recorder.GameState.ModEngine => Strings.GameModEngine,
            Recorder.GameState.UnknownMod => Strings.GameUnknownMod,
            _ => Strings.GameNotRunning,
        });
        _gameDot.ForeColor = s.Game switch
        {
            Recorder.GameState.Supported => Good,
            Recorder.GameState.NotRunning => Off,
            _ => Failed,
        };
        if (s.Recording is not null) _lastBoss = s.Recording;
        _recording.Text = Strings.Field(Strings.RecordingLabel,
            s.Game != Recorder.GameState.Supported ? Strings.NotRecording
            : s.Recording is not null ? Strings.Recording(s.Recording)
            : s.Unsupported is not null ? Strings.UnsupportedFight(s.Unsupported)
            : Strings.Waiting);
        FitStatus();
    }

    /// <summary>What the uploads are doing: sending now, waiting with the last failure and its reason, a refusal, or
    /// all sent (0.2.1: tester feedback, and a proxy's 413 that showed only "1 fight waiting").</summary>
    private void ShowUploads()
    {
        var s = _uploadState;
        int waiting = s.Waiting;
        var failed = s.Last is { Outcome: SiteClient.UploadOutcome.TryLater } last ? last : null;
        _upload.Text = Strings.Field(Strings.UploadLabel,
            s.Unauthorized ? Strings.Unauthorized
            : s.Sending ? Strings.Sending(waiting)
            : _settings.Connection is null && waiting > 0 ? Strings.NotConnectedUploads(waiting)
            : waiting > 0 && failed is not null
                ? Strings.UploadFailed(waiting, failed.At.ToLocalTime().ToString("t", Strings.Culture),
                                       Strings.FailReason(failed.Status, failed.Code))
            : waiting > 0 ? Strings.WaitingUploads(waiting)
            : s.LastRefusal is string code ? Strings.Refused(code)
            : Strings.Uploaded(_sent));
        _uploadDot.ForeColor =
            s.Unauthorized || (waiting > 0 && failed is not null) || (waiting == 0 && s.LastRefusal is not null) ? Failed
            : s.Sending || waiting > 0 ? Gold
            : _settings.Connection is null ? Off
            : Good;
        FitStatus();
    }

    private void ShowAccount()
    {
        var c = _settings.Connection;
        _account.Text = Strings.Field(Strings.ConnectionLabel,
            c is not null ? Strings.Connected(c.Site.Host) : CurrentSite is null ? Strings.NoSite : Strings.LogInToConnect);
        _accountDot.ForeColor = c is not null ? Good : Off;
        _reconnect.Visible = _uploadState.Unauthorized;
        FitStatus();
    }

    /// <summary>The latest report on the site the window shows. Fights sent to another site (before the user changed
    /// site) stay in the list but are not offered here (2026-11-30: a local site's report showed on the test server's).</summary>
    private void ShowLatest()
    {
        var fight = CurrentSite is Uri site ? _settings.Recent.FirstOrDefault(r => SiteAddress.IsOn(site, r.ReportUrl)) : null;
        _latest.Visible = fight is not null;
        if (fight is not null)
        {
            _latest.Text = Strings.LatestReport(fight.StartedAt.ToLocalTime().ToString("g", Strings.Culture));
            _latest.Tag = fight.ReportUrl;
        }
        FitStatus();
    }

    private void UpdateNav()
    {
        bool on = _webReady && CurrentSite is not null && _web.Visible;
        foreach (var b in new[] { _recordings, _summary, _uploadVideo, _moveset, _reload }) b.Enabled = on;
        _browserItem.Enabled = on;
        _back.Enabled = on && _web.CanGoBack;
    }

    // ------------------------------------------------------------------------------------------------- the site

    private async Task InitBrowserAsync()
    {
        try
        {
            // the site's language for a visitor follows the app's (a logged-in user's own choice wins on the site)
            var options = new CoreWebView2EnvironmentOptions { Language = Strings.Chinese ? "zh-CN" : "en-US" };
            var env = await CoreWebView2Environment.CreateAsync(null, Settings.BrowserFolder, options);
            await _web.EnsureCoreWebView2Async(env);
        }
        catch (WebView2RuntimeNotFoundException)
        {
            AppLog.Write("Microsoft Edge WebView2 Runtime not found");
            if (MessageBox.Show(this, Strings.WebViewMissing, Strings.Title, MessageBoxButtons.OKCancel,
                                MessageBoxIcon.Warning) == DialogResult.OK)
                OpenOutside("https://developer.microsoft.com/microsoft-edge/webview2/");
            return;
        }
        var core = _web.CoreWebView2;
        core.Settings.UserAgent += $" SekiroCompanion/{AppVersion.Current}";
        core.Settings.IsStatusBarEnabled = false;
        core.BasicAuthenticationRequested += OnPasswordAsked;
        core.NavigationStarting += OnNavigationStarting;
        core.NewWindowRequested += OnNewWindow;
        core.NavigationCompleted += (_, e) =>
        {
            if (!e.IsSuccess)
                AppLog.Write($"page did not load: {e.WebErrorStatus}, HTTP {e.HttpStatusCode}, {PathOf(_web.Source)}");
            UpdateNav();
            _ = TryConnectAsync();
        };
        core.SourceChanged += (_, _) => { UpdateNav(); _ = TryConnectAsync(); };     // the site's own page changes
        core.HistoryChanged += (_, _) => UpdateNav();
        _webReady = true;
        if (CurrentSite is not null) Go(FirstPage);
        else ShowSitePrompt();
        _connectTimer.Start();
        _ = CheckVersion();
    }

    private void ShowSitePrompt()
    {
        _siteBox.Text = _settings.Site ?? "";
        _siteError.Text = "";
        _web.Visible = false;
        _sitePanel.Visible = true;
        _siteBox.Focus();
        UpdateNav();
    }

    private void OpenTypedSite()
    {
        var site = SiteAddress.Parse(_siteBox.Text);
        if (site is null)
        {
            _siteError.Text = Strings.BadSite;
            return;
        }
        _settings.SetSite(site);
        AppLog.Write($"site set to {site.Host}");
        _refusedSession = null;
        ShowAccount();
        ShowUploads();
        ShowLatest();
        Go(FirstPage);
    }

    private void Go(string path)
    {
        if (!_webReady || CurrentSite is not Uri site) return;
        _sitePanel.Visible = false;
        _web.Visible = true;
        _web.CoreWebView2.Navigate(new Uri(site, path).ToString());
        UpdateNav();
    }

    private void OpenInside(string url)
    {
        if (_webReady && CurrentSite is Uri site && SiteAddress.IsOn(site, url))
        {
            _sitePanel.Visible = false;
            _web.Visible = true;
            _web.CoreWebView2.Navigate(url);
        }
        else OpenOutside(url);
    }

    private static void OpenOutside(string url)
    {
        if (Uri.TryCreate(url, UriKind.Absolute, out var u) && (u.Scheme == Uri.UriSchemeHttps || u.Scheme == Uri.UriSchemeHttp))
            Process.Start(new ProcessStartInfo(u.ToString()) { UseShellExecute = true });
    }

    /// <summary>The window shows only the site: a link elsewhere (a wiki, GitHub) opens in the user's browser.</summary>
    private void OnNavigationStarting(object? sender, CoreWebView2NavigationStartingEventArgs e)
    {
        if (CurrentSite is not Uri site || SiteAddress.IsOn(site, e.Uri)) return;
        if (e.Uri.StartsWith("http://", StringComparison.OrdinalIgnoreCase) ||
            e.Uri.StartsWith("https://", StringComparison.OrdinalIgnoreCase))
        {
            e.Cancel = true;
            OpenOutside(e.Uri);
        }
    }

    private void OnNewWindow(object? sender, CoreWebView2NewWindowRequestedEventArgs e)
    {
        e.Handled = true;
        OpenInside(e.Uri);
    }

    /// <summary>The shared password in front of the private test. WebView2 asks only once a page, and a wrong answer
    /// leaves the page blank (the site's empty 401) with no second chance, so every password is checked with the site
    /// first (SiteLogin.SitePasswordWorksAsync): a kept one that no longer works is forgotten, and the dialog asks again
    /// until the password works or the user gives up (2026-11-30: a wrong kept password left the window black).</summary>
    private void OnPasswordAsked(object? sender, CoreWebView2BasicAuthenticationRequestedEventArgs e)
    {
        if (CurrentSite is not Uri site || !SiteAddress.IsOn(site, e.Uri))
        {
            e.Cancel = true;
            return;
        }
        var deferral = e.GetDeferral();
        BeginInvoke(async () =>
        {
            try
            {
                var kept = _settings.SitePassword;
                if (kept is not null)
                {
                    bool? works = await SiteLogin.SitePasswordWorksAsync(site, kept.Value.User, kept.Value.Password);
                    AppLog.Write($"shared password: the kept one {(works == false ? "was refused" : works == true ? "works" : "could not be checked (no answer)")}");
                    if (works != false)
                    {
                        e.Response.UserName = kept.Value.User;
                        e.Response.Password = kept.Value.Password;
                        return;
                    }
                    _settings.ForgetSitePassword();
                }
                string user = kept?.User ?? "tester";
                string? error = kept is null ? null : Strings.KeptPasswordWrong;
                while (true)
                {
                    using var dialog = new PasswordDialog(site.Host, user, error, Bg, Ink, Surface, Failed);
                    if (dialog.ShowDialog(this) != DialogResult.OK)
                    {
                        AppLog.Write("shared password: the dialog was cancelled");
                        e.Cancel = true;
                        ShowPasswordNeeded(site);
                        return;
                    }
                    if (await SiteLogin.SitePasswordWorksAsync(site, dialog.User, dialog.Password) == false)
                    {
                        AppLog.Write("shared password: a typed one was refused");
                        user = dialog.User;
                        error = Strings.PasswordWrong;
                        continue;
                    }
                    e.Response.UserName = dialog.User;
                    e.Response.Password = dialog.Password;
                    AppLog.Write($"shared password: accepted{(dialog.Remember ? ", kept" : "")}");
                    if (dialog.Remember) _settings.KeepSitePassword(dialog.User, dialog.Password);
                    else _settings.ForgetSitePassword();
                    return;
                }
            }
            catch (Exception ex) when (ex is InvalidOperationException or ObjectDisposedException)
            {
                // the window closed meanwhile
            }
            finally
            {
                deferral.Complete();
            }
        });
    }

    /// <summary>After the password dialog was cancelled: a page that says so and offers it again, not a blank one.</summary>
    private void ShowPasswordNeeded(Uri site)
    {
        string link = System.Net.WebUtility.HtmlEncode(new Uri(site, FirstPage).ToString());
        string html = "<!doctype html><meta charset=\"utf-8\"><body style=\"margin:0;background:#0f1218;color:#e8e3d6;" +
                      "font:16px 'Microsoft YaHei UI',system-ui,sans-serif\"><div style=\"max-width:560px;margin:15vh auto;" +
                      "padding:0 16px\"><p>" + System.Net.WebUtility.HtmlEncode(Strings.PasswordNeeded) + "</p><p><a href=\"" +
                      link + "\" style=\"color:#d8b86e\">" + System.Net.WebUtility.HtmlEncode(Strings.PasswordAgain) +
                      "</a></p></div></body>";
        BeginInvoke(() => { if (_webReady) _web.CoreWebView2.NavigateToString(html); });
    }

    /// <summary>Connects the app to the account logged in on the page: with the page's login cookie, asks the site for a
    /// connection token. Runs after every page change and every few seconds until it is connected.</summary>
    private async Task TryConnectAsync()
    {
        if (!_webReady || _connecting || _settings.Connection is not null || CurrentSite is not Uri site) return;
        _connecting = true;
        try
        {
            var cookies = await _web.CoreWebView2.CookieManager.GetCookiesAsync(site.ToString());
            string? session = cookies.FirstOrDefault(c => c.Name == SiteLogin.SessionCookie)?.Value;
            if (session is null || session == _refusedSession) return;
            var result = await SiteLogin.CreateTokenAsync(site, session);
            if (result.NotLoggedIn) _refusedSession = session;
            if (result.Token is null) return;
            _settings.Connect(new ConnectionCode(site, result.Token));
            AppLog.Write($"connected to {site.Host} with the login in the window");
            ShowAccount();
            ShowUploads();
            _uploads.Wake();
            _ = CheckVersion();
        }
        finally
        {
            _connecting = false;
        }
    }

    /// <summary>A new fight's report: the pages that list fights show it.</summary>
    private void RefreshFightPages()
    {
        if (!_webReady || !_web.Visible) return;
        string path = _web.Source.AbsolutePath;
        if (path is "/recordings" or "/fights/summary") _web.Reload();
    }

    private async Task CheckVersion()
    {
        var c = _settings.Connection;
        if (c is null) return;
        var version = await new SiteClient(c).GetVersionAsync();
        if (version is not null) UI(() => WarnIfTooOld(version));
    }

    private void WarnIfTooOld(SiteClient.VersionInfo version)
    {
        if (!AppVersion.Older(AppVersion.Current, version.MinVersion)) return;
        AppLog.Write($"the site needs version {version.MinVersion} or newer");
        MessageBox.Show(this, Strings.TooOld(version.MinVersion), Strings.Title, MessageBoxButtons.OK, MessageBoxIcon.Information);
        if (version.DownloadUrl is string url && Uri.TryCreate(url, UriKind.Absolute, out var u) && u.Scheme == Uri.UriSchemeHttps)
            OpenOutside(url);
    }

    private static string PathOf(Uri? url) => url?.AbsolutePath ?? "";

    /// <summary>Sends the newest part of the app's log to the site, where the private test's administrator reads it
    /// (owner, 2026-12-01). It holds no token, password or cookie (AppLog), and the user confirms first.</summary>
    private async Task SendLogAsync()
    {
        var c = _settings.Connection;
        if (c is null)
        {
            MessageBox.Show(this, Strings.SendLogNeedsConnection, Strings.Title, MessageBoxButtons.OK, MessageBoxIcon.Information);
            return;
        }
        if (MessageBox.Show(this, Strings.SendLogConfirm, Strings.Title, MessageBoxButtons.YesNo, MessageBoxIcon.Question)
            != DialogResult.Yes) return;
        AppLog.Write("the user sends the log to the site");
        _sendLogItem.Enabled = false;
        try
        {
            var (id, status) = await new SiteClient(c).SendLogAsync(AppLog.Compressed(LogCharsToSend));
            AppLog.Write(id is null ? $"log not sent: HTTP {status?.ToString() ?? "no answer"}" : $"log sent: #{id}");
            MessageBox.Show(this, id is null ? Strings.LogNotSent(status) : Strings.LogSent(id), Strings.Title,
                            MessageBoxButtons.OK, id is null ? MessageBoxIcon.Warning : MessageBoxIcon.Information);
        }
        finally
        {
            _sendLogItem.Enabled = true;
        }
    }

    private static void OpenLogFolder()
    {
        Directory.CreateDirectory(AppLog.Folder);
        Process.Start(new ProcessStartInfo(AppLog.Folder) { UseShellExecute = true });
    }
}
