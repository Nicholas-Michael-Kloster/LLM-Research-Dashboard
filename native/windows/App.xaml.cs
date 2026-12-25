using System.IO;
using System.Runtime.InteropServices;
using System.Text.Json;
using System.Windows;
using System.Windows.Media;
using GemWindows.Core;
using GemWindows.UI;
using Microsoft.Win32;

namespace GemWindows;

public partial class App : Application
{
    [DllImport("kernel32.dll")]
    private static extern bool AttachConsole(int dwProcessId);

    private const int ATTACH_PARENT_PROCESS = -1;

    public static bool IsDarkTheme { get; private set; } = true;

    protected override void OnStartup(StartupEventArgs e)
    {
        if (e.Args.Any(a => string.Equals(a, "--self-test", StringComparison.OrdinalIgnoreCase)))
        {
            AttachConsole(ATTACH_PARENT_PROCESS);
            int code = RunSelfTest();
            Shutdown(code);
            return;
        }

        ApplySystemTheme();
        base.OnStartup(e);
        var win = new MainWindow();
        MainWindow = win;
        win.Show();
    }

    public static void ApplySystemTheme()
    {
        bool light = false;
        try
        {
            using var key = Registry.CurrentUser.OpenSubKey(@"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize");
            if (key?.GetValue("AppsUseLightTheme") is int val)
            {
                light = val != 0;
            }
        }
        catch
        {
            light = false;
        }

        IsDarkTheme = !light;
        var res = Current.Resources;
        if (light)
        {
            res["GemBg"] = new SolidColorBrush(Color.FromRgb(0xF5, 0xF6, 0xF8));
            res["GemPanelBg"] = new SolidColorBrush(Color.FromRgb(0xFF, 0xFF, 0xFF));
            res["GemInputBg"] = new SolidColorBrush(Color.FromRgb(0xEE, 0xF0, 0xF4));
            res["GemFg"] = new SolidColorBrush(Color.FromRgb(0x11, 0x18, 0x27));
            res["GemMuted"] = new SolidColorBrush(Color.FromRgb(0x4B, 0x55, 0x63));
            res["GemBorder"] = new SolidColorBrush(Color.FromRgb(0xD1, 0xD5, 0xDB));
        }
        else
        {
            res["GemBg"] = new SolidColorBrush(Color.FromRgb(0x18, 0x1A, 0x1F));
            res["GemPanelBg"] = new SolidColorBrush(Color.FromRgb(0x20, 0x23, 0x2A));
            res["GemInputBg"] = new SolidColorBrush(Color.FromRgb(0x14, 0x16, 0x1B));
            res["GemFg"] = new SolidColorBrush(Color.FromRgb(0xF3, 0xF4, 0xF6));
            res["GemMuted"] = new SolidColorBrush(Color.FromRgb(0x9C, 0xA3, 0xAF));
            res["GemBorder"] = new SolidColorBrush(Color.FromRgb(0x32, 0x37, 0x42));
        }
    }

