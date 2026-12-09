// EntradasTeatro para Windows (Teatre Principal de Castelló · taquilla online del IVC).
// Recoge sola el enlace «Comprar» del aviso «¡YA A LA VENTA!» del bot de Telegram del teatro (vigila el chat
// del bot en una ventana de Telegram Web dentro de la app) y ENTRA SOLA a comprar, sin pulsar
// «ENTRAR A COMPRAR». Igual que la app Android: entra en la función y se para en el plano de butacas
// (si aún no se puede comprar o está agotado, recarga sola cada 4 s). Las butacas y el pago los haces tú.
//
// La lógica de la página está en android/app/src/main/assets/auto.js (el mismo fichero que usa
// la app del móvil), que se incrusta en el .exe al compilar.

using System.Diagnostics;
using System.Drawing;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.Json;
using System.Text.RegularExpressions;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

namespace EntradasTeatro;

static class Program
{
    [STAThread]
    static void Main(string[] args)
    {
        Application.SetHighDpiMode(HighDpiMode.PerMonitorV2);
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        if (Instalador.InstalarSiHaceFalta(args)) return;
        using var unica = new Mutex(true, "EntradasTeatro-Lucifer74", out bool primera);
        if (!primera)
        {
            MessageBox.Show("EntradasTeatro ya está abierta. La tienes junto al reloj (icono del teatro).", "EntradasTeatro");
            return;
        }
        bool oculta = args.Contains("--oculta");
        args = args.Where(a => a != "--oculta").ToArray();
        Application.Run(new MainForm(args.Length > 0 ? Config.BuscarUrl(string.Join(" ", args)) : null, oculta));
    }
}

/// <summary>Copia la app a %LOCALAPPDATA%\EntradasTeatro y crea los accesos directos (escritorio y menú Inicio).</summary>
static class Instalador
{
    public static string Carpeta => Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "EntradasTeatro");
    static string ExeInstalado => Path.Combine(Carpeta, "EntradasTeatro.exe");

    public static bool InstalarSiHaceFalta(string[] args)
    {
        string actual = Environment.ProcessPath ?? "";
        if (string.Equals(Path.GetFullPath(actual), Path.GetFullPath(ExeInstalado), StringComparison.OrdinalIgnoreCase))
        {
            CrearAccesos(ExeInstalado);  // por si se borraron
            return false;
        }
        try
        {
            Directory.CreateDirectory(Carpeta);
            foreach (var p in Process.GetProcessesByName("EntradasTeatro"))
                if (p.Id != Environment.ProcessId) { try { p.Kill(); p.WaitForExit(3000); } catch { } }
            bool nueva = !File.Exists(ExeInstalado);
            File.Copy(actual, ExeInstalado, true);
            CrearAccesos(ExeInstalado);
            if (nueva) ArrancarConWindows(true);  // 24 h: se abre sola (junto al reloj) al encender el PC
            MessageBox.Show("EntradasTeatro se ha instalado.\n\nTienes el acceso directo «EntradasTeatro» en el escritorio y en el menú Inicio. " +
                "Se abre sola al encender el PC y vigila los avisos las 24 horas desde el icono junto al reloj.",
                "EntradasTeatro", MessageBoxButtons.OK, MessageBoxIcon.Information);
            Process.Start(new ProcessStartInfo(ExeInstalado, string.Join(" ", args.Select(a => "\"" + a + "\""))) { UseShellExecute = true });
            return true;
        }
        catch (Exception e)
        {
            MessageBox.Show("No he podido instalar EntradasTeatro (" + e.Message + "). La abro desde aquí.", "EntradasTeatro");
            return false;
        }
    }

    static string LnkInicio => Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Startup), "EntradasTeatro.lnk");
    public static bool ArrancaConWindows => File.Exists(LnkInicio);

    /// <summary>Abre EntradasTeatro (escondida junto al reloj) al encender el PC, para no perder ningún aviso.</summary>
    public static void ArrancarConWindows(bool si)
    {
        try
        {
            if (!si) { if (File.Exists(LnkInicio)) File.Delete(LnkInicio); return; }
            string exe = File.Exists(ExeInstalado) ? ExeInstalado : (Environment.ProcessPath ?? ExeInstalado);
            var tipo = Type.GetTypeFromProgID("WScript.Shell");
            if (tipo == null) return;
            dynamic shell = Activator.CreateInstance(tipo);
            dynamic acceso = shell.CreateShortcut(LnkInicio);
            acceso.TargetPath = exe;
            acceso.Arguments = "--oculta";
            acceso.WorkingDirectory = Path.GetDirectoryName(exe);
            acceso.IconLocation = exe + ",0";
            acceso.Description = "EntradasTeatro: vigila los avisos de entradas del Teatre Principal de Castelló";
            acceso.Save();
        }
        catch { }
    }

    static void CrearAccesos(string exe)
    {
        string[] destinos =
        {
            Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory),
            Environment.GetFolderPath(Environment.SpecialFolder.Programs),
        };
        foreach (var dir in destinos)
        {
            try
            {
                string lnk = Path.Combine(dir, "EntradasTeatro.lnk");
                if (File.Exists(lnk)) continue;
                var tipo = Type.GetTypeFromProgID("WScript.Shell");
                if (tipo == null) return;
                dynamic shell = Activator.CreateInstance(tipo);
                dynamic acceso = shell.CreateShortcut(lnk);
                acceso.TargetPath = exe;
                acceso.WorkingDirectory = Path.GetDirectoryName(exe);
                acceso.IconLocation = exe + ",0";
                acceso.Description = "Entra a comprar entradas del Teatre Principal de Castelló";
                acceso.Save();
            }
            catch { }
        }
    }
}

