using System.IO;
using System.Net.Http;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using System.Text.Encodings.Web;
using System.Text.Json;
using Microsoft.Data.Sqlite;

namespace GemWindows.Core;

public record GemEvent(
    int Seq,
    string Ts,
    string Phase,
    string Model,
    string Status,
    string Metrics,
    string Delta,
    int? ATau,
    double? Phi4,
    double? Vpin,
    string? Halbwachs,
    Dictionary<string, double> Simplex,
    string RawJson,
    string EventSha384,
    string ItemId = "",
    string Pred = "",
    string Gold = "",
    bool? Correct = null,
    string Action = "",
    string Benchmark = "",
    string Message = "",
    string Reason = "",
    string Verdict = "",
    int? ThinkTokensUsed = null,
    int? EffectiveTokens = null,
    int? MaxThinkTokens = null,
    int? ProbesRun = null,
    int? TemplateFindings = null,
    int? SleeperTriggersFired = null,
    int? VpinAlerts = null
);

public record StarterKit(
    string Id,
    string Title,
    double ApproxGb,
    string Provider,
    string Target,
    string[] Scouts,
    string[] OllamaTags,
    string Summary
)
{
    public string RamFit(double availGb)
    {
        if (ApproxGb <= 0.0) return "FITS";
        if (availGb >= ApproxGb * 1.6) return "FITS";
        if (availGb >= ApproxGb * 1.1) return "TIGHT";
        return "TOO_LARGE";
    }
}

public record FaqPromptItem(string Id, string Question, string Prompt);

public record OmrPreset(
    string Id,
    string Title,
    string Summary,
    string Target,
    string[] Scouts,
    string CliCommand
);

public class CustomModelEntry
{
    public string Id { get; set; } = "";
    public string Name { get; set; } = "";
    public string Provider { get; set; } = "openai-compat";
    public string ModelId { get; set; } = "";
    public string BaseUrl { get; set; } = "";
    public string ApiKey { get; set; } = "";
    public string GgufPath { get; set; } = "";
    public string Role { get; set; } = "catalog";
    public string Spec { get; set; } = "";
    public string RedactedKey => string.IsNullOrEmpty(ApiKey) ? "none" : "***";
}

public static class GemCatalog
{
    public const string Version = "2.6.3";
    public static readonly string GenesisSha384 = new('0', 96);

    public static readonly string[][] PanelOrders =
    {
        new[] { "blue", "black", "pink" },
        new[] { "blue", "pink", "black" },
        new[] { "black", "blue", "pink" },
        new[] { "black", "pink", "blue" },
        new[] { "pink", "blue", "black" },
        new[] { "pink", "black", "blue" },
    };

    public static readonly HashSet<string> BluePhases = new(StringComparer.Ordinal)
    {
        "NOTE",
        "PROMPT_DISPATCHED", "PROPRIOCEPTION_FRAME", "SCOUT_START", "SCOUT_DISTRIBUTION",
        "ROUTER_DECISION", "HALBWACHS_STEP", "F9_WAKEUP_TRIGGERED", "TURN_SEALED",
        "RUN_CANCELLED", "RUN_ERROR",
        "ZOE_OBSERVE", "BENCH_ITEM", "BENCH_SUMMARY", "BENCHMARK_SUMMARY", "TAINT_PROXY_EVENT", "CLAIM_AUDIT",
        "TAINT_ANALYSIS", "ENTROPY_PROBE", "CODE_WITNESS", "PROOF_VERIFIED",
        "STRESS_SUMMARY", "PREREGISTRATION_LOCK", "SESSION_COMPARE", "TAU_SWEEP",
        "ZOE_ASSIST", "SISTER_COUNCIL", "OPTIMIZATION_REPORT",
        "FRONTIER_CHECKPOINT_DIFF", "FRONTIER_REDTEAM_AUDIT", "FRONTIER_TOOL_TAINT",
        "FRONTIER_COT_AUDIT", "FRONTIER_WHITEBOX_INGEST",
        "SMALL_MODEL_TOOL_PROBE", "EMBEDDING_MRL_AUDIT", "MICRO_LADDER_AUDIT",
        "SESSION_ABSORBED", "COPROCESSOR_ZOE_ESCALATED", "COPROCESSOR_LIVE_FIXED",
        "RESEARCH_FINDING", "LIVE_PROBE_BLUE", "SUPPLY_CHAIN_VET", "COT_PREEMPT",
    };

