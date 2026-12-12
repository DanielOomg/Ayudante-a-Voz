using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.IO;
using System.Media;
using System.Reflection;
using System.Text;
using System.Threading;
using System.Web.Script.Serialization;
using System.Windows.Forms;
using Microsoft.Win32;

namespace AsistenteVozApp
{
    internal sealed class HiddenHostForm : Form
    {
        public HiddenHostForm()
        {
            ShowInTaskbar = false;
            WindowState = FormWindowState.Minimized;
            FormBorderStyle = FormBorderStyle.FixedToolWindow;
            Opacity = 0;
        }

        protected override CreateParams CreateParams
        {
            get
            {
                var cp = base.CreateParams;
                cp.ExStyle |= 0x80; // WS_EX_TOOLWINDOW
                return cp;
            }
        }
    }

    internal static class Program
    {
        private const string RunRegistryPath = @"Software\Microsoft\Windows\CurrentVersion\Run";
        private const string RunValueName = "AsistenteVoz";
        private const string MutexName = "Antigravity_AsistenteVoz_SingleInstance";

        [STAThread]
        private static void Main()
        {
            bool createdNew;
            using (var mutex = new Mutex(true, MutexName, out createdNew))
            {
                if (!createdNew)
                {
                    MessageBox.Show(
                        "El Asistente de Voz ya está ejecutándose en la bandeja del sistema (junto al reloj).",
                        "Asistente de Voz",
                        MessageBoxButtons.OK,
                        MessageBoxIcon.Information
                    );
                    return;
                }

                Application.EnableVisualStyles();
                Application.SetCompatibleTextRenderingDefault(false);
                Application.Run(new TrayAssistantContext());
            }
        }

        private sealed class TrayAssistantContext : ApplicationContext
        {
            private string _baseDir;
            private string _pythonPath;
            private string _scriptPath;
            private string _configPath;
            private string _lastDiagnostic;

            private readonly HiddenHostForm _uiHost;
            private readonly NotifyIcon _trayIcon;
            private readonly Icon _activeIcon;
            private readonly Icon _pausedIcon;
            private readonly byte[] _chimeWav;

            private readonly ToolStripMenuItem _statusItem;
            private readonly ToolStripMenuItem _pauseItem;
            private readonly ToolStripMenuItem _voiceItem;
            private readonly ToolStripMenuItem _startupItem;
            private readonly ContextMenuStrip _menu;

            private readonly JavaScriptSerializer _json = new JavaScriptSerializer();
            private readonly object _procLock = new object();
            private readonly object _speechLock = new object();

            private Process _worker;
            private Thread _readerThread;
            private object _sapiVoice;
            private Type _sapiType;

            private volatile bool _shuttingDown;
            private volatile bool _paused;
            private volatile bool _voiceEnabled = true;
            private volatile bool _soundEnabled = true;
            private bool _announcedReady;
            private int _shortcutCount;