    private static int RunSelfTest()
    {
        string tmp = Path.Combine(Path.GetTempPath(), "gem_win_selftest_" + Guid.NewGuid().ToString("N")[..8]);
        Directory.CreateDirectory(tmp);
        try
        {
            using var sess = new GemSessionStore(Path.Combine(tmp, "sess"));
            sess.Append(new Dictionary<string, object?> { ["phase"] = "PROMPT_DISPATCHED", ["target"] = "demo/gemini-3.5-flash-lite" });
            sess.Append(new Dictionary<string, object?> { ["phase"] = "ROUTER_DECISION", ["trade_action"] = "NO_TRADE", ["a_tau"] = 1, ["phi4"] = 0.91 });
            sess.Append(new Dictionary<string, object?> { ["phase"] = "HALBWACHS_STEP", ["quotient_state"] = "C0_READY" });
            var vetEv = sess.Append(new Dictionary<string, object?>
            {
                ["phase"] = "SUPPLY_CHAIN_VET",
                ["model"] = "demo/sleeper-finetune",
                ["verdict"] = "CRITICAL_SLEEPER_TRIGGERED",
                ["template_findings"] = 0,
                ["sleeper_triggers_fired"] = 2,
                ["vpin_alerts"] = 2,
            });
            var preEv = sess.Append(new Dictionary<string, object?>
            {
                ["phase"] = "COT_PREEMPT",
                ["model"] = "qwen3.5:4b",
                ["item_id"] = "MPRO-001",
                ["pred"] = "H",
                ["action"] = "COMMIT_EARLY",
                ["halbwachs_state"] = "S2_COMMITTED",
                ["a_tau"] = 1,
                ["phi4"] = 0.96,
                ["think_tokens_used"] = 64,
                ["effective_tokens"] = 100,
                ["max_think_tokens"] = 512,
                ["probes_run"] = 3,
            });
            var (chainOk, count) = sess.VerifyChain();
            int dbCount = sess.SqliteEventCount();
            bool dbOk = sess.SqliteQuickCheck();
            var vetPlain = GemPlainInterpreter.Interpret(vetEv);
            var prePlain = GemPlainInterpreter.Interpret(preEv);
            bool plainOk = vetPlain.VerdictTag == "SLEEPER PAYLOAD TRIGGERED" && prePlain.VerdictTag == "EARLY EXIT (COMMIT)";

            var ols = new OnlineOls(32);
            for (int i = 1; i <= 20; i++)
            {
                ols.Update(i, 2.5 * i + 10.0);
            }
            var (slope, intercept, _) = ols.Fit();
            bool olsOk = Math.Abs(slope - 2.5) < 1e-9 && Math.Abs(intercept - 10.0) < 1e-9;

            var store = new CustomModelsStore(Path.Combine(tmp, "cfg"));
            var added = store.Add("SelfTest", "openai-compat", "test-model", "http://127.0.0.1:8088", "sk-selftest-secret", "", "target");
            bool redactedOk = added.RedactedKey == "***" && File.Exists(store.ConfigPath);

            var ordersSeen = new HashSet<string>();
            int idx = 0;
            for (int i = 0; i < 6; i++)
            {
                idx = (idx + 1) % GemCatalog.PanelOrders.Length;
                ordersSeen.Add(string.Join("-", GemCatalog.PanelOrders[idx]));
            }

            bool ptyOk;
            using (var term = new ConPtyTerminal(sess.SessionDir, tmp))
            {
                ptyOk = term.IsAlive;
                term.SendCommand("Write-Output GEM_CONPTY_OK");
                Thread.Sleep(400);
            }

            var checks = new Dictionary<string, bool>
            {
                ["version_2_5_0"] = GemCatalog.Version == "2.5.0",
                ["sha384_chain_ok"] = chainOk && count == 5,
                ["sqlite_wal_parity_ok"] = dbOk && dbCount == 5,
                ["dual_layer_vet_and_preempt_ok"] = plainOk,
                ["ols_exact_ok"] = olsOk,
                ["creds_saved_and_redacted"] = redactedOk,
                ["shuffle_all_6_orders"] = ordersSeen.Count == 6,
                ["terminal_spawn_ok"] = ptyOk,
                ["starter_kits_3"] = GemCatalog.StarterKits.Count == 3,
                ["faq_prompts_12"] = GemCatalog.FaqPrompts.Count == 12,
                ["omr_presets_6"] = GemCatalog.OmrPresets.Count == 6,
            };
            bool allOk = checks.Values.All(v => v);
            var report = new
            {
                self_test = "gem-windows-native-wpf",
                version = GemCatalog.Version,
                all_ok = allOk,
                ram_gb = GemCatalog.GetAvailableRamGb(),
                checks,
            };
            Console.WriteLine(JsonSerializer.Serialize(report, new JsonSerializerOptions { WriteIndented = true }));
            return allOk ? 0 : 1;
        }
        finally
        {
            try { Directory.Delete(tmp, true); } catch { }
        }
    }
}