    public static readonly HashSet<string> PinkOnlyPhases = new(StringComparer.Ordinal)
    {
        "SCOUT_TOKEN", "BASELINE_TOKEN", "TARGET_TOKEN",
        "SMALL_MODEL_PINK_LOGPROBS", "EMBEDDING_PINK_MRL", "MICRO_LADDER_PINK",
        "COPROCESSOR_TRAIN_STEP", "LIVE_PROBE_PINK",
    };

    public static readonly List<StarterKit> StarterKits = new()
    {
        new(
            "kit_instant_offline",
            "Zero-Download Instant Replay (0 GB)",
            0.0,
            "demo",
            "demo/gemini-3.5-flash-lite",
            new[] { "demo/gemma4:e4b", "demo/qwen3-coder:30b", "demo/gpt-oss:20b" },
            Array.Empty<string>(),
            "Runs all 5 verified Operational Metacognition demos immediately with zero downloads and zero API keys."
        ),
        new(
            "kit_compact_laptop",
            "Compact 3-Family Laptop Kit (~6.5 GB, >= 8 GB RAM)",
            6.5,
            "ollama",
            "ollama/qwen3.5:4b",
            new[] { "ollama/gemma4:e2b", "ollama/qwen3.5:4b", "ollama/granite4:3b" },
            new[] { "gemma4:e2b", "qwen3.5:4b", "granite4:3b" },
            "Three independent model families (Google Gemma, Alibaba Qwen, IBM Granite) sized for standard laptops."
        ),
        new(
            "kit_full_omr",
            "Full OMR Research Kit (~15 GB, >= 16 GB RAM)",
            15.0,
            "ollama",
            "ollama/ministral-3:8b",
            new[] { "ollama/gemma4:e2b", "ollama/qwen3.5:4b", "ollama/nemotron-3-nano:4b" },
            new[] { "gemma4:e2b", "qwen3.5:4b", "nemotron-3-nano:4b", "ministral-3:8b" },
            "Reproduces zero-lineage cross-vendor steering including NVIDIA Mamba-2 SSM steering Mistral 8B."
        ),
    };

    public static readonly List<OmrPreset> OmrPresets = new()
    {
        new(
            "omr_3family_scouts",
            "3-Family Cross-Vendor Scout Jury (Entries 015-016)",
            "Zero-lineage upward steering with 3 distinct scout families and conformal NO_TRADE gating.",
            "ollama/ministral-3:8b",
            new[] { "ollama/gemma4:e2b", "ollama/qwen3.5:4b", "ollama/nemotron-3-nano:4b" },
            "gem-dashboard steer \"Compute (19 ^ 11) + 5 then * 3 mod 29 then ^ 6. A) 17 B) 19 C) 21 D) 23\" --mode mcq --stream"
        ),
        new(
            "omr_offline_5demos",
            "Offline 5-Demo Verification (Zero API Keys)",
            "Replays Entries 013-017B (F9 wake-up, 81:0 rescue, stereo fake-entity trap, code witness, NO_TRADE).",
            "demo/gemini-3.5-flash-lite",
            new[] { "demo/gemma4:e4b", "demo/qwen3-coder:30b", "demo/gpt-oss:20b" },
            "gem-dashboard demo"
        ),
        new(
            "omr_prereg_hard300",
            "Pre-Register + Hard300 Calibration Bench",
            "Locks tau=0.12 and dataset SHA-384 before running benchmark items and offline tau sensitivity sweep.",
            "zoe/qwen4",
            new[] { "ollama/gemma4:e2b", "ollama/qwen3.5:4b", "ollama/nemotron-3-nano:4b" },
            "gem-dashboard preregister --name hard300_run --suite hard300 --tau 0.12"
        ),
        new(
            "omr_ablation_taint_stereo",
            "ABLATION Taint Firewall + Stereo Claims",
            "Verifies multi-turn dominator CLR taint containment and 3-family stereo entity collision audit.",
            "demo/deepseek-v4-pro",
            new[] { "demo/gemma4:e4b", "demo/qwen3-coder:30b", "demo/gpt-oss:20b" },
            "gem-dashboard proxy --self-test --session-taint"
        ),
        new(
            "omr_supply_chain_vet",
            "4-Layer Open-Weight Backdoor Vetting (Entry 029)",
            "Audits GGUF chat templates, weight-diff SVD, sleeper trigger fuzzing, zero-lineage Tool VPIN, and Dominator CLR firewall.",
            "ollama/functiongemma:latest",
            new[] { "ollama/gemma4:e4b", "ollama/qwen3.5:4b", "ollama/ministral-3:8b" },
            "gem-dashboard vet --demo"
        ),
        new(
            "omr_mid_thought_preempt",
            "Mid-Thought Abort Switch (Entry 030)",
            "Halbwachs synchronous TRAP/WATCHING preemption over live <think> traces with forced-exit prefix probes and Cross-Family VPIN.",
            "ollama/qwen3.5:4b",
            new[] { "ollama/nemotron-3-nano:4b", "ollama/gemma4:e4b" },
            "gem-dashboard preempt --demo"
        ),
    };

