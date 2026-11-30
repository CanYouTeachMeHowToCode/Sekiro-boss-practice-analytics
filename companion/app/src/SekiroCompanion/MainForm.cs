using System.Diagnostics;
using SekiroCompanion.Core;

namespace SekiroCompanion;

/// <summary>The app's one window: what it sees (game, recording, uploads), the connection to the site, and the recent
/// fights. The recording and the uploads run in the background (Recorder, UploadQueue).</summary>
internal sealed class MainForm : Form
{
    private readonly Settings _settings = Settings.Load();
    private readonly Recorder _recorder = new();
    private readonly UploadQueue _uploads;
    private readonly Label _game = new(), _recording = new(), _upload = new(), _site = new();
    private readonly TextBox _code = new() { PlaceholderText = "https://…#sbpa_…" };
    private readonly Button _connect = new() { AutoSize = true };
    private readonly ListBox _recent = new() { Height = 140, Dock = DockStyle.Fill, IntegralHeight = false };
    private readonly Label _intro = new(), _gameLabel = new(), _recordingLabel = new(), _uploadLabel = new(),
                           _siteLabel = new(), _recentLabel = new();
    private readonly Button _language = new() { AutoSize = true, Anchor = AnchorStyles.Right };
    private int _sent;
    private UploadQueue.State _uploadState = new(0, false, null);