/// <summary>Datos guardados SOLO en este PC.</summary>
class Config
{
    public string Ultimo { get; set; } = "";
    public string Bot { get; set; } = "";
    public string AvisoMid { get; set; } = "";
    public string AvisoUrl { get; set; } = "";
    public string AvisoFuncion { get; set; } = "";
    public string AvisoCuando { get; set; } = "";
    public bool NoSuspender { get; set; } = true;

    /// <summary>Funciones del Teatre Principal de Castelló a la venta en la taquilla online del IVC.</summary>
    public const string Home = "https://taquilla.ivc.gva.es/es/busqueda?palabra=Teatro+Principal+de+Castellon";
    // Plano de butacas o fecha de la función, o la búsqueda con #ya=… del aviso previo (1 hora antes).
    static readonly Regex UrlRe = new(@"https://taquilla\.ivc\.gva\.es/[a-z]{2}/(?:entradas/|busqueda\?)[^\s<>""']+", RegexOptions.IgnoreCase);
    static string Fichero => Path.Combine(Instalador.Carpeta, "config.json");

    public static string BuscarUrl(string s)
    {
        if (string.IsNullOrEmpty(s)) return null;
        var m = UrlRe.Match(s);
        return m.Success ? m.Value : null;
    }

    /// <summary>Nombre de la función sacado del enlace (…/entradas/numeradas/crematorio/4481081 -> Crematorio).</summary>
    public static string Funcion(string url)
    {
        if ((url ?? "").Contains("/busqueda")) return "Función nueva (en espera)";
        string s = Regex.Replace(Regex.Replace(url ?? "", @"\?.*$", ""), @"^.*/entradas/(numeradas/)?", "");
        s = Regex.Replace(Regex.Replace(s, "/.*$", ""), @"-\d+$", "");
        var partes = s.Split('-', StringSplitOptions.RemoveEmptyEntries).Select(p => char.ToUpper(p[0]) + p[1..]).ToArray();
        return partes.Length == 0 ? "Función" : string.Join(" ", partes);
    }

