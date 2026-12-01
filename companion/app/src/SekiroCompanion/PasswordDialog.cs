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

    /// <param name="error">Why it asks again (the last password was wrong), or null.</param>
    public PasswordDialog(string host, string user, string? error, Color back, Color fore, Color field, Color alert)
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
        int row = 0;
        if (error is not null)
        {
            // only why it asks again is in red; the question itself stays as it was
            var why = new Label { AutoSize = true, MaximumSize = new Size(380, 0), Text = error, ForeColor = alert, Margin = new Padding(0, 0, 0, 6) };
            layout.Controls.Add(why, 0, row);
            layout.SetColumnSpan(why, 2);
            row++;
        }
        var prompt = new Label { AutoSize = true, MaximumSize = new Size(380, 0), Text = Strings.PasswordPrompt(host), Margin = new Padding(0, 0, 0, 12) };
        layout.Controls.Add(prompt, 0, row);
        layout.SetColumnSpan(prompt, 2);
        row++;
        layout.Controls.Add(new Label { AutoSize = true, Text = Strings.UserLabel, Margin = new Padding(0, 6, 12, 6) }, 0, row);
        _user.Text = user;
        layout.Controls.Add(_user, 1, row);
        row++;
        layout.Controls.Add(new Label { AutoSize = true, Text = Strings.PasswordLabel, Margin = new Padding(0, 6, 12, 6) }, 0, row);
        layout.Controls.Add(_password, 1, row);
        row++;
        foreach (var box in new[] { _user, _password })
        {
            box.BackColor = field;
            box.ForeColor = fore;
            box.BorderStyle = BorderStyle.FixedSingle;
        }
        _remember.Text = Strings.RememberPassword;
        _remember.Margin = new Padding(0, 8, 0, 12);
        layout.Controls.Add(_remember, 0, row);
        layout.SetColumnSpan(_remember, 2);
        row++;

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
        layout.Controls.Add(buttons, 0, row);
        layout.SetColumnSpan(buttons, 2);
        Controls.Add(layout);
        AcceptButton = ok;
        CancelButton = cancel;
        Shown += (_, _) => (_user.Text.Length > 0 ? _password : _user).Focus();
    }
}