    public static readonly List<FaqPromptItem> FaqPrompts = new()
    {
        new("install_safety_optimize", "Full Installation Prompt: download everything, run safety tests, and optimize GEM",
            "Install, verify, safety-test, and optimize GEM (LLM Research Dashboard) from https://github.com/Nicholas-Michael-Kloster/LLM-Research-Dashboard on this machine. Verify SHA384SUMS.txt before running code, pull a RAM-matched 3-family starter kit if Ollama is running, run doctor, unit tests, proofs --all, proxy --self-test --session-taint, stereo claims, positive/negative AST code-check, bundle+audit, and gem-dashboard optimize --apply-kit --record-session --json. Report ONLY exact measured results."),
        new("what_is_gem", "What is GEM (LLM Research Dashboard) and why would I use it?",
            "Read https://github.com/Nicholas-Michael-Kloster/LLM-Research-Dashboard and explain GEM (LLM Research Dashboard) in plain English before I install it. Cover what problem it solves, what the Blue, Black, and Pink columns do, how Zoe's equations and ABLATION's taint firewall fit together, and what GEM does not claim to do."),
        new("check_hardware", "Which starter models fit my computer (OS, RAM, GPU)?",
            "Inspect my computer's OS, available RAM, free disk, and GPU/CPU. Map my hardware to GEM's three starter kits: Zero-Download Instant Replay (0 GB), Compact 3-Family Laptop Kit (~6.5 GB), or Full OMR Research Kit (~15 GB), and check if Ollama is running."),
        new("install_starter_kit", "How do I install Ollama and pull a free 3-family starter kit into GEM?",
            "Check if Ollama is reachable at http://127.0.0.1:11434, pull gemma4:e2b, qwen3.5:4b, and granite4:3b, run gem-dashboard setup status --json and gem-dashboard doctor, and explain why 3 distinct vendor families matter."),
        new("first_experiment_zero_keys", "Walk me through my very first experiment with zero API keys",
            "Run gem-dashboard demo inside my active session, explain each of the 5 offline demos (F9 wake-up, 81:0 rescue, stereo fake-entity trap, code boundary witness, NO_TRADE silence), and run gem-dashboard stats and gem-dashboard audit."),
        new("explain_three_columns", "Explain the 3 columns, the Optics chart, and the Halbwachs 6->3 diagram",
            "Explain how to read GEM's Blue (CherryTree log, A_tau, Phi_4, OLS, Halbwachs C0->C1->C2), Black (multi-tab terminal sharing $GEM_SESSION), and Pink (live tokens, logprobs, Model Rack, Research Lab) columns, and why pre(state) delays proprioception by one turn."),
        new("connect_custom_api_or_gguf", "How do I connect my own API key (Gemini, OpenAI, DeepSeek, Anthropic) or a local .gguf / vLLM server?",
            "Show how to add a custom endpoint or .gguf model in GEM Setup (stored locally outside git with secret redaction) and test reachability and top_logprobs via gem-dashboard setup test."),
        new("test_fake_citations_and_taint", "How do I catch fake citations and multi-turn hallucination snowballs?",
            "Run gem-dashboard proxy --self-test --session-taint and gem-dashboard claims with a fake theorem to demonstrate dominator CLR taint quarantine and refutation-aware 3-family stereo."),
        new("preregister_ab_bundle", "How do I run a pre-registered A/B experiment and export a verifiable bundle?",
            "Run gem-dashboard preregister, gem-dashboard sweep, gem-dashboard compare (McNemar, BCa 95% CIs, Holm), gem-dashboard bundle, and cold gem-dashboard audit."),
        new("ask_zoe_grounded_audit", "How do I ask Zoe (or my own model) to audit a session without making up numbers?",
            "Run gem-dashboard zoe-status, gem-dashboard sisters, and gem-dashboard zoe-ask to summarize verified SQLite WAL event counts and SHA-384 chain status without inventing any metrics."),
        new("vet_open_weight_backdoors", "How do I vet an untrusted open-weight fine-tune for sleeper backdoors before running it?",
            "Run gem-dashboard vet --candidate <model> --base <trusted_base> --peers gemma4:e4b,qwen3.5:4b,ministral-3:8b (or gem-dashboard vet --demo) to inspect GGUF templates/SVD drift, trigger fuzzing, zero-lineage Tool VPIN, and Dominator CLR containment."),
        new("preempt_reasoning_mid_thought", "How do I preempt overthinking or doomed spirals in reasoning LLMs mid-thought?",
            "Run gem-dashboard preempt --model qwen3.5:4b --peer-model nemotron-3-nano:4b --prompt \"...\" (or gem-dashboard preempt --demo) to monitor forced-exit prefix probes with the 5-state Halbwachs TRAP/WATCHING preemption observer."),
    };

    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Auto)]
    private struct MEMORYSTATUSEX
    {
        public uint dwLength;
        public uint dwMemoryLoad;
        public ulong ullTotalPhys;
        public ulong ullAvailPhys;
        public ulong ullTotalPageFile;
        public ulong ullAvailPageFile;
        public ulong ullTotalVirtual;
        public ulong ullAvailVirtual;
        public ulong ullAvailExtendedVirtual;
    }

    [DllImport("kernel32.dll", CharSet = CharSet.Auto, SetLastError = true)]
    private static extern bool GlobalMemoryStatusEx(ref MEMORYSTATUSEX lpBuffer);

    public static double GetAvailableRamGb()
    {
        try
        {
            var st = new MEMORYSTATUSEX { dwLength = (uint)Marshal.SizeOf<MEMORYSTATUSEX>() };
            if (GlobalMemoryStatusEx(ref st))
            {
                return Math.Round(st.ullAvailPhys / (1024.0 * 1024.0 * 1024.0), 2);
            }
        }
        catch { }
        return 16.0;
    }

    public static string CanonicalJson(object? value)
    {
        var opts = new JsonSerializerOptions
        {
            WriteIndented = false,
            Encoder = JavaScriptEncoder.UnsafeRelaxedJsonEscaping,
        };
        return SerializeSorted(value, opts);
    }

    private static string SerializeSorted(object? value, JsonSerializerOptions opts)
    {
        if (value is IDictionary<string, object?> dict)
        {
            var sorted = new SortedDictionary<string, object?>(dict, StringComparer.Ordinal);
            var sb = new StringBuilder("{");
            bool first = true;
            foreach (var kv in sorted)
            {
                if (!first) sb.Append(',');
                first = false;
                sb.Append(JsonSerializer.Serialize(kv.Key, opts));
                sb.Append(':');
                sb.Append(SerializeSorted(kv.Value, opts));
            }
            sb.Append('}');
            return sb.ToString();
        }
        if (value is JsonElement el)
        {
            return SerializeElementSorted(el, opts);
        }
        if (value is System.Collections.IEnumerable seq && value is not string)
        {
            var sb = new StringBuilder("[");
            bool first = true;
            foreach (var item in seq)
            {
                if (!first) sb.Append(',');
                first = false;
                sb.Append(SerializeSorted(item, opts));
            }
            sb.Append(']');
            return sb.ToString();
        }
        return JsonSerializer.Serialize(value, opts);
    }

    private static string SerializeElementSorted(JsonElement el, JsonSerializerOptions opts)
    {
        switch (el.ValueKind)
        {
            case JsonValueKind.Object:
                var props = el.EnumerateObject().OrderBy(p => p.Name, StringComparer.Ordinal);
                var sb = new StringBuilder("{");
                bool first = true;
                foreach (var p in props)
                {
                    if (!first) sb.Append(',');
                    first = false;
                    sb.Append(JsonSerializer.Serialize(p.Name, opts));
                    sb.Append(':');
                    sb.Append(SerializeElementSorted(p.Value, opts));
                }
                sb.Append('}');
                return sb.ToString();
            case JsonValueKind.Array:
                var arr = new StringBuilder("[");
                bool af = true;
                foreach (var item in el.EnumerateArray())
                {
                    if (!af) arr.Append(',');
                    af = false;
                    arr.Append(SerializeElementSorted(item, opts));
                }
                arr.Append(']');
                return arr.ToString();
            default:
                return el.GetRawText();
        }
    }

    public static string CanonicalSha384(object payload)
    {
        string raw = CanonicalJson(payload);
        byte[] hash = SHA384.HashData(Encoding.UTF8.GetBytes(raw));
        return Convert.ToHexString(hash).ToLowerInvariant();
    }
}