    record Guardado(string Ultimo, string Bot = "", string AvisoMid = "", string AvisoUrl = "", string AvisoFuncion = "",
                    string AvisoCuando = "", bool NoSuspender = true);

    public static Config Cargar()
    {
        var c = new Config();
        try
        {
            if (!File.Exists(Fichero)) return c;
            var g = JsonSerializer.Deserialize<Guardado>(File.ReadAllText(Fichero));
            if (g == null) return c;
            c.Ultimo = g.Ultimo ?? ""; c.Bot = g.Bot ?? ""; c.AvisoMid = g.AvisoMid ?? ""; c.AvisoUrl = g.AvisoUrl ?? "";
            c.AvisoFuncion = g.AvisoFuncion ?? ""; c.AvisoCuando = g.AvisoCuando ?? ""; c.NoSuspender = g.NoSuspender;
        }
        catch { }
        return c;
    }

    public void Guardar()
    {
        Directory.CreateDirectory(Instalador.Carpeta);
        var g = new Guardado(Ultimo, Bot, AvisoMid, AvisoUrl, AvisoFuncion, AvisoCuando, NoSuspender);
        File.WriteAllText(Fichero, JsonSerializer.Serialize(g, new JsonSerializerOptions { WriteIndented = true }));
    }
}

/// <summary>Navegador interno (WebView2) compartido por todas las ventanas, con la sesión guardada en este PC.</summary>
static class Navegador
{
    static Task<CoreWebView2Environment> env;
    public static Task<CoreWebView2Environment> Entorno() => env ??= CoreWebView2Environment.CreateAsync(null,
        Path.Combine(Instalador.Carpeta, "navegador"),
        // Que Telegram siga vivo aunque su ventana esté minimizada o tapada.
        new CoreWebView2EnvironmentOptions("--disable-background-timer-throttling --disable-renderer-backgrounding " +
                                           "--disable-backgrounding-occluded-windows --disable-features=CalculateNativeWinOcclusion"));

    public static string Recurso(string nombre)
    {
        using var s = Assembly.GetExecutingAssembly().GetManifestResourceStream(nombre);
        using var r = new StreamReader(s!, Encoding.UTF8);
        return r.ReadToEnd();
    }

    public static void FaltaWebView2(Exception e) =>
        MessageBox.Show("Falta el componente Microsoft Edge WebView2 en Windows. Instálalo desde\n" +
                        "https://go.microsoft.com/fwlink/p/?LinkId=2124703\n\n(" + e.Message + ")", "EntradasTeatro");
}

/// <summary>Que Windows no suspenda el PC mientras EntradasTeatro está abierta (la pantalla sí puede apagarse).</summary>
static class SinSuspender
{
    [DllImport("kernel32.dll")] static extern uint SetThreadExecutionState(uint flags);
    const uint ES_CONTINUOUS = 0x80000000, ES_SYSTEM_REQUIRED = 0x00000001;
    public static void Poner(bool si) { try { SetThreadExecutionState(si ? ES_CONTINUOUS | ES_SYSTEM_REQUIRED : ES_CONTINUOUS); } catch { } }
}

static class Estilo
{
    public static readonly Color Granate = Color.FromArgb(0x7A, 0x10, 0x27);
    public static readonly Color GranateOscuro = Color.FromArgb(0x4E, 0x0A, 0x19);
    public static readonly Color Gris = Color.FromArgb(0x55, 0x55, 0x55);
    public static readonly Color Verde = Color.FromArgb(0x1E, 0x8E, 0x3E);
    public static readonly Font Normal = new("Segoe UI", 10f);
    public static readonly Font Negrita = new("Segoe UI", 11f, FontStyle.Bold);

    public static Icon Icono()
    {
        try
        {
            using var s = Assembly.GetExecutingAssembly().GetManifestResourceStream("EntradasTeatro.ico");
            return s == null ? SystemIcons.Application : new Icon(s);
        }
        catch { return SystemIcons.Application; }
    }

