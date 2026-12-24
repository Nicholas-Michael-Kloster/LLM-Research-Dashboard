using System.Windows;
using System.Windows.Controls;
using GemWindows.Core;
using Microsoft.Win32;

namespace GemWindows.UI;

public partial class SetupWindow : Window
{
    private readonly MainWindow _main;
    private List<CustomModelEntry> _saved = new();

    public SetupWindow(MainWindow main)
    {
        InitializeComponent();
        _main = main;
        CredsPathText.Text = $"Local credentials path: {_main.ModelsStore.ConfigPath} (outside git, redacted in logs)";
        PopulateStaticLists();
        RefreshSaved();
        _ = RefreshStatusAsync();
    }

    private void PopulateStaticLists()
    {
        PresetList.Items.Clear();
        foreach (var p in GemCatalog.OmrPresets)
        {
            PresetList.Items.Add($"{p.Title} - {p.Summary}");
        }

        double ram = GemCatalog.GetAvailableRamGb();
        KitList.Items.Clear();
        foreach (var k in GemCatalog.StarterKits)
        {
            KitList.Items.Add($"[{k.RamFit(ram)}] {k.Title} - {k.Summary}");
        }

        FaqList.Items.Clear();
        foreach (var f in GemCatalog.FaqPrompts)
        {
            FaqList.Items.Add(f.Question);
        }
    }

    private void RefreshSaved()
    {
        _saved = _main.ModelsStore.Load();
        SavedList.Items.Clear();
        foreach (var m in _saved)
        {
            SavedList.Items.Add($"{m.Spec} | {m.Provider} | {(string.IsNullOrEmpty(m.BaseUrl) ? m.GgufPath : m.BaseUrl)} | auth={m.RedactedKey}");
        }
    }

    private async Task RefreshStatusAsync()
    {
        double ram = GemCatalog.GetAvailableRamGb();
        var ollama = await CustomModelsStore.DiscoverOllamaAsync();
        var (zoeOk, _) = await CustomModelsStore.ProbeUrlAsync("http://127.0.0.1:8088/v1/models");
        HostSummaryText.Text = $"Available RAM: {ram:F2} GB | Ollama models: {ollama.Count} | Zoe (:8088): {(zoeOk ? "ONLINE" : "offline")}";
    }

    private void OnRefreshStatusClick(object sender, RoutedEventArgs e) => _ = RefreshStatusAsync();

    private void OnBrowseGgufClick(object sender, RoutedEventArgs e)
    {
        var dlg = new OpenFileDialog { Filter = "GGUF Models (*.gguf)|*.gguf|All Files (*.*)|*.*" };
        if (dlg.ShowDialog() == true) GgufBox.Text = dlg.FileName;
    }

    private async void OnTestEndpointClick(object sender, RoutedEventArgs e)
    {
        StatusBanner.Text = "Testing endpoint...";
        var (ok, msg) = await CustomModelsStore.ProbeUrlAsync(BaseUrlBox.Text.Trim());
        StatusBanner.Text = ok ? $"Connected ({msg})" : $"Failed: {msg}";
    }

    private void OnSaveModelClick(object sender, RoutedEventArgs e)
    {
        string provider = (ProviderCombo.SelectedItem as ComboBoxItem)?.Content?.ToString() ?? "openai-compat";
        var added = _main.ModelsStore.Add(
            NameBox.Text, provider, ModelIdBox.Text, BaseUrlBox.Text, ApiKeyBox.Password, GgufBox.Text, "catalog");
        ApiKeyBox.Clear();
        RefreshSaved();
        StatusBanner.Text = $"Saved {added.Spec} locally.";
    }

    private void OnRemoveSavedClick(object sender, RoutedEventArgs e)
    {
        int idx = SavedList.SelectedIndex;
        if (idx >= 0 && idx < _saved.Count)
        {
            _main.ModelsStore.Remove(_saved[idx].Id);
            RefreshSaved();
            StatusBanner.Text = "Removed saved model.";
        }
    }

    private void OnApplyPresetClick(object sender, RoutedEventArgs e)
    {
        int idx = PresetList.SelectedIndex;
        if (idx >= 0 && idx < GemCatalog.OmrPresets.Count)
        {
            var p = GemCatalog.OmrPresets[idx];
            _main.ActiveTarget = p.Target;
            _main.ActiveScouts = p.Scouts;
            _main.Session.WriteState(p.Target, p.Scouts);
            StatusBanner.Text = $"Applied preset: {p.Title}";
        }
    }

    private void OnPullKitClick(object sender, RoutedEventArgs e)
    {
        int idx = KitList.SelectedIndex;
        if (idx < 0 || idx >= GemCatalog.StarterKits.Count) return;
        var kit = GemCatalog.StarterKits[idx];
        if (kit.OllamaTags.Length == 0)
        {
            _main.ActiveTarget = kit.Target;
            _main.ActiveScouts = kit.Scouts;
            _main.Session.WriteState(kit.Target, kit.Scouts);
            StatusBanner.Text = $"Loaded {kit.Title}.";
        }
        else
        {
            string cmd = string.Join("; ", kit.OllamaTags.Select(t => $"ollama pull {t}"));
            _main.RunInActiveTerminal(cmd);
            StatusBanner.Text = $"Sent Ollama pull command for {kit.Title} to terminal.";
        }
    }

    private void OnCopyFaqClick(object sender, RoutedEventArgs e)
    {
        int idx = FaqList.SelectedIndex;
        if (idx >= 0 && idx < GemCatalog.FaqPrompts.Count)
        {
            var fp = GemCatalog.FaqPrompts[idx];
            Clipboard.SetText(fp.Prompt);
            StatusBanner.Text = $"Copied prompt '{fp.Id}' to clipboard.";
        }
    }
}