            public TrayAssistantContext()
            {
                ResolveEnginePaths();

                _uiHost = new HiddenHostForm();
                var unusedHandle = _uiHost.Handle;

                _activeIcon = CreateTrayIcon(Color.FromArgb(14, 165, 233), false);
                _pausedIcon = CreateTrayIcon(Color.FromArgb(120, 125, 135), true);
                _chimeWav = BuildSoftChimeWav();

                InitSapiVoice();

                _statusItem = new ToolStripMenuItem("Iniciando motor de voz...") { Enabled = false };
                _statusItem.Click += OnStatusClick;
                _pauseItem = new ToolStripMenuItem("Pausar escucha", null, OnTogglePause);
                var testVoiceItem = new ToolStripMenuItem("Probar voz", null, OnTestVoice);
                _voiceItem = new ToolStripMenuItem("Respuestas por voz", null, OnToggleVoice) { Checked = true };

                var editItem = new ToolStripMenuItem("Editar comandos (atajos.json)", null, OnEditConfig);
                var reloadItem = new ToolStripMenuItem("Recargar comandos", null, OnReloadConfig);
                var openFolderItem = new ToolStripMenuItem("Abrir carpeta", null, OnOpenFolder);

                _startupItem = new ToolStripMenuItem("Iniciar con Windows", null, OnToggleStartup)
                {
                    Checked = IsStartupEnabled()
                };
                var exitItem = new ToolStripMenuItem("Salir", null, OnExit);

                _menu = new ContextMenuStrip();
                _menu.Items.AddRange(new ToolStripItem[]
                {
                    _statusItem,
                    new ToolStripSeparator(),
                    _pauseItem,
                    testVoiceItem,
                    _voiceItem,
                    new ToolStripSeparator(),
                    editItem,
                    reloadItem,
                    openFolderItem,
                    new ToolStripSeparator(),
                    _startupItem,
                    exitItem
                });

                _trayIcon = new NotifyIcon
                {
                    Icon = _activeIcon,
                    Text = "Asistente de Voz — Iniciando...",
                    ContextMenuStrip = _menu,
                    Visible = true
                };
                _trayIcon.BalloonTipClicked += OnStatusClick;

                _trayIcon.MouseUp += (s, e) =>
                {
                    if (e.Button == MouseButtons.Left)
                    {
                        var mi = typeof(NotifyIcon).GetMethod("ShowContextMenu", BindingFlags.Instance | BindingFlags.NonPublic);
                        if (mi != null) mi.Invoke(_trayIcon, null);
                    }
                };

                SystemEvents.SessionEnding += (s, e) => ShutdownWorker();
                Application.ApplicationExit += (s, e) => ShutdownWorker();

                StartWorker();
            }

            private void InitSapiVoice()
            {
                try
                {
                    _sapiType = Type.GetTypeFromProgID("SAPI.SpVoice");
                    if (_sapiType == null) return;
                    _sapiVoice = Activator.CreateInstance(_sapiType);

                    object voices = _sapiType.InvokeMember("GetVoices", BindingFlags.InvokeMethod, null, _sapiVoice, null);
                    int count = (int)voices.GetType().InvokeMember("Count", BindingFlags.GetProperty, null, voices, null);
                    for (int i = 0; i < count; i++)
                    {
                        object voice = voices.GetType().InvokeMember("Item", BindingFlags.InvokeMethod, null, voices, new object[] { i });
                        string desc = voices.GetType().InvokeMember("GetDescription", BindingFlags.InvokeMethod, null, voice, null) as string;
                        if (!string.IsNullOrEmpty(desc) && desc.IndexOf("Spanish", StringComparison.OrdinalIgnoreCase) >= 0)
                        {
                            _sapiType.InvokeMember("Voice", BindingFlags.SetProperty, null, _sapiVoice, new object[] { voice });
                            break;
                        }
                    }

                    _sapiType.InvokeMember("Rate", BindingFlags.SetProperty, null, _sapiVoice, new object[] { 1 });
                    _sapiType.InvokeMember("Volume", BindingFlags.SetProperty, null, _sapiVoice, new object[] { 95 });
                }
                catch
                {
                    _sapiVoice = null;
                }
            }

            private void PlayChime()
            {
                if (!_soundEnabled || _chimeWav == null) return;
                ThreadPool.QueueUserWorkItem(_ =>
                {
                    try
                    {
                        using (var ms = new MemoryStream(_chimeWav))
                        using (var player = new SoundPlayer(ms))
                        {
                            player.PlaySync();
                        }
                    }
                    catch
                    {
                    }
                });
            }

            private void Speak(string text)
            {
                if (!_voiceEnabled || string.IsNullOrWhiteSpace(text)) return;
                lock (_speechLock)
                {
                    try
                    {
                        if (_sapiVoice != null && _sapiType != null)
                        {
                            // 3 = SVSFlagsAsync (1) | SVSFPurgeBeforeSpeak (2)
                            _sapiType.InvokeMember("Speak", BindingFlags.InvokeMethod, null, _sapiVoice, new object[] { text, 3 });
                        }
                    }
                    catch
                    {
                    }
                }
            }