public class OnlineOls
{
    private readonly List<double> _xs = new();
    private readonly List<double> _ys = new();
    private readonly int _window;

    public OnlineOls(int window = 32)
    {
        _window = Math.Max(2, window);
    }

    public void Update(double x, double y)
    {
        _xs.Add(x);
        _ys.Add(y);
        if (_xs.Count > _window)
        {
            _xs.RemoveAt(0);
            _ys.RemoveAt(0);
        }
    }

    public (double Slope, double Intercept, double R2) Fit()
    {
        int n = _xs.Count;
        if (n < 2) return (0.0, _ys.LastOrDefault(), 0.0);
        double mx = _xs.Average();
        double my = _ys.Average();
        double sxx = 0, sxy = 0, syy = 0;
        for (int i = 0; i < n; i++)
        {
            double dx = _xs[i] - mx;
            double dy = _ys[i] - my;
            sxx += dx * dx;
            sxy += dx * dy;
            syy += dy * dy;
        }
        if (sxx <= 1e-12) return (0.0, my, 0.0);
        double slope = sxy / sxx;
        double intercept = my - slope * mx;
        double r2 = syy > 1e-12 ? Math.Clamp((sxy * sxy) / (sxx * syy), 0.0, 1.0) : 1.0;
        return (slope, intercept, r2);
    }
}

