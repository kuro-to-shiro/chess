using System;
using System.Drawing;
using System.IO;
using System.Threading.Tasks;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;

// WebView2 needs a live host while streaming. It has no interactive UI.
sealed class Player : Form
{
    private CoreWebView2Controller controller;
    private const string Host = "chessdesk.example";
    private readonly string profile;
    private bool ready;
    private bool playing = true;
    private int volume;

    private Player(string profilePath, int initialVolume)
    {
        profile = profilePath;
        volume = initialVolume;
        ShowInTaskbar = false;
        FormBorderStyle = FormBorderStyle.None;
        Opacity = 0;
        ClientSize = new Size(448, 252);
    }

    protected override bool ShowWithoutActivation { get { return true; } }

    protected override CreateParams CreateParams
    {
        get
        {
            var parameters = base.CreateParams;
            // Tool window, click-through and non-activating.
            parameters.ExStyle |= 0x80 | 0x20 | 0x08000000;
            return parameters;
        }
    }

    private void SendVolume()
    {
        if (!ready) return;
        controller.CoreWebView2.IsMuted = volume == 0;
        controller.CoreWebView2.PostWebMessageAsString("volume " + volume);
    }

    private void SendCommand()
    {
        if (ready)
            controller.CoreWebView2.PostWebMessageAsString(playing ? "play" : "pause");
    }

    private async void ReadCommands()
    {
        while (!IsDisposed)
        {
            string command = await Task.Run(() => Console.ReadLine());
            if (IsDisposed) return;
            if (command == null || command == "quit") { Application.ExitThread(); return; }
            int value;
            if (command.StartsWith("volume ") && int.TryParse(command.Substring(7), out value)
                    && value >= 0 && value <= 100)
            {
                volume = value;
                SendVolume();
            }
            else if (command == "play" || command == "pause")
            {
                playing = command == "play";
                SendCommand();
            }
        }
    }

    private async void StartPlayer()
    {
        ReadCommands();
        try
        {
            // Playback is requested by a native Chess Desk button, outside the web view.
            var options = new CoreWebView2EnvironmentOptions("--autoplay-policy=no-user-gesture-required");
            var environment = await CoreWebView2Environment.CreateAsync(null, profile, options);
            if (IsDisposed) return;
            controller = await environment.CreateCoreWebView2ControllerAsync(Handle);
            if (IsDisposed) return;
            controller.Bounds = ClientRectangle;
            var web = controller.CoreWebView2;
            web.NewWindowRequested += (sender, e) => e.Handled = true;
            string content = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "page");
            web.SetVirtualHostNameToFolderMapping(Host, content, CoreWebView2HostResourceAccessKind.Deny);
            web.NavigationStarting += (sender, e) => {
                e.Cancel = !e.Uri.StartsWith("https://" + Host + "/");
                ready = false;
            };
            web.WebMessageReceived += (sender, e) => {
                if (!e.Source.StartsWith("https://" + Host + "/")) return;
                string status = e.TryGetWebMessageAsString();
                if (status == "ready")
                {
                    ready = true;
                    SendVolume();
                    SendCommand();
                }
                else
                {
                    if (status == "playing" || status == "paused") playing = status == "playing";
                    Console.WriteLine(status);
                }
            };
            web.Navigate("https://" + Host + "/index.html");
        }
        catch (Exception)
        {
            Console.WriteLine("unavailable");
            Application.ExitThread();
        }
    }

    [STAThread]
    static void Main(string[] args)
    {
        int volume;
        if (args.Length != 2 || !int.TryParse(args[1], out volume) || volume < 0 || volume > 100) return;
        Application.EnableVisualStyles();
        using (var player = new Player(args[0], volume))
        {
            player.Shown += (sender, e) => player.StartPlayer();
            Application.Run(player);
            if (player.controller != null) player.controller.Close();
        }
    }
}