    public static Button Boton(string texto, Color color, float tam = 10f)
    {
        var b = new Button
        {
            Text = texto, BackColor = color, ForeColor = Color.White, FlatStyle = FlatStyle.Flat,
            Font = new Font("Segoe UI", tam, FontStyle.Bold), Dock = DockStyle.Top, Height = (int)(tam * 4), Cursor = Cursors.Hand,
        };
        b.FlatAppearance.BorderSize = 0;
        return b;
    }
}

/// <summary>Pantalla principal: avisos de Telegram, enlace de la función y botón para entrar a comprar.</summary>
class MainForm : Form
{
    readonly Config cfg = Config.Cargar();
    readonly TextBox enlace = new(), bot = new();
    readonly Label estadoTg = new(), avisoInfo = new();
    readonly NotifyIcon bandeja = new();
    readonly bool oculta;
    TelegramForm telegram;
    bool saliendo;

    public MainForm(string urlInicial, bool oculta)
    {
        this.oculta = oculta;
        Text = "EntradasTeatro";
        Icon = Estilo.Icono();
        Font = Estilo.Normal;
        ClientSize = new Size(460, 700);
        StartPosition = FormStartPosition.CenterScreen;
        BackColor = Color.White;

        var col = new FlowLayoutPanel
        {
            Dock = DockStyle.Fill, FlowDirection = FlowDirection.TopDown, WrapContents = false,
            AutoScroll = true, Padding = new Padding(16),
        };
        Controls.Add(col);
        int ancho = ClientSize.Width - 40;

        Control Add(Control c) { c.Width = ancho; c.Margin = new Padding(0, 4, 0, 4); col.Controls.Add(c); return c; }
        Label Texto(string s, Font f = null, Color? color = null, Label l = null)
        {
            l ??= new Label();
            l.Text = s; l.AutoSize = false; l.Font = f ?? Estilo.Normal; l.ForeColor = color ?? Color.Black;
            l.Height = TextRenderer.MeasureText(s, f ?? Estilo.Normal, new Size(ancho, 0), TextFormatFlags.WordBreak).Height + 4;
            return (Label)Add(l);
        }

        Texto("EntradasTeatro", new Font("Segoe UI", 18f, FontStyle.Bold), Estilo.Granate);
        Texto("Teatre Principal de Castelló · taquilla online del IVC. Recoge sola el enlace del aviso «¡YA A LA VENTA!» de " +
              "Telegram y entra sola a comprar, sin pulsar nada: entra en la función y se para en el plano de butacas (si aún no se " +
              "puede comprar o está agotado, recarga sola cada 4 s). Las butacas y el pago los haces tú.");

        Texto("Avisos de Telegram", Estilo.Negrita);
        Texto("La app vigila el chat de tu bot del teatro en una ventana de Telegram Web. La primera vez inicia sesión en ella " +
              "con el código QR (Telegram del móvil → Ajustes → Dispositivos → Vincular dispositivo).");
        Texto("⏳ Abriendo Telegram…", null, Estilo.Gris, estadoTg);
        estadoTg.Height = 44;
        Texto("Usuario del bot (por si no encuentra el chat solo):");
        bot.PlaceholderText = "@usuario_del_bot";
        bot.Text = cfg.Bot;
        bot.Leave += (s, e) => { cfg.Bot = bot.Text.Trim(); cfg.Guardar(); };
        Add(bot);
        var verTg = (Button)Add(Estilo.Boton("Ver / conectar Telegram", Estilo.Gris));
        verTg.Click += (s, e) => telegram?.Mostrar();
        var inicio = (CheckBox)Add(new CheckBox { Text = "Abrir EntradasTeatro al encender el PC (para no perder avisos)", Checked = Instalador.ArrancaConWindows, Height = 26 });
        inicio.CheckedChanged += (s, e) => Instalador.ArrancarConWindows(inicio.Checked);
        var despierto = (CheckBox)Add(new CheckBox { Text = "Que el PC no se suspenda mientras EntradasTeatro esté abierta (24 h)", Checked = cfg.NoSuspender, Height = 26 });
        despierto.CheckedChanged += (s, e) => { cfg.NoSuspender = despierto.Checked; cfg.Guardar(); SinSuspender.Poner(cfg.NoSuspender); };
        SinSuspender.Poner(cfg.NoSuspender);

        Texto("Tu cuenta de la taquilla (opcional)", Estilo.Negrita);
        Texto("Si tienes cuenta en la taquilla del IVC, inicia sesión una vez: queda guardada en la app.");
        var login = (Button)Add(Estilo.Boton("Abrir la taquilla del Teatre Principal", Estilo.Gris));
        login.Click += (s, e) => Abrir(Config.Home, false);

        Texto("Función", Estilo.Negrita);
        Texto("El enlace del aviso se pone aquí solo. También puedes pegarlo a mano.");
        Texto("", Estilo.Negrita, Estilo.Granate, avisoInfo);
        avisoInfo.Height = 40;
        enlace.PlaceholderText = "Enlace «Comprar» del aviso";
        enlace.Text = urlInicial ?? cfg.Ultimo;
        Add(enlace);
        var pegar = (Button)Add(Estilo.Boton("Pegar enlace", Estilo.Gris));
        pegar.Click += (s, e) =>
        {
            var u = Clipboard.ContainsText() ? Config.BuscarUrl(Clipboard.GetText()) : null;
            if (u != null) enlace.Text = u; else MessageBox.Show("No hay ningún enlace de la taquilla copiado.", "EntradasTeatro");
        };

        var entrar = (Button)Add(Estilo.Boton("ENTRAR A COMPRAR", Estilo.Granate, 13f));
        entrar.Click += (s, e) => Entrar();
        if (cfg.AvisoUrl != "") avisoInfo.Text = "Último aviso: " + QueFuncion();

        // Icono junto al reloj: la app sigue vigilando aunque cierres la ventana.
        bandeja.Icon = Icon;
        bandeja.Text = "EntradasTeatro · vigilando avisos";
        bandeja.Visible = true;
        var menu = new ContextMenuStrip();
        menu.Items.Add("Abrir EntradasTeatro", null, (s, e) => Mostrar());
        menu.Items.Add("Ver Telegram", null, (s, e) => telegram?.Mostrar());
        menu.Items.Add("Salir", null, (s, e) => { saliendo = true; Close(); });
        bandeja.ContextMenuStrip = menu;
        bandeja.DoubleClick += (s, e) => Mostrar();
        bandeja.BalloonTipClicked += (s, e) => Mostrar();  // ya ha entrado sola: no abre otra ventana

        FormClosing += (s, e) =>
        {
            if (saliendo || e.CloseReason == CloseReason.WindowsShutDown) return;
            e.Cancel = true;
            Hide();
            bandeja.ShowBalloonTip(4000, "EntradasTeatro sigue vigilando", "Está junto al reloj. Para cerrarla del todo: botón derecho → Salir.", ToolTipIcon.Info);
        };
        FormClosed += (s, e) => { SinSuspender.Poner(false); bandeja.Visible = false; bandeja.Dispose(); };
        Shown += (s, e) =>
        {
            telegram = new TelegramForm(this, cfg);
            telegram.Arrancar();
            if (urlInicial != null) Abrir(urlInicial, true);
            if (oculta) BeginInvoke(new Action(Hide));
        };
    }