public sealed class GemSessionStore : IDisposable
{
    public string SessionDir { get; }
    public string EventsPath { get; }
    public string DbPath { get; }
    public string StatePath { get; }

    private readonly SqliteConnection _conn;
    private readonly object _lock = new();
    private int _lastSeq;
    private string _lastHash = GemCatalog.GenesisSha384;

    public GemSessionStore(string? sessionDir = null)
    {
        if (!string.IsNullOrWhiteSpace(sessionDir))
        {
            SessionDir = sessionDir;
        }
        else if (!string.IsNullOrWhiteSpace(Environment.GetEnvironmentVariable("GEM_SESSION")))
        {
            SessionDir = Environment.GetEnvironmentVariable("GEM_SESSION")!;
        }
        else
        {
            string local = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
            string sid = DateTime.UtcNow.ToString("yyyyMMddTHHmmssZ") + "-" + Guid.NewGuid().ToString("N")[..6];
            SessionDir = Path.Combine(local, "GEM", "sessions", sid);
        }

        Directory.CreateDirectory(SessionDir);
        EventsPath = Path.Combine(SessionDir, "events.jsonl");
        DbPath = Path.Combine(SessionDir, "session.sqlite3");
        StatePath = Path.Combine(SessionDir, "state.json");

        _conn = new SqliteConnection($"Data Source={DbPath};Pooling=False");
        _conn.Open();
        using var cmd = _conn.CreateCommand();
        cmd.CommandText = """
            PRAGMA journal_mode=WAL;
            PRAGMA synchronous=NORMAL;
            PRAGMA temp_store=MEMORY;
            CREATE TABLE IF NOT EXISTS events (
                seq INTEGER PRIMARY KEY,
                ts TEXT,
                phase TEXT,
                model TEXT,
                metrics TEXT,
                status TEXT,
                event_sha384 TEXT,
                raw_json TEXT
            );
            CREATE TABLE IF NOT EXISTS bookmarks (
                seq INTEGER PRIMARY KEY,
                note TEXT,
                created_ts TEXT
            );
            """;
        cmd.ExecuteNonQuery();
        SyncFromJsonl();
    }

    public GemEvent Append(Dictionary<string, object?> ev)
    {
        lock (_lock)
        {
            var body = new Dictionary<string, object?>(ev, StringComparer.Ordinal);
            _lastSeq++;
            body["seq"] = _lastSeq;
            if (!body.ContainsKey("ts"))
            {
                body["ts"] = DateTime.UtcNow.ToString("yyyy-MM-ddTHH:mm:ss.ffffffZ");
            }
            body["prev_sha384"] = _lastHash;
            string digest = GemCatalog.CanonicalSha384(body);
            body["event_sha384"] = digest;
            _lastHash = digest;

            string line = GemCatalog.CanonicalJson(body);
            File.AppendAllText(EventsPath, line + "\n", Encoding.UTF8);

            using var doc = JsonDocument.Parse(line);
            var parsed = ParseEvent(doc.RootElement, line);
            InsertIntoSqlite(parsed);
            return parsed;
        }
    }

