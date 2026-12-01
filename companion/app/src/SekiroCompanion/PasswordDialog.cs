namespace SekiroCompanion;

/// <summary>Asks for the shared password in front of the private test's site, which the page inside the window cannot
/// ask for itself; the user may keep it (encrypted with DPAPI, Settings.KeepSitePassword).</summary>
internal sealed class PasswordDialog : Form
{
    private readonly TextBox _user = new() { Width = 260 }, _password = new() { Width = 260, UseSystemPasswordChar = true };
    private readonly CheckBox _remember = new() { AutoSize = true, Checked = true };

    public string User => _user.Text.Trim();
    public string Password => _password.Text;
    public bool Remember => _remember.Checked;

    public PasswordDialog(string host, string user, Color back, Color fore, Color field)
    {
        Text = Strings.PasswordTitle;
        Font = new Font("Microsoft YaHei UI", 9f);
        FormBorderStyle = FormBorderStyle.FixedDialog;
        MaximizeBox = MinimizeBox = false;
        ShowInTaskbar = false;
        StartPosition = FormStartPosition.CenterParent;
        AutoSize = true;
        AutoSizeMode = AutoSizeMode.GrowAndShrink;
        BackColor = back;
        ForeColor = fore;

        var layout = new TableLayoutPanel { AutoSize = true, ColumnCount = 2, Padding = new Padding(16), Dock = DockStyle.Fill };
        var prompt = new Label { AutoSize = true, MaximumSize = new Size(380, 0), Text = Strings.PasswordPrompt(host), Margin = new Padding(0, 0, 0, 12) };
        layout.Controls.Add(prompt, 0, 0);
        layout.SetColumnSpan(prompt, 2);
        layout.Controls.Add(new Label { AutoSize = true, Text = Strings.UserLabel, Margin = new Padding(0, 6, 12, 6) }, 0, 1);
        _user.Text = user;
        layout.Controls.Add(_user, 1, 1);
        layout.Controls.Add(new Label { AutoSize = true, Text = Strings.PasswordLabel, Margin = new Padding(0, 6, 12, 6) }, 0, 2);
        layout.Controls.Add(_password, 1, 2);
        foreach (var box in new[] { _user, _password })
        {
            box.BackColor = field;
            box.ForeColor = fore;
            box.BorderStyle = BorderStyle.FixedSingle;
        }
        _remember.Text = Strings.RememberPassword;
        _remember.Margin = new Padding(0, 8, 0, 12);
        layout.Controls.Add(_remember, 0, 3);
        layout.SetColumnSpan(_remember, 2);

        var buttons = new FlowLayoutPanel { AutoSize = true, FlowDirection = FlowDirection.RightToLeft, Dock = DockStyle.Fill, Margin = new Padding(0) };
        var cancel = new Button { Text = Strings.Cancel, DialogResult = DialogResult.Cancel, AutoSize = true };
        var ok = new Button { Text = Strings.Ok, DialogResult = DialogResult.OK, AutoSize = true };
        foreach (var b in new[] { cancel, ok })
        {
            b.FlatStyle = FlatStyle.Flat;
            b.BackColor = field;
            b.ForeColor = fore;
            b.UseVisualStyleBackColor = false;
            buttons.Controls.Add(b);
        }
        layout.Controls.Add(buttons, 0, 4);
        layout.SetColumnSpan(buttons, 2);
        Controls.Add(layout);
        AcceptButton = ok;
        CancelButton = cancel;
        Shown += (_, _) => (_user.Text.Length > 0 ? _password : _user).Focus();
    }
}