    public MainForm()
    {
        _uploads = new UploadQueue(_settings);
        if (_settings.Language is "en" or "zh") Strings.Chinese = _settings.Language == "zh";
        Font = new Font("Microsoft YaHei UI", 9f);
        ClientSize = new Size(560, 440);
        MinimumSize = new Size(420, 400);
        StartPosition = FormStartPosition.CenterScreen;

        // Rows: the intro with the language button, four status lines, the connection, the recent fights. The first
        // column holds only the short status labels; everything else takes the window's width and wraps.
        var layout = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 2, Padding = new Padding(12) };
        layout.ColumnStyles.Add(new ColumnStyle(SizeType.AutoSize));
        layout.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));

        var header = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 2, AutoSize = true, Margin = new Padding(0, 0, 0, 10) };
        header.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));
        header.ColumnStyles.Add(new ColumnStyle(SizeType.AutoSize));
        _intro.AutoSize = true;
        _intro.Margin = new Padding(0, 0, 12, 0);
        header.Controls.Add(_intro, 0, 0);
        _language.Anchor = AnchorStyles.Top | AnchorStyles.Right;
        header.Controls.Add(_language, 1, 0);
        layout.Controls.Add(header, 0, 0);
        layout.SetColumnSpan(header, 2);

        AddRow(layout, 1, _gameLabel, _game);
        AddRow(layout, 2, _recordingLabel, _recording);
        AddRow(layout, 3, _uploadLabel, _upload);
        AddRow(layout, 4, _siteLabel, _site);

        var connectRow = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 2, AutoSize = true, Margin = new Padding(0, 2, 0, 0) };
        connectRow.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));
        connectRow.ColumnStyles.Add(new ColumnStyle(SizeType.AutoSize));
        _code.Width = 100;                                   // a minimum; the anchors stretch it to the column
        _code.Anchor = AnchorStyles.Left | AnchorStyles.Right;
        connectRow.Controls.Add(_code, 0, 0);
        _connect.Anchor = AnchorStyles.Right;
        connectRow.Controls.Add(_connect, 1, 0);
        layout.Controls.Add(connectRow, 0, 5);
        layout.SetColumnSpan(connectRow, 2);

        _recentLabel.AutoSize = true;
        _recentLabel.Margin = new Padding(0, 10, 0, 4);
        layout.Controls.Add(_recentLabel, 0, 6);
        layout.SetColumnSpan(_recentLabel, 2);
        layout.Controls.Add(_recent, 0, 7);
        layout.SetColumnSpan(_recent, 2);
        for (int i = 0; i < 7; i++) layout.RowStyles.Add(new RowStyle(SizeType.AutoSize));
        layout.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
        Controls.Add(layout);
        // labels wrap only up to a maximum width: keep it the room they have as the window is resized
        Resize += (_, _) => FitLabels(layout);
        Shown += (_, _) => FitLabels(layout);

        _connect.Click += async (_, _) => await ToggleConnection();
        _language.Click += (_, _) =>
        {
            Strings.Chinese = !Strings.Chinese;
            _settings.Language = Strings.Chinese ? "zh" : "en";
            _settings.Save();
            ApplyTexts();
        };
        _recent.DoubleClick += (_, _) => OpenReport();
        _recorder.Changed += s => UI(() => ShowRecorder(s));
        _recorder.FightFinished += _ => _uploads.Wake();
        _uploads.Changed += s => UI(() => { _uploadState = s; ShowUploads(); });
        _uploads.Uploaded += f => UI(() => { _sent++; ShowRecent(); ShowUploads(); });
        FormClosing += (_, _) => { _recorder.Dispose(); _uploads.Dispose(); };

        ApplyTexts();
        FitLabels(layout);
        ShowRecent();
        _recorder.Start();
        _uploads.Start();
        _ = CheckVersion();
    }

    /// <summary>Every text in the window, in the current language.</summary>
    private void ApplyTexts()
    {
        Text = $"{Strings.Title} {AppVersion.Current}";
        _intro.Text = Strings.Intro;
        _language.Text = Strings.OtherLanguage;
        _gameLabel.Text = Strings.GameLabel;
        _recordingLabel.Text = Strings.RecordingLabel;
        _uploadLabel.Text = Strings.UploadLabel;
        _siteLabel.Text = Strings.SiteLabel;
        _recentLabel.Text = Strings.Recent;
        ShowRecorder(_recorder.Current);
        ShowConnection();
        ShowUploads();
    }

    private void FitLabels(TableLayoutPanel layout)
    {
        int full = Math.Max(100, ClientSize.Width - layout.Padding.Horizontal - layout.Margin.Horizontal);
        _intro.MaximumSize = new Size(Math.Max(100, full - _language.Width - 24), 0);
        int labels = new[] { _gameLabel, _recordingLabel, _uploadLabel, _siteLabel }.Max(l => l.PreferredWidth) + 12;
        foreach (var v in new[] { _game, _recording, _upload, _site })
            v.MaximumSize = new Size(Math.Max(80, full - labels - 4), 0);
    }

    private static void AddRow(TableLayoutPanel layout, int row, Label label, Label value)
    {
        label.AutoSize = true;
        label.Margin = new Padding(0, 4, 12, 4);
        layout.Controls.Add(label, 0, row);
        value.AutoSize = true;
        value.Margin = new Padding(0, 4, 0, 4);
        layout.Controls.Add(value, 1, row);
    }

    private void UI(Action a)
    {
        if (IsDisposed) return;
        if (InvokeRequired) BeginInvoke(a);
        else a();
    }

    private void ShowRecorder(Recorder.Status s)
    {
        _game.Text = s.Game switch
        {
            Recorder.GameState.Supported => Strings.GameSupported,
            Recorder.GameState.UnsupportedVersion => Strings.GameUnsupportedVersion,
            Recorder.GameState.ModEngine => Strings.GameModEngine,
            Recorder.GameState.UnknownMod => Strings.GameUnknownMod,
            _ => Strings.GameNotRunning,
        };
        _recording.Text = s.Game != Recorder.GameState.Supported ? Strings.NotRecording
            : s.Recording ? Strings.Recording
            : s.UnsupportedFight ? Strings.UnsupportedFight
            : Strings.Waiting;
    }

    private void ShowUploads()
    {
        int waiting = _uploadState.Waiting;
        _upload.Text = _uploadState.Unauthorized ? Strings.Unauthorized
            : _settings.Connection is null && waiting > 0 ? Strings.NotConnectedUploads(waiting)
            : waiting > 0 ? Strings.WaitingUploads(waiting)
            : _uploadState.LastRefusal is string code ? Strings.Refused(code)
            : Strings.Uploaded(_sent);
    }

    private void ShowConnection()
    {
        var c = _settings.Connection;
        _site.Text = c is null ? Strings.NotConnected : Strings.Connected(c.Site.Host);
        _connect.Text = c is null ? Strings.Connect : Strings.Disconnect;
        _code.Visible = c is null;
    }

    private void ShowRecent()
    {
        _recent.Items.Clear();
        foreach (var f in _settings.Recent) _recent.Items.Add(new RecentItem(f));
    }

    private sealed record RecentItem(Settings.RecentFight Fight)
    {
        public override string ToString() => Fight.StartedAt.ToLocalTime().ToString("g");
    }

    private void OpenReport()
    {
        if (_recent.SelectedItem is RecentItem item)
            Process.Start(new ProcessStartInfo(item.Fight.ReportUrl) { UseShellExecute = true });
    }

    private async Task ToggleConnection()
    {
        if (_settings.Connection is not null)
        {
            _settings.Disconnect();
            ShowConnection();
            return;
        }
        var code = ConnectionCode.Parse(_code.Text);
        if (code is null)
        {
            MessageBox.Show(this, Strings.BadCode, Strings.Title, MessageBoxButtons.OK, MessageBoxIcon.Warning);
            return;
        }
        _connect.Enabled = false;
        var version = await new SiteClient(code).GetVersionAsync();
        _connect.Enabled = true;
        if (version is null)
        {
            MessageBox.Show(this, Strings.SiteUnreachable, Strings.Title, MessageBoxButtons.OK, MessageBoxIcon.Warning);
            return;
        }
        _settings.Connect(code);
        _code.Text = "";
        ShowConnection();
        ShowUploads();
        _uploads.Wake();
        WarnIfTooOld(version);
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
        MessageBox.Show(this, Strings.TooOld(version.MinVersion), Strings.Title, MessageBoxButtons.OK, MessageBoxIcon.Information);
        if (version.DownloadUrl is string url && Uri.TryCreate(url, UriKind.Absolute, out var u) && u.Scheme == Uri.UriSchemeHttps)
            Process.Start(new ProcessStartInfo(url) { UseShellExecute = true });
    }
}