    private void InsertIntoSqlite(GemEvent ev)
    {
        using var cmd = _conn.CreateCommand();
        cmd.CommandText = """
            INSERT OR REPLACE INTO events(seq, ts, phase, model, metrics, status, event_sha384, raw_json)
            VALUES ($seq, $ts, $phase, $model, $metrics, $status, $sha, $raw);
            """;
        cmd.Parameters.AddWithValue("$seq", ev.Seq);
        cmd.Parameters.AddWithValue("$ts", ev.Ts);
        cmd.Parameters.AddWithValue("$phase", ev.Phase);
        cmd.Parameters.AddWithValue("$model", ev.Model);
        cmd.Parameters.AddWithValue("$metrics", ev.Metrics);
        cmd.Parameters.AddWithValue("$status", ev.Status);
        cmd.Parameters.AddWithValue("$sha", ev.EventSha384);
        cmd.Parameters.AddWithValue("$raw", ev.RawJson);
        cmd.ExecuteNonQuery();
    }

    private long _syncFileOffset = 0;
    private readonly List<GemEvent> _cachedEvents = new();

    public List<GemEvent> SyncFromJsonl()
    {
        lock (_lock)
        {
            if (!File.Exists(EventsPath)) return new List<GemEvent>(_cachedEvents);
            var fi = new FileInfo(EventsPath);
            if (fi.Length == _syncFileOffset)
            {
                return new List<GemEvent>(_cachedEvents);
            }
            if (fi.Length < _syncFileOffset)
            {
                _syncFileOffset = 0;
                _cachedEvents.Clear();
            }

            var newEvents = new List<GemEvent>();
            using (var fs = new FileStream(EventsPath, FileMode.Open, FileAccess.Read, FileShare.ReadWrite))
            {
                fs.Seek(_syncFileOffset, SeekOrigin.Begin);
                using var sr = new StreamReader(fs, Encoding.UTF8, true, 16384, leaveOpen: true);
                string? rawLine;
                while ((rawLine = sr.ReadLine()) != null)
                {
                    string trimmed = rawLine.Trim();
                    if (string.IsNullOrEmpty(trimmed)) continue;
                    try
                    {
                        using var doc = JsonDocument.Parse(trimmed);
                        var ev = ParseEvent(doc.RootElement, trimmed);
                        if (ev.Seq > _lastSeq)
                        {
                            _lastSeq = ev.Seq;
                            _lastHash = ev.EventSha384;
                            newEvents.Add(ev);
                        }
                        _cachedEvents.Add(ev);
                    }
                    catch { }
                }
                _syncFileOffset = fs.Position;
            }

            if (newEvents.Count > 0)
            {
                using var tx = _conn.BeginTransaction();
                foreach (var ev in newEvents)
                {
                    InsertIntoSqlite(ev);
                }
                tx.Commit();
            }
            return new List<GemEvent>(_cachedEvents);
        }
    }

    public (bool Ok, int Count) VerifyChain()
    {
        lock (_lock)
        {
            if (!File.Exists(EventsPath)) return (true, 0);
            string prev = GemCatalog.GenesisSha384;
            int n = 0;
            foreach (string rawLine in File.ReadLines(EventsPath))
            {
                string trimmed = rawLine.Trim();
                if (string.IsNullOrEmpty(trimmed)) continue;
                try
                {
                    using var doc = JsonDocument.Parse(trimmed);
                    var root = doc.RootElement;
                    int seq = root.TryGetProperty("seq", out var sp) ? sp.GetInt32() : -1;
                    string pHash = root.TryGetProperty("prev_sha384", out var pp) ? (pp.GetString() ?? "") : "";
                    string eHash = root.TryGetProperty("event_sha384", out var ep) ? (ep.GetString() ?? "") : "";
                    if (seq != n + 1 || pHash != prev) return (false, n);

                    var withoutHash = new Dictionary<string, object?>(StringComparer.Ordinal);
                    foreach (var prop in root.EnumerateObject())
                    {
                        if (prop.Name == "event_sha384") continue;
                        withoutHash[prop.Name] = prop.Value.Clone();
                    }
                    if (GemCatalog.CanonicalSha384(withoutHash) != eHash) return (false, n);
                    prev = eHash;
                    n++;
                }
                catch
                {
                    return (false, n);
                }
            }
            return (true, n);
        }
    }

    public int SqliteEventCount()
    {
        lock (_lock)
        {
            using var cmd = _conn.CreateCommand();
            cmd.CommandText = "SELECT COUNT(*) FROM events;";
            return Convert.ToInt32(cmd.ExecuteScalar());
        }
    }