    public void Mostrar()
    {
        Show();
        if (WindowState == FormWindowState.Minimized) WindowState = FormWindowState.Normal;
        TopMost = true; Activate(); TopMost = false;
    }

    /// <summary>Estado de la ventana de Telegram.</summary>
    public void EstadoTelegram(string e)
    {
        (string t, Color c) = e switch
        {
            "ok" => ("✅ Vigilando el chat del bot del teatro: el enlace del aviso se copiará solo.", Estilo.Verde),
            "login" => ("⚠️ Inicia sesión en Telegram: pulsa «Ver / conectar Telegram» y escanea el QR.", Color.Firebrick),
            "buscando" => ("⏳ Buscando el chat del bot del teatro en Telegram… (si no lo encuentra, escribe arriba su @usuario)", Estilo.Gris),
            _ => ("⏳ Abriendo Telegram…", Estilo.Gris),
        };
        estadoTg.Text = t; estadoTg.ForeColor = c;
        if (e == "login" && !oculta) telegram?.Mostrar();
    }

    record Aviso(string enlace, long ts, string mid, string funcion = "", string cuando = "");

    string QueFuncion() => (cfg.AvisoFuncion != "" ? cfg.AvisoFuncion : Config.Funcion(cfg.AvisoUrl))
                           + (cfg.AvisoCuando != "" ? " · " + cfg.AvisoCuando : "");