            private static List<string> GetCandidateEngineDirs()
            {
                var dirs = new List<string>();
                string appBase = (AppDomain.CurrentDomain.BaseDirectory ?? string.Empty).TrimEnd('\\');
                AddUniqueDir(dirs, appBase);
                if (!string.IsNullOrEmpty(appBase))
                {
                    AddUniqueDir(dirs, Path.Combine(appBase, "atajos-voz"));
                }

                try
                {
                    string desktop = Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory);
                    if (!string.IsNullOrEmpty(desktop))
                    {
                        AddUniqueDir(dirs, Path.Combine(desktop, "atajos-voz"));
                    }
                }
                catch
                {
                }

                AddUniqueDir(dirs, @"C:\Users\danie\Desktop\atajos-voz");
                return dirs;
            }

            private static void AddUniqueDir(List<string> dirs, string candidate)
            {
                if (string.IsNullOrWhiteSpace(candidate)) return;
                string normalized = candidate.TrimEnd('\\');
                for (int i = 0; i < dirs.Count; i++)
                {
                    if (string.Equals(dirs[i], normalized, StringComparison.OrdinalIgnoreCase)) return;
                }
                dirs.Add(normalized);
            }

            private static string FindVenvPython(string dir)
            {
                string pythonW = Path.Combine(dir, @".venv\Scripts\pythonw.exe");
                if (File.Exists(pythonW)) return pythonW;
                string python = Path.Combine(dir, @".venv\Scripts\python.exe");
                if (File.Exists(python)) return python;
                return null;
            }