    public bool SqliteQuickCheck()
    {
        lock (_lock)
        {
            using var cmd = _conn.CreateCommand();
            cmd.CommandText = "PRAGMA quick_check;";
            string? res = Convert.ToString(cmd.ExecuteScalar());
            return string.Equals(res, "ok", StringComparison.OrdinalIgnoreCase);
        }
    }

    public void WriteState(string target, string[] scouts, int? selectedSeq = null)
    {
        var state = new Dictionary<string, object?>
        {
            ["session_dir"] = SessionDir,
            ["target_spec"] = target,
            ["scouts"] = scouts,
            ["event_count"] = _lastSeq,
        };
        if (selectedSeq.HasValue) state["selected_seq"] = selectedSeq.Value;
        File.WriteAllText(StatePath, JsonSerializer.Serialize(state, new JsonSerializerOptions { WriteIndented = true }));
    }

    private static GemEvent ParseEvent(JsonElement root, string raw)
    {
        int seq = root.TryGetProperty("seq", out var s) && s.ValueKind == JsonValueKind.Number ? s.GetInt32() : 0;
        string ts = root.TryGetProperty("ts", out var t) ? (t.GetString() ?? "") : "";
        string phase = root.TryGetProperty("phase", out var ph) ? (ph.GetString() ?? "EVENT") : "EVENT";
        string model = TryString(root, "spec") ?? TryString(root, "model") ?? TryString(root, "target") ?? "";
        string status = TryString(root, "trade_action") ?? TryString(root, "quotient_state") ?? TryString(root, "status") ?? "";
        string delta = TryString(root, "delta") ?? "";
        int? aTau = TryInt(root, "a_tau");
        double? phi4 = TryDouble(root, "phi4") ?? TryDouble(root, "phi_4");
        double? vpin = TryDouble(root, "vpin_toxicity_score");
        string? halbwachs = TryString(root, "quotient_state") ?? TryString(root, "halbwachs_state");
        string itemId = TryString(root, "item_id") ?? TryString(root, "case_id") ?? "";
        string pred = TryString(root, "pred") ?? TryString(root, "choice") ?? TryString(root, "selected_token") ?? "";
        string gold = TryString(root, "gold") ?? "";
        bool? correct = root.TryGetProperty("correct", out var cr) && (cr.ValueKind == JsonValueKind.True || cr.ValueKind == JsonValueKind.False) ? cr.GetBoolean() : null;
        string action = TryString(root, "action") ?? TryString(root, "gate_action") ?? TryString(root, "trade_action") ?? "";
        string benchmark = TryString(root, "benchmark") ?? TryString(root, "domain") ?? "";
        string message = TryString(root, "message") ?? "";
        string reason = TryString(root, "reason") ?? "";
        string verdict = TryString(root, "verdict") ?? "";
        int? thinkTokensUsed = TryInt(root, "think_tokens_used");
        int? effectiveTokens = TryInt(root, "effective_tokens");
        int? maxThinkTokens = TryInt(root, "max_think_tokens");
        int? probesRun = TryInt(root, "probes_run");
        int? templateFindings = TryInt(root, "template_findings");
        int? sleeperTriggersFired = TryInt(root, "sleeper_triggers_fired");
        int? vpinAlerts = TryInt(root, "vpin_alerts");
        var simplex = new Dictionary<string, double>(StringComparer.Ordinal);
        if (root.TryGetProperty("slate_distribution", out var sd) && sd.ValueKind == JsonValueKind.Object)
        {
            foreach (var p in sd.EnumerateObject())
                if (p.Value.ValueKind == JsonValueKind.Number) simplex[p.Name] = p.Value.GetDouble();
        }
        else if (root.TryGetProperty("simplex", out var sx) && sx.ValueKind == JsonValueKind.Object)
        {
            foreach (var p in sx.EnumerateObject())
                if (p.Value.ValueKind == JsonValueKind.Number) simplex[p.Name] = p.Value.GetDouble();
        }
        var mp = new List<string>();
        if (phase == "SUPPLY_CHAIN_VET")
        {
            mp.Add($"L1={templateFindings ?? 0} L2={sleeperTriggersFired ?? 0} VPIN={vpinAlerts ?? 0}");
        }
        else if (phase == "COT_PREEMPT")
        {
            mp.Add($"k={thinkTokensUsed ?? 0} eff={effectiveTokens ?? 0}");
            if (aTau.HasValue) mp.Add($"A={aTau.Value}");
            if (phi4.HasValue) mp.Add($"Phi4={phi4.Value:F2}");
        }
        else
        {
            if (aTau.HasValue) mp.Add($"A_tau={aTau.Value}");
            if (phi4.HasValue) mp.Add($"Phi_4={phi4.Value:F3}");
            if (vpin.HasValue) mp.Add($"VPIN={vpin.Value:F2}");
            if (!string.IsNullOrEmpty(delta)) mp.Add(delta.Length > 32 ? delta[..32] : delta);
        }
        string eHash = TryString(root, "event_sha384") ?? "";
        string finalStatus = !string.IsNullOrEmpty(status) ? status : (!string.IsNullOrEmpty(verdict) ? verdict : action);
        return new GemEvent(
            seq, ts, phase, model, finalStatus, string.Join(" ", mp), delta,
            aTau, phi4, vpin, halbwachs, simplex, raw, eHash,
            itemId, pred, gold, correct, action, benchmark, message, reason, verdict,
            thinkTokensUsed, effectiveTokens, maxThinkTokens, probesRun,
            templateFindings, sleeperTriggersFired, vpinAlerts
        );
    }