    /// <summary>Ha llegado el aviso «¡YA A LA VENTA!»: se copia el enlace y se avisa con el botón.</summary>
    public void AvisoRecibido(string json)
    {
        Aviso a;
        try { a = JsonSerializer.Deserialize<Aviso>(json); } catch { return; }
        if (a == null || Config.BuscarUrl(a.enlace) == null || a.mid == cfg.AvisoMid) return;
        cfg.AvisoMid = a.mid; cfg.AvisoUrl = a.enlace;
        cfg.AvisoFuncion = a.funcion ?? ""; cfg.AvisoCuando = a.cuando ?? "";
        cfg.Ultimo = a.enlace;
        cfg.Guardar();
        enlace.Text = a.enlace;
        string que = QueFuncion();
        avisoInfo.Text = "📩 Enlace del aviso: " + que;
        Mostrar();
        bandeja.ShowBalloonTip(15000, "🤖 EntradasTeatro entra sola a comprar", que, ToolTipIcon.Info);
        Task.Run(() =>
        {
            try { for (int i = 0; i < 3; i++) { Console.Beep(1000, 200); Thread.Sleep(100); } }
            catch { System.Media.SystemSounds.Exclamation.Play(); }
        });
        Abrir(a.enlace, true);  // como si pulsaras «ENTRAR A COMPRAR»
    }

    void Entrar()
    {
        Mostrar();
        var u = Config.BuscarUrl(enlace.Text);
        if (u == null) { MessageBox.Show("Aún no ha llegado ningún aviso: pega el enlace «Comprar» del aviso.", "EntradasTeatro"); return; }
        Abrir(u, true);
    }

    void Abrir(string url, bool auto)
    {
        if (auto) { cfg.Ultimo = url; cfg.Guardar(); }
        new BrowserForm(url, auto).Show(this);
    }
}

/// <summary>Ventana de Telegram Web: vigila el chat del bot y pasa el enlace del aviso a la app.</summary>
class TelegramForm : Form
{
    const string Url = "https://web.telegram.org/k/";
    readonly WebView2 web = new() { Dock = DockStyle.Fill };
    readonly MainForm app;
    readonly Config cfg;
    readonly System.Windows.Forms.Timer vigia = new() { Interval = 60000 };
    bool cerrar;

    public TelegramForm(MainForm app, Config cfg)
    {
        this.app = app; this.cfg = cfg;
        Text = "EntradasTeatro · Telegram (no la cierres: vigila los avisos)";
        Icon = Estilo.Icono();
        ClientSize = new Size(900, 720);
        ShowInTaskbar = false;
        Controls.Add(web);
        FormClosing += (s, e) => { if (!cerrar && e.CloseReason == CloseReason.UserClosing) { e.Cancel = true; WindowState = FormWindowState.Minimized; Hide(); } };
        app.FormClosed += (s, e) => { cerrar = true; Close(); };
    }