            private static string FindPythonInPath()
            {
                string[] names = new[] { "pythonw.exe", "python.exe" };
                string pathEnv = Environment.GetEnvironmentVariable("PATH") ?? string.Empty;
                string[] pathDirs = pathEnv.Split(Path.PathSeparator);
                string storeAliasFallback = null;

                for (int n = 0; n < names.Length; n++)
                {
                    for (int i = 0; i < pathDirs.Length; i++)
                    {
                        string raw = pathDirs[i].Trim().Trim('"');
                        if (string.IsNullOrEmpty(raw)) continue;
                        try
                        {
                            string candidate = Path.Combine(raw, names[n]);
                            if (!File.Exists(candidate)) continue;
                            if (candidate.IndexOf(@"\Microsoft\WindowsApps\", StringComparison.OrdinalIgnoreCase) >= 0)
                            {
                                if (storeAliasFallback == null) storeAliasFallback = candidate;
                                continue;
                            }
                            return candidate;
                        }
                        catch
                        {
                        }
                    }
                }
                return storeAliasFallback;
            }

            private bool ResolveEnginePaths()
            {
                List<string> candidates = GetCandidateEngineDirs();
                string selectedDir = null;
                string selectedPython = null;
                string scriptOnlyDir = null;

                for (int i = 0; i < candidates.Count; i++)
                {
                    string dir = candidates[i];
                    string script = Path.Combine(dir, "atajos_voz.py");
                    if (!File.Exists(script)) continue;

                    if (scriptOnlyDir == null) scriptOnlyDir = dir;

                    string venvPython = FindVenvPython(dir);
                    if (!string.IsNullOrEmpty(venvPython))
                    {
                        selectedDir = dir;
                        selectedPython = venvPython;
                        break;
                    }
                }

                if (selectedDir == null && scriptOnlyDir != null)
                {
                    string pathPython = FindPythonInPath();
                    if (!string.IsNullOrEmpty(pathPython))
                    {
                        selectedDir = scriptOnlyDir;
                        selectedPython = pathPython;
                    }
                }

                if (selectedDir != null && selectedPython != null)
                {
                    _baseDir = selectedDir;
                    _pythonPath = selectedPython;
                    _scriptPath = Path.Combine(selectedDir, "atajos_voz.py");
                    _configPath = Path.Combine(selectedDir, "atajos.json");
                    _lastDiagnostic = null;
                    return true;
                }

                _baseDir = scriptOnlyDir ?? (candidates.Count > 0 ? candidates[0] : AppDomain.CurrentDomain.BaseDirectory.TrimEnd('\\'));
                _scriptPath = Path.Combine(_baseDir, "atajos_voz.py");
                _configPath = Path.Combine(_baseDir, "atajos.json");
                _pythonPath = Path.Combine(_baseDir, @".venv\Scripts\pythonw.exe");

                var sb = new StringBuilder();
                if (scriptOnlyDir == null)
                {
                    sb.Append("No se encontró atajos_voz.py ni .venv en: ");
                }
                else
                {
                    sb.Append("Se encontró atajos_voz.py en ").Append(scriptOnlyDir)
                      .Append(", pero falta .venv\\Scripts\\pythonw.exe (o python.exe en PATH). Buscado en: ");
                }
                sb.Append(string.Join(" | ", candidates.ToArray()));
                _lastDiagnostic = sb.ToString();
                return false;
            }

            private void OnStatusClick(object sender, EventArgs e)
            {
                if (!string.IsNullOrEmpty(_lastDiagnostic))
                {
                    MessageBox.Show(
                        _lastDiagnostic,
                        "Asistente de Voz — Diagnóstico de rutas",
                        MessageBoxButtons.OK,
                        MessageBoxIcon.Error
                    );
                }
            }

            private void StartWorker()
            {
                if (!ResolveEnginePaths())
                {
                    UpdateStatus("Error: faltan archivos del motor", true);
                    ShowBalloon("Asistente de Voz — Faltan archivos", _lastDiagnostic, ToolTipIcon.Error);
                    return;
                }

                var psi = new ProcessStartInfo
                {
                    FileName = _pythonPath,
                    Arguments = "-u \"" + _scriptPath + "\" --daemon",
                    WorkingDirectory = _baseDir,
                    UseShellExecute = false,
                    CreateNoWindow = true,
                    RedirectStandardInput = true,
                    RedirectStandardOutput = true,
                    RedirectStandardError = true,
                    StandardOutputEncoding = Encoding.UTF8,
                    StandardErrorEncoding = Encoding.UTF8
                };

                var proc = new Process { StartInfo = psi, EnableRaisingEvents = true };
                proc.Exited += (s, e) =>
                {
                    if (_shuttingDown) return;
                    InvokeUi(() => UpdateStatus("Motor detenido (clic en Recargar)", true));
                };

                try
                {
                    proc.Start();
                }
                catch (Exception ex)
                {
                    _lastDiagnostic = "Error al iniciar " + _pythonPath + " con " + _scriptPath + ": " + ex.Message;
                    UpdateStatus("Error: no pudo iniciar Python", true);
                    ShowBalloon("Asistente de Voz — Error de inicio", _lastDiagnostic, ToolTipIcon.Error);
                    proc.Dispose();
                    return;
                }

                lock (_procLock)
                {
                    _worker = proc;
                }

                _readerThread = new Thread(() => ReadWorkerOutput(proc))
                {
                    IsBackground = true
                };
                _readerThread.Start();

                new Thread(() =>
                {
                    try
                    {
                        while (!proc.StandardError.EndOfStream)
                        {
                            proc.StandardError.ReadLine();
                        }
                    }
                    catch
                    {
                    }
                }) { IsBackground = true }.Start();
            }

            private void ReadWorkerOutput(Process proc)
            {
                try
                {
                    string line;
                    while (!_shuttingDown && (line = proc.StandardOutput.ReadLine()) != null)
                    {
                        line = line.Trim();
                        if (line.Length == 0) continue;

                        Dictionary<string, object> msg;
                        try
                        {
                            msg = _json.Deserialize<Dictionary<string, object>>(line);
                        }
                        catch
                        {
                            continue;
                        }

                        if (msg != null)
                        {
                            InvokeUi(() => HandleEvent(msg));
                        }
                    }
                }
                catch
                {
                }
            }

            private void HandleEvent(Dictionary<string, object> msg)
            {
                string tipo = GetString(msg, "tipo");

                if (tipo == "estado")
                {
                    string estado = GetString(msg, "estado");
                    if (estado == "listo")
                    {
                        _shortcutCount = GetInt(msg, "atajos", _shortcutCount);
                        SyncAudioPrefs(msg);
                        UpdateStatus("Activo (" + _shortcutCount + " comandos)", false);

                        if (!_announcedReady)
                        {
                            _announcedReady = true;
                            ShowBalloon("Asistente de Voz activo", "Escuchando en segundo plano (" + _shortcutCount + " comandos). Di por ejemplo: \"Abre Opera\".", ToolTipIcon.Info);
                            PlayChime();
                            Speak("Asistente de voz activo");
                        }
                    }
                    else if (estado == "cargando")
                    {
                        UpdateStatus("Cargando modelo de voz...", false);
                    }
                }
                else if (tipo == "recargado")
                {
                    _shortcutCount = GetInt(msg, "atajos", _shortcutCount);
                    SyncAudioPrefs(msg);
                    UpdateStatus(_paused ? "En pausa" : "Activo (" + _shortcutCount + " comandos)", _paused);
                    ShowBalloon("Asistente de Voz", "Comandos actualizados (" + _shortcutCount + " atajos).", ToolTipIcon.Info);
                }
                else if (tipo == "comando" || tipo == "saludo")
                {
                    string respuesta = GetString(msg, "respuesta");
                    PlayChime();
                    if (!string.IsNullOrEmpty(respuesta))
                    {
                        Speak(respuesta);
                    }
                }
                else if (tipo == "pausa")
                {
                    _paused = GetBool(msg, "pausado", _paused);
                    _pauseItem.Text = _paused ? "Reanudar escucha" : "Pausar escucha";
                    UpdateStatus(_paused ? "En pausa" : "Activo (" + _shortcutCount + " comandos)", _paused);
                }
                else if (tipo == "error")
                {
                    string mensaje = GetString(msg, "mensaje");
                    UpdateStatus("Error en motor de voz", true);
                    ShowBalloon("Error en Asistente de Voz", mensaje, ToolTipIcon.Error);
                }
            }

            private void SyncAudioPrefs(Dictionary<string, object> msg)
            {
                if (msg.ContainsKey("voz_respuesta"))
                {
                    _voiceEnabled = GetBool(msg, "voz_respuesta", true);
                    _voiceItem.Checked = _voiceEnabled;
                }
                if (msg.ContainsKey("sonido_confirmacion"))
                {
                    _soundEnabled = GetBool(msg, "sonido_confirmacion", true);
                }
            }

            private void UpdateStatus(string text, bool pausedOrError)
            {
                _statusItem.Text = "Estado: " + text;
                _statusItem.Enabled = !string.IsNullOrEmpty(_lastDiagnostic);
                _trayIcon.Icon = pausedOrError ? _pausedIcon : _activeIcon;
                string tooltip = "Asistente de Voz — " + text;
                _trayIcon.Text = tooltip.Length > 63 ? tooltip.Substring(0, 63) : tooltip;
            }

            private void ShowBalloon(string title, string text, ToolTipIcon icon)
            {
                _trayIcon.ShowBalloonTip(2500, title, text, icon);
            }

            private void SendCommand(string command)
            {
                lock (_procLock)
                {
                    try
                    {
                        if (_worker != null && !_worker.HasExited)
                        {
                            _worker.StandardInput.WriteLine(command);
                            _worker.StandardInput.Flush();
                        }
                    }
                    catch
                    {
                    }
                }
            }

            private void OnTogglePause(object sender, EventArgs e)
            {
                if (_paused)
                {
                    SendCommand("RESUME");
                    PlayChime();
                    Speak("Escucha reanudada");
                }
                else
                {
                    SendCommand("PAUSE");
                    Speak("Escucha en pausa");
                }
            }

            private void OnTestVoice(object sender, EventArgs e)
            {
                PlayChime();
                bool prev = _voiceEnabled;
                _voiceEnabled = true;
                Speak("Asistente de voz activo y listo");
                _voiceEnabled = prev;
            }

            private void OnToggleVoice(object sender, EventArgs e)
            {
                _voiceEnabled = !_voiceEnabled;
                _voiceItem.Checked = _voiceEnabled;
                if (_voiceEnabled)
                {
                    PlayChime();
                    Speak("Respuestas de voz activadas");
                }
            }

            private void OnEditConfig(object sender, EventArgs e)
            {
                try
                {
                    Process.Start("notepad.exe", "\"" + _configPath + "\"");
                }
                catch (Exception ex)
                {
                    MessageBox.Show("No se pudo abrir atajos.json: " + ex.Message, "Asistente de Voz", MessageBoxButtons.OK, MessageBoxIcon.Warning);
                }
            }

            private void OnReloadConfig(object sender, EventArgs e)
            {
                lock (_procLock)
                {
                    if (_worker == null || _worker.HasExited)
                    {
                        _announcedReady = false;
                        StartWorker();
                        return;
                    }
                }
                SendCommand("RELOAD");
            }

            private void OnOpenFolder(object sender, EventArgs e)
            {
                try
                {
                    Process.Start("explorer.exe", "\"" + _baseDir + "\"");
                }
                catch
                {
                }
            }

            private void OnToggleStartup(object sender, EventArgs e)
            {
                bool target = !_startupItem.Checked;
                try
                {
                    using (var key = Registry.CurrentUser.CreateSubKey(RunRegistryPath))
                    {
                        if (key != null)
                        {
                            if (target)
                            {
                                key.SetValue(RunValueName, "\"" + Application.ExecutablePath + "\"");
                            }
                            else
                            {
                                key.DeleteValue(RunValueName, false);
                            }
                        }
                    }
                    _startupItem.Checked = target;
                    ShowBalloon(
                        "Asistente de Voz",
                        target ? "Se iniciará automáticamente al encender el PC." : "Inicio automático con Windows desactivado.",
                        ToolTipIcon.Info
                    );
                }
                catch (Exception ex)
                {
                    MessageBox.Show("No se pudo cambiar el inicio automático: " + ex.Message, "Asistente de Voz", MessageBoxButtons.OK, MessageBoxIcon.Warning);
                }
            }

            private static bool IsStartupEnabled()
            {
                try
                {
                    using (var key = Registry.CurrentUser.OpenSubKey(RunRegistryPath, false))
                    {
                        return key != null && key.GetValue(RunValueName) != null;
                    }
                }
                catch
                {
                    return false;
                }
            }

            private void OnExit(object sender, EventArgs e)
            {
                _shuttingDown = true;
                ShutdownWorker();
                _trayIcon.Visible = false;
                _trayIcon.Dispose();
                _activeIcon.Dispose();
                _pausedIcon.Dispose();
                _uiHost.Dispose();
                ExitThread();
            }

            private void ShutdownWorker()
            {
                _shuttingDown = true;
                lock (_procLock)
                {
                    if (_worker != null)
                    {
                        try
                        {
                            if (!_worker.HasExited)
                            {
                                _worker.StandardInput.WriteLine("QUIT");
                                _worker.StandardInput.Flush();
                                if (!_worker.WaitForExit(1200))
                                {
                                    KillProcessTree(_worker);
                                }
                            }
                        }
                        catch
                        {
                            KillProcessTree(_worker);
                        }
                        _worker.Dispose();
                        _worker = null;
                    }
                }
            }

            private static void KillProcessTree(Process proc)
            {
                if (proc == null) return;
                try
                {
                    if (proc.HasExited) return;
                }
                catch
                {
                    return;
                }

                try
                {
                    int pid = proc.Id;
                    var tk = new ProcessStartInfo
                    {
                        FileName = "taskkill.exe",
                        Arguments = "/PID " + pid + " /T /F",
                        UseShellExecute = false,
                        CreateNoWindow = true,
                        RedirectStandardOutput = true,
                        RedirectStandardError = true
                    };
                    using (var killer = Process.Start(tk))
                    {
                        if (killer != null) killer.WaitForExit(2000);
                    }
                }
                catch
                {
                }

                try
                {
                    if (!proc.HasExited)
                    {
                        proc.Kill();
                    }
                }
                catch
                {
                }
            }

            private void InvokeUi(Action action)
            {
                try
                {
                    if (!_uiHost.IsDisposed && _uiHost.IsHandleCreated)
                    {
                        _uiHost.BeginInvoke(action);
                    }
                }
                catch
                {
                }
            }

            private static string GetString(Dictionary<string, object> dict, string key)
            {
                object val;
                return dict.TryGetValue(key, out val) && val != null ? val.ToString() : string.Empty;
            }

            private static int GetInt(Dictionary<string, object> dict, string key, int fallback)
            {
                object val;
                int parsed;
                if (dict.TryGetValue(key, out val) && val != null && int.TryParse(val.ToString(), out parsed))
                {
                    return parsed;
                }
                return fallback;
            }

            private static bool GetBool(Dictionary<string, object> dict, string key, bool fallback)
            {
                object val;
                bool parsed;
                if (dict.TryGetValue(key, out val) && val != null && bool.TryParse(val.ToString(), out parsed))
                {
                    return parsed;
                }
                return fallback;
            }

            private static Icon CreateTrayIcon(Color accentColor, bool paused)
            {
                using (var bmp = new Bitmap(32, 32))
                using (var g = Graphics.FromImage(bmp))
                {
                    g.SmoothingMode = SmoothingMode.AntiAlias;
                    g.Clear(Color.Transparent);

                    using (var bgBrush = new SolidBrush(accentColor))
                    {
                        g.FillEllipse(bgBrush, 2, 2, 28, 28);
                    }

                    using (var pen = new Pen(Color.White, 2.4f) { StartCap = LineCap.Round, EndCap = LineCap.Round })
                    using (var whiteBrush = new SolidBrush(Color.White))
                    {
                        if (paused)
                        {
                            g.FillRectangle(whiteBrush, 11, 10, 3.5f, 12);
                            g.FillRectangle(whiteBrush, 17.5f, 10, 3.5f, 12);
                        }
                        else
                        {
                            // Microphone capsule + stand
                            g.FillRectangle(whiteBrush, 13, 8, 6, 10);
                            g.FillEllipse(whiteBrush, 13, 6.5f, 6, 4);
                            g.FillEllipse(whiteBrush, 13, 15.5f, 6, 4);
                            g.DrawArc(pen, 10, 12, 12, 10, 0, 180);
                            g.DrawLine(pen, 16, 22, 16, 25);
                            g.DrawLine(pen, 12.5f, 25, 19.5f, 25);
                        }
                    }

                    return Icon.FromHandle(bmp.GetHicon());
                }
            }

            private static byte[] BuildSoftChimeWav()
            {
                const int sampleRate = 22050;
                double[] freqs = { 587.33, 880.0 };
                int noteSamples = (int)(sampleRate * 0.08);
                int totalSamples = noteSamples * freqs.Length;
                int dataSize = totalSamples * 2;

                using (var ms = new MemoryStream(44 + dataSize))
                using (var bw = new BinaryWriter(ms))
                {
                    bw.Write(Encoding.ASCII.GetBytes("RIFF"));
                    bw.Write(36 + dataSize);
                    bw.Write(Encoding.ASCII.GetBytes("WAVE"));
                    bw.Write(Encoding.ASCII.GetBytes("fmt "));
                    bw.Write(16);
                    bw.Write((short)1);
                    bw.Write((short)1);
                    bw.Write(sampleRate);
                    bw.Write(sampleRate * 2);
                    bw.Write((short)2);
                    bw.Write((short)16);
                    bw.Write(Encoding.ASCII.GetBytes("data"));
                    bw.Write(dataSize);

                    for (int n = 0; n < freqs.Length; n++)
                    {
                        double f = freqs[n];
                        for (int i = 0; i < noteSamples; i++)
                        {
                            double t = (double)i / sampleRate;
                            double env = Math.Sin(Math.PI * i / noteSamples);
                            short sample = (short)(Math.Sin(2.0 * Math.PI * f * t) * env * 4500);
                            bw.Write(sample);
                        }
                    }
                    bw.Flush();
                    return ms.ToArray();
                }
            }
        }
    }
}
