using System.Collections.ObjectModel;
using System.IO;
using System.Runtime.InteropServices;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Interop;
using System.Windows.Media;
using System.Windows.Threading;
using GemWindows.Core;

namespace GemWindows.UI;

public partial class MainWindow : Window
{
    [DllImport("dwmapi.dll", PreserveSig = true)]
    private static extern int DwmSetWindowAttribute(IntPtr hwnd, int attr, ref int attrValue, int attrSize);

    private const int DWMWA_USE_IMMERSIVE_DARK_MODE = 20;

    public GemSessionStore Session { get; }
    public CustomModelsStore ModelsStore { get; }
    public string ActiveTarget { get; set; } = "demo/gemini-3.5-flash-lite";
    public string[] ActiveScouts { get; set; } = { "demo/gemma4:e4b", "demo/qwen3-coder:30b", "demo/gpt-oss:20b" };

    private readonly ObservableCollection<GemEvent> _blueItems = new();
    private readonly ObservableCollection<GemEvent> _pinkItems = new();
    private readonly List<ConPtyTerminal> _terminals = new();
    private readonly DispatcherTimer _pollTimer;
    private List<GemEvent> _allEvents = new();
    private int _orderIndex;

    public MainWindow()
    {
        InitializeComponent();
        Session = new GemSessionStore();
        ModelsStore = new CustomModelsStore();
        BlueList.ItemsSource = _blueItems;
        PinkList.ItemsSource = _pinkItems;

        SourceInitialized += (_, _) => ApplyDarkTitleBar();
        Closed += (_, _) =>
        {
            _pollTimer?.Stop();
            foreach (var t in _terminals) t.Dispose();
            Session.Dispose();
        };

        AddTerminalTab();
        UpdatePinkDetailSummary();
        RefreshEvents();
        _ = RefreshModelsAsync();

        _pollTimer = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(350) };
        _pollTimer.Tick += (_, _) => RefreshEvents();
        _pollTimer.Start();
    }

    private void ApplyDarkTitleBar()
    {
        try
        {
            IntPtr hwnd = new WindowInteropHelper(this).Handle;
            int dark = App.IsDarkTheme ? 1 : 0;
            DwmSetWindowAttribute(hwnd, DWMWA_USE_IMMERSIVE_DARK_MODE, ref dark, sizeof(int));
        }
        catch { }
    }

    private void OnShuffleColumnsClick(object sender, RoutedEventArgs e)
    {
        _orderIndex = (_orderIndex + 1) % GemCatalog.PanelOrders.Length;
        string[] order = GemCatalog.PanelOrders[_orderIndex];
        var map = new Dictionary<string, FrameworkElement>
        {
            ["blue"] = BlueColumn,
            ["black"] = BlackColumn,
            ["pink"] = PinkColumn,
        };
        int[] cols = { 0, 2, 4 };
        for (int i = 0; i < 3; i++)
        {
            Grid.SetColumn(map[order[i]], cols[i]);
        }
    }

    public void AddTerminalTab()
    {
        string home = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
        var term = new ConPtyTerminal(Session.SessionDir, home);
        _terminals.Add(term);

        var outBox = new TextBox
        {
            IsReadOnly = true,
            AcceptsReturn = true,
            TextWrapping = TextWrapping.Wrap,
            VerticalScrollBarVisibility = ScrollBarVisibility.Auto,
            FontFamily = new FontFamily("Consolas, Cascadia Mono"),
            FontSize = 11.5,
            Background = TryFindResource("GemInputBg") as Brush ?? Brushes.Black,
            Foreground = TryFindResource("GemFg") as Brush ?? Brushes.White,
            BorderThickness = new Thickness(0),
            Text = $"GEM native Windows {(term.UsingConPty ? "ConPTY" : "PowerShell")} ready (GEM_SESSION={Session.SessionDir}).\r\n",
        };
        term.OutputReceived += chunk => Dispatcher.BeginInvoke(() =>
        {
            outBox.AppendText(chunk);
            if (outBox.Text.Length > 64000) outBox.Text = outBox.Text[^48000..];
            outBox.ScrollToEnd();
        });

        var inBox = new TextBox
        {
            FontFamily = new FontFamily("Consolas, Cascadia Mono"),
            FontSize = 11.5,
            Padding = new Thickness(4, 3, 4, 3),
            Background = TryFindResource("GemInputBg") as Brush ?? Brushes.Black,
            Foreground = TryFindResource("GemFg") as Brush ?? Brushes.White,
            BorderBrush = TryFindResource("GemBorder") as Brush ?? Brushes.Gray,
        };
        void Submit()
        {
            string cmd = inBox.Text;
            inBox.Clear();
            term.SendCommand(cmd);
        }
        inBox.KeyDown += (_, ke) =>
        {
            if (ke.Key == Key.Enter)
            {
                ke.Handled = true;
                Submit();
            }
        };

        var runBtn = new Button { Content = "Run", Padding = new Thickness(8, 2, 8, 2), Margin = new Thickness(4, 0, 0, 0) };
        runBtn.Click += (_, _) => Submit();
        var stopBtn = new Button { Content = "Ctrl-C", Padding = new Thickness(8, 2, 8, 2), Margin = new Thickness(4, 0, 0, 0) };
        stopBtn.Click += (_, _) => term.SendInterrupt();

        var inputBar = new DockPanel { Margin = new Thickness(0, 4, 0, 0) };
        DockPanel.SetDock(stopBtn, Dock.Right);
        DockPanel.SetDock(runBtn, Dock.Right);
        inputBar.Children.Add(stopBtn);
        inputBar.Children.Add(runBtn);
        inputBar.Children.Add(inBox);

        var body = new DockPanel();
        DockPanel.SetDock(inputBar, Dock.Bottom);
        body.Children.Add(inputBar);
        body.Children.Add(outBox);

        var tab = new TabItem
        {
            Header = $"PS {_terminals.Count}",
            Content = body,
            Tag = term,
        };
        TerminalTabs.Items.Add(tab);
        TerminalTabs.SelectedItem = tab;
    }

    public void RunInActiveTerminal(string command)
    {
        if (TerminalTabs.SelectedItem is TabItem ti && ti.Tag is ConPtyTerminal t)
        {
            t.SendCommand(command);
        }
        else if (_terminals.Count > 0)
        {
            _terminals[0].SendCommand(command);
        }
    }

    public void RefreshEvents()
    {
        var loaded = Session.SyncFromJsonl();
        int prevCount = _allEvents.Count;
        if (loaded.Count == prevCount) return;
        bool appendedOnly = loaded.Count > prevCount;
        _allEvents = loaded;
        ApplyBlueFilter();

        if (appendedOnly)
        {
            for (int i = prevCount; i < _allEvents.Count; i++)
            {
                _pinkItems.Add(_allEvents[i]);
            }
            while (_pinkItems.Count > 2000)
            {
                _pinkItems.RemoveAt(0);
            }
        }
        else
        {
            _pinkItems.Clear();
            foreach (var ev in _allEvents.TakeLast(2000))
            {
                _pinkItems.Add(ev);
            }
        }

        var ols = new OnlineOls(32);
        double step = 0;
        foreach (var ev in _allEvents)
        {
            if (ev.ATau.HasValue)
            {
                step += 1.0;
                ols.Update(step, ev.ATau.Value);
            }
        }
        var lastRouter = _allEvents.LastOrDefault(e => e.ATau.HasValue || e.Simplex.Count > 0);
        var lastHalb = _allEvents.LastOrDefault(e => !string.IsNullOrEmpty(e.Halbwachs));
        var (slope, _, r2) = ols.Fit();
        OpticsView.UpdateMetrics(
            lastRouter?.ATau ?? 0,
            lastRouter?.Phi4 ?? 0.0,
            lastRouter?.Vpin ?? 0.0,
            lastHalb?.Halbwachs ?? "C0_READY",
            lastRouter?.Simplex ?? new Dictionary<string, double>(),
            slope,
            r2
        );
        BlueSessionLabel.Text = $"Session: {Path.GetFileName(Session.SessionDir)} ({_allEvents.Count} events)";
        int preCount = _allEvents.Count(e => e.Phase == "COT_PREEMPT");
        int vetCount = _allEvents.Count(e => e.Phase == "SUPPLY_CHAIN_VET");
        int bluffCount = _allEvents.Count(e => e.Correct == false && e.Phi4.HasValue && e.Phi4.Value >= 0.85);
        LiveHudLabel.Text = $"HUD: {_allEvents.Count} ev | Preempt: {preCount} | Vet: {vetCount} | Bluffs: {bluffCount}";
    }

    private void ApplyBlueFilter()
    {
        if (BlueList is null || BlueSearchBox is null || BluePhaseCombo is null) return;
        string q = (BlueSearchBox.Text ?? "").Trim().ToLowerInvariant();
        string phase = (BluePhaseCombo.SelectedItem as ComboBoxItem)?.Content?.ToString() ?? "All";
        _blueItems.Clear();
        foreach (var ev in _allEvents.Where(e =>
            GemCatalog.BluePhases.Contains(e.Phase)
            || e.Phase.StartsWith("FRONTIER_", StringComparison.Ordinal)
            || (!GemCatalog.PinkOnlyPhases.Contains(e.Phase) && !string.IsNullOrEmpty(e.Metrics))
        ).TakeLast(5000))
        {
            if (phase != "All" && !ev.Phase.StartsWith(phase, StringComparison.Ordinal)) continue;
            if (!string.IsNullOrEmpty(q) &&
                !ev.Phase.ToLowerInvariant().Contains(q) &&
                !ev.Model.ToLowerInvariant().Contains(q) &&
                !ev.Metrics.ToLowerInvariant().Contains(q))
                continue;
            _blueItems.Add(ev);
        }
    }

    public void UpdatePinkDetailSummary()
    {
        PinkDetailSummary.Text = $"Target: {ActiveTarget}\nScouts: {string.Join(", ", ActiveScouts)}";
    }

    public async Task RefreshModelsAsync()
    {
        var ollama = await CustomModelsStore.DiscoverOllamaAsync();
        var custom = ModelsStore.Load();
        ModelRackList.Items.Clear();
        foreach (var o in ollama) ModelRackList.Items.Add($"[Ollama] {o}");
        foreach (var c in custom) ModelRackList.Items.Add($"[Custom] {c.Spec} ({c.Provider})");
        if (ModelRackList.Items.Count == 0)
        {
            ModelRackList.Items.Add("[Demo] demo/gemini-3.5-flash-lite (zero-key offline replay)");
        }
    }

    private void OnBlueTextChanged(object sender, TextChangedEventArgs e) => ApplyBlueFilter();
    private void OnBluePhaseChanged(object sender, SelectionChangedEventArgs e) => ApplyBlueFilter();

    private void RenderSelectedInspector(GemEvent? ev)
    {
        if (ev is null) return;
        bool showPlain = PlainToggleCheck?.IsChecked == true;
        var peers = string.IsNullOrEmpty(ev.ItemId)
            ? new List<GemEvent>()
            : _allEvents.Where(x => string.Equals(x.ItemId, ev.ItemId, StringComparison.Ordinal)).ToList();

        string gt = $"--- Ground Truth (seq #{ev.Seq} | {ev.Phase}) ---\n"
                  + $"Model: {(string.IsNullOrEmpty(ev.Model) ? "-" : ev.Model)} | Item: {(string.IsNullOrEmpty(ev.ItemId) ? "-" : ev.ItemId)} | Pred: {(string.IsNullOrEmpty(ev.Pred) ? "-" : ev.Pred)} | Action: {(string.IsNullOrEmpty(ev.Action) ? ev.Status : ev.Action)}\n"
                  + $"SHA-384: {(ev.EventSha384.Length > 32 ? ev.EventSha384[..32] + "..." : ev.EventSha384)}";
        string body = showPlain
            ? GemPlainInterpreter.FormatPlainCard(ev, peers) + "\n\n" + gt
            : gt;
        if (BluePlainText is not null) BluePlainText.Text = body;
        if (PinkInspectorBox is not null) PinkInspectorBox.Text = body;
        if (BlueDetailText is not null) BlueDetailText.Text = ev.RawJson;
        if (BlueComparerText is not null)
        {
            BlueComparerText.Text = peers.Count == 0
                ? "No sibling arms recorded for this item yet."
                : string.Join("\n", peers.Select(p => $"#{p.Seq} {p.Model} -> {(string.IsNullOrEmpty(p.Pred) ? p.Status : p.Pred)} | {p.Metrics}"));
        }
    }

    private void OnPlainToggleChanged(object sender, RoutedEventArgs e)
    {
        if (BlueList?.SelectedItem is GemEvent bev) RenderSelectedInspector(bev);
        else if (PinkList?.SelectedItem is GemEvent pev) RenderSelectedInspector(pev);
    }

    private void OnBlueEventSelected(object sender, SelectionChangedEventArgs e)
    {
        if (BlueList.SelectedItem is GemEvent ev)
        {
            RenderSelectedInspector(ev);
        }
    }

    private void OnPinkEventSelected(object sender, SelectionChangedEventArgs e)
    {
        if (PinkList.SelectedItem is GemEvent ev)
        {
            RenderSelectedInspector(ev);
        }
    }

    private void OnBlackMenuClick(object sender, RoutedEventArgs e)
    {
        if (sender is Button b && b.ContextMenu is not null)
        {
            b.ContextMenu.PlacementTarget = b;
            b.ContextMenu.IsOpen = true;
        }
    }

    private void OnNewTabClick(object sender, RoutedEventArgs e) => AddTerminalTab();
    private void OnRunDemoClick(object sender, RoutedEventArgs e) => RunInActiveTerminal("gem-dashboard demo");
    private void OnRunVetDemoClick(object sender, RoutedEventArgs e) => RunInActiveTerminal("gem-dashboard vet --demo");
    private void OnRunPreemptDemoClick(object sender, RoutedEventArgs e) => RunInActiveTerminal("gem-dashboard preempt --demo");
    private void OnRunProofsClick(object sender, RoutedEventArgs e) => RunInActiveTerminal("gem-dashboard proofs --all");
    private void OnRunTaintClick(object sender, RoutedEventArgs e) => RunInActiveTerminal("gem-dashboard proxy --self-test --session-taint");
    private void OnRunOptimizeClick(object sender, RoutedEventArgs e) => RunInActiveTerminal("gem-dashboard optimize --apply-kit --record-session");
    private void OnRefreshModelsClick(object sender, RoutedEventArgs e) => _ = RefreshModelsAsync();

    private void OnEmitNativeTraceClick(object sender, RoutedEventArgs e)
    {
        Session.Append(new Dictionary<string, object?> { ["phase"] = "PROMPT_DISPATCHED", ["target"] = ActiveTarget });
        Session.Append(new Dictionary<string, object?>
        {
            ["phase"] = "ROUTER_DECISION",
            ["trade_action"] = "STEER",
            ["a_tau"] = 2,
            ["phi4"] = 0.78,
            ["vpin_toxicity_score"] = 0.34,
            ["slate_distribution"] = new Dictionary<string, object?> { ["A"] = 0.62, ["B"] = 0.26, ["C"] = 0.08, ["D"] = 0.04 },
        });
        Session.Append(new Dictionary<string, object?> { ["phase"] = "HALBWACHS_STEP", ["quotient_state"] = "C1_ESCALATED" });
        Session.Append(new Dictionary<string, object?> { ["phase"] = "TURN_SEALED", ["status"] = "OK" });
        RefreshEvents();
    }

    private void OnOpenSetupClick(object sender, RoutedEventArgs e)
    {
        var dlg = new SetupWindow(this) { Owner = this };
        dlg.ShowDialog();
        UpdatePinkDetailSummary();
        _ = RefreshModelsAsync();
    }
}