    public void Mostrar()
    {
        ShowInTaskbar = true;
        Show();
        if (WindowState == FormWindowState.Minimized) WindowState = FormWindowState.Normal;
        Activate();
    }

    string Bot()
    {
        string b = (cfg.Bot ?? "").Trim().TrimStart('@');
        return Regex.IsMatch(b, @"^[A-Za-z0-9_]{5,}$") ? "@" + b : "";
    }

    /// <summary>Crea la ventana (escondida) y carga Telegram Web.</summary>
    public async void Arrancar()
    {
        // La ventana tiene que existir para que funcione el navegador, pero no estorba: queda minimizada y oculta.
        WindowState = FormWindowState.Minimized;
        Show();
        Hide();
        try
        {
            await web.EnsureCoreWebView2Async(await Navegador.Entorno());
        }
        catch (Exception e) { Navegador.FaltaWebView2(e); return; }
        var cw = web.CoreWebView2;
        cw.Settings.IsStatusBarEnabled = false;
        await cw.AddScriptToExecuteOnDocumentCreatedAsync("window.__teatroBot=" + JsonSerializer.Serialize(Bot()) + ";");
        await cw.AddScriptToExecuteOnDocumentCreatedAsync(Navegador.Recurso("telegram.js"));
        cw.WebMessageReceived += (s, e) =>
        {
            string m = e.TryGetWebMessageAsString() ?? "";
            if (m.StartsWith("tg:")) app.EstadoTelegram(m[3..]);
            else if (m.StartsWith("aviso:")) app.AvisoRecibido(m[6..]);
        };
        cw.NewWindowRequested += (s, e) =>
        {
            e.Handled = true;   // los enlaces del chat se abren en tu navegador normal
            try { Process.Start(new ProcessStartInfo(e.Uri) { UseShellExecute = true }); } catch { }
        };
        cw.ProcessFailed += (s, e) => { try { cw.Reload(); } catch { } };
        cw.Navigate(Bot() == "" ? Url : Url + "#" + Bot());
        // Si Telegram Web se queda colgado, se recarga solo.
        vigia.Tick += async (s, e) =>
        {
            try
            {
                string r = await cw.ExecuteScriptAsync("window.__entradasTeatro ? 1 : 0");
                if (r != "1") cw.Navigate(Url);
            }
            catch { }
        };
        vigia.Start();
    }
}

/// <summary>Navegador de la app: entra en la función y se para en el plano de butacas.</summary>
class BrowserForm : Form
{
    const int TickMs = 300, RecargaMs = 4000;
    readonly WebView2 web = new() { Dock = DockStyle.Fill };
    readonly Label estado = new() { Dock = DockStyle.Fill, ForeColor = Color.White, Font = new Font("Segoe UI", 11f), TextAlign = ContentAlignment.MiddleLeft, Padding = new Padding(10, 0, 0, 0) };
    readonly Button parar = new() { Dock = DockStyle.Right, Width = 110, FlatStyle = FlatStyle.Flat, ForeColor = Color.White, BackColor = Estilo.Granate, Font = new Font("Segoe UI", 10f, FontStyle.Bold) };
    readonly System.Windows.Forms.Timer timer = new() { Interval = TickMs };
    readonly Stopwatch reloj = new();
    readonly string url;
    readonly string script;
    bool auto, listo, cargando, ocupado;
    int recargas;
    long ultimaCarga;

    public BrowserForm(string url, bool auto)
    {
        this.url = url; this.auto = auto;
        script = Navegador.Recurso("auto.js");
        Text = "EntradasTeatro · Taquilla";
        Icon = Estilo.Icono();
        WindowState = FormWindowState.Maximized;

        var barra = new Panel { Dock = DockStyle.Top, Height = 46, BackColor = Estilo.GranateOscuro };
        barra.Controls.Add(estado);
        barra.Controls.Add(parar);
        Controls.Add(web);
        Controls.Add(barra);
        parar.FlatAppearance.BorderSize = 0;
        parar.Click += (s, e) => { if (this.auto && !listo) Detener("⏸ Automático parado: sigue tú"); else Close(); };
        timer.Tick += async (s, e) => await Tick();
        FormClosed += (s, e) => { timer.Stop(); web.Dispose(); };
        reloj.Start();
        Poner(auto ? "🤖 Abriendo la función…" : "Taquilla del IVC", false);
        Load += async (s, e) => await Iniciar();
    }