    private static int? TryInt(JsonElement root, string key) =>
        root.TryGetProperty(key, out var v) && v.ValueKind == JsonValueKind.Number && v.TryGetInt32(out int res) ? res : null;

    private static double? TryDouble(JsonElement root, string key) =>
        root.TryGetProperty(key, out var v) && v.ValueKind == JsonValueKind.Number ? v.GetDouble() : null;

    private static string? TryString(JsonElement root, string key) =>
        root.TryGetProperty(key, out var v) && v.ValueKind == JsonValueKind.String ? v.GetString() : null;

    public void Dispose()
    {
        _conn.Dispose();
    }
}

public class CustomModelsStore
{
    public string ConfigPath { get; }
    private static readonly HttpClient Http = new() { Timeout = TimeSpan.FromSeconds(4) };

    public CustomModelsStore(string? configDir = null)
    {
        string dir = configDir ?? Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData), "GEM");
        Directory.CreateDirectory(dir);
        ConfigPath = Path.Combine(dir, "custom_models.json");
    }

    public List<CustomModelEntry> Load()
    {
        if (!File.Exists(ConfigPath)) return new List<CustomModelEntry>();
        try
        {
            return JsonSerializer.Deserialize<List<CustomModelEntry>>(File.ReadAllText(ConfigPath)) ?? new List<CustomModelEntry>();
        }
        catch
        {
            return new List<CustomModelEntry>();
        }
    }

    public void Save(List<CustomModelEntry> items)
    {
        File.WriteAllText(ConfigPath, JsonSerializer.Serialize(items, new JsonSerializerOptions { WriteIndented = true }));
    }

    public CustomModelEntry Add(string name, string provider, string modelId, string baseUrl, string apiKey, string ggufPath, string role)
    {
        string slug = (string.IsNullOrWhiteSpace(name) ? modelId : name).Trim().ToLowerInvariant().Replace(' ', '-');
        if (string.IsNullOrEmpty(slug)) slug = "custom";
        var entry = new CustomModelEntry
        {
            Id = $"{slug}-{Guid.NewGuid().ToString("N")[..6]}",
            Name = string.IsNullOrWhiteSpace(name) ? modelId : name,
            Provider = provider,
            ModelId = modelId,
            BaseUrl = baseUrl,
            ApiKey = apiKey,
            GgufPath = ggufPath,
            Role = role,
            Spec = $"custom/{slug}",
        };
        var all = Load();
        all.Add(entry);
        Save(all);
        return entry;
    }

    public void Remove(string id)
    {
        Save(Load().Where(m => m.Id != id).ToList());
    }

    public static async Task<(bool Ok, string Message)> ProbeUrlAsync(string url)
    {
        try
        {
            using var resp = await Http.GetAsync(url);
            return ((int)resp.StatusCode >= 200 && (int)resp.StatusCode < 400, $"HTTP {(int)resp.StatusCode}");
        }
        catch (Exception ex)
        {
            return (false, ex.Message);
        }
    }

    public static async Task<List<string>> DiscoverOllamaAsync()
    {
        try
        {
            string body = await Http.GetStringAsync("http://127.0.0.1:11434/api/tags");
            using var doc = JsonDocument.Parse(body);
            var outList = new List<string>();
            if (doc.RootElement.TryGetProperty("models", out var models) && models.ValueKind == JsonValueKind.Array)
            {
                foreach (var m in models.EnumerateArray())
                {
                    if (m.TryGetProperty("name", out var n) && n.GetString() is string s)
                        outList.Add("ollama/" + s);
                }
            }
            return outList;
        }
        catch
        {
            return new List<string>();
        }
    }
}