    async Task Iniciar()
    {
        try
        {
            await web.EnsureCoreWebView2Async(await Navegador.Entorno());
        }
        catch (Exception e)
        {
            Navegador.FaltaWebView2(e);
            Close();
            return;
        }
        var cw = web.CoreWebView2;
        cw.Settings.IsStatusBarEnabled = false;
        // Puente para el script (en Android es la interfaz «TEATRO»).
        await cw.AddScriptToExecuteOnDocumentCreatedAsync(
            "window.TEATRO={listo:function(n){chrome.webview.postMessage('listo:'+n)}};");
        cw.WebMessageReceived += (s, e) => Mensaje(e.TryGetWebMessageAsString());
        cw.NewWindowRequested += (s, e) => { e.Handled = true; cw.Navigate(e.Uri); };
        cw.NavigationStarting += (s, e) => cargando = true;
        cw.NavigationCompleted += (s, e) => { cargando = false; ultimaCarga = reloj.ElapsedMilliseconds; };
        cw.Navigate(url);
        if (auto) timer.Start();
    }

    async Task Tick()
    {
        if (!auto || listo || ocupado || web.CoreWebView2 == null) return;
        ocupado = true;
        try
        {
            string r = await web.CoreWebView2.ExecuteScriptAsync(script + "({})");
            Reaccionar((r ?? "").Trim('"'));
        }
        catch { }
        finally { ocupado = false; }
    }

    void Recargar()
    {
        if (!cargando && reloj.ElapsedMilliseconds - ultimaCarga > RecargaMs) { cargando = true; recargas++; web.CoreWebView2.Reload(); }
    }

    void Reaccionar(string r)
    {
        string n = recargas > 0 ? $" ({recargas})" : "";
        switch (r)
        {
            case "sinventa": Poner("⏳ Aún no se puede comprar: recargo cada 4 s" + n, false); Recargar(); break;
            case "agotado": Poner("🔴 Agotado ahora mismo: recargo cada 4 s por si se libera alguna butaca" + n, false); Recargar(); break;
            case "siguiente": case "dia": Poner("👆 Entrando en la sesión…", false); break;
        }
    }

    void Mensaje(string m)
    {
        if (m == null || !m.StartsWith("listo:") || listo) return;
        listo = true;
        timer.Stop();
        Poner($"✅ Plano abierto en {reloj.ElapsedMilliseconds / 1000.0:0.0} s · {m[6..]} libres. ELIGE TUS BUTACAS Y PAGA", true);
        Avisar();
    }

    void Poner(string s, bool ok)
    {
        estado.Text = s;
        estado.BackColor = ok ? Estilo.Verde : Color.Transparent;
        parar.Text = auto && !listo ? "Parar" : "Cerrar";
    }

    void Detener(string s)
    {
        auto = false;
        timer.Stop();
        Poner(s, false);
    }

    [DllImport("user32.dll")] static extern bool FlashWindow(IntPtr hwnd, bool invert);

    void Avisar()
    {
        try
        {
            if (WindowState == FormWindowState.Minimized) WindowState = FormWindowState.Maximized;
            TopMost = true; Activate(); TopMost = false;
            FlashWindow(Handle, true);
        }
        catch { }
        Task.Run(() =>
        {
            try { for (int i = 0; i < 3; i++) { Console.Beep(1200, 250); Thread.Sleep(120); } }
            catch { System.Media.SystemSounds.Exclamation.Play(); }
        });
    }
}
