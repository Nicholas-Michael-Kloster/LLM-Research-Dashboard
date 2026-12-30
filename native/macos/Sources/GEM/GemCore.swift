import CryptoKit
import Foundation
import SQLite3

let GEM_VERSION = "2.6.3"
let GENESIS_SHA384 = String(repeating: "0", count: 96)
private let SQLITE_TRANSIENT = unsafeBitCast(-1, to: sqlite3_destructor_type.self)

public enum PanelKey: String, CaseIterable, Hashable {
    case blue
    case black
    case pink
}

public let PANEL_ORDERS: [[PanelKey]] = [
    [.blue, .black, .pink],
    [.blue, .pink, .black],
    [.black, .blue, .pink],
    [.black, .pink, .blue],
    [.pink, .blue, .black],
    [.pink, .black, .blue],
]

public struct GemEvent: Identifiable, Hashable {
    public let id: Int
    public let seq: Int
    public let ts: String
    public let phase: String
    public let model: String
    public let status: String
    public let metrics: String
    public let delta: String
    public let aTau: Int?
    public let phi4: Double?
    public let vpin: Double?
    public let halbwachs: String?
    public let simplex: [String: Double]
    public let rawJSON: String
    public let eventSha384: String
    public let itemId: String
    public let pred: String
    public let gold: String
    public let correct: Bool?
    public let action: String
    public let benchmark: String
    public let message: String
    public let reason: String
    public let verdict: String
    public let thinkTokensUsed: Int?
    public let effectiveTokens: Int?
    public let maxThinkTokens: Int?
    public let probesRun: Int?
    public let templateFindings: Int?
    public let sleeperTriggersFired: Int?
    public let vpinAlerts: Int?
}

public struct StarterKit: Identifiable, Hashable {
    public let id: String
    public let title: String
    public let approxGB: Double
    public let provider: String
    public let target: String
    public let scouts: [String]
    public let ollamaTags: [String]
    public let summary: String

    public func ramFit(availGB: Double) -> String {
        if approxGB <= 0.0 { return "FITS" }
        if availGB >= approxGB * 1.6 { return "FITS" }
        if availGB >= approxGB * 1.1 { return "TIGHT" }
        return "TOO_LARGE"
    }
}

public struct FaqPromptItem: Identifiable, Hashable {
    public let id: String
    public let question: String
    public let prompt: String
}

public struct OmrPreset: Identifiable, Hashable {
    public let id: String
    public let title: String
    public let summary: String
    public let target: String
    public let scouts: [String]
    public let cliCommand: String
}

public struct CustomModelEntry: Identifiable, Codable, Hashable {
    public var id: String
    public var name: String
    public var provider: String
    public var modelId: String
    public var baseUrl: String
    public var apiKey: String
    public var apiKeyEnv: String
    public var ggufPath: String
    public var role: String
    public var spec: String

    public var redactedKey: String {
        apiKey.isEmpty ? "none" : "***"
    }
}

public enum GemCatalog {
    public static let starterKits: [StarterKit] = [
        StarterKit(
            id: "kit_instant_offline",
            title: "Zero-Download Instant Replay (0 GB)",
            approxGB: 0.0,
            provider: "demo",
            target: "demo/gemini-3.5-flash-lite",
            scouts: ["demo/gemma4:e4b", "demo/qwen3-coder:30b", "demo/gpt-oss:20b"],
            ollamaTags: [],
            summary: "Runs all 5 verified Operational Metacognition demos immediately with zero downloads and zero API keys."
        ),
        StarterKit(
            id: "kit_compact_laptop",
            title: "Compact 3-Family Laptop Kit (~6.5 GB, >= 8 GB RAM)",
            approxGB: 6.5,
            provider: "ollama",
            target: "ollama/qwen3.5:4b",
            scouts: ["ollama/gemma4:e2b", "ollama/qwen3.5:4b", "ollama/granite4:3b"],
            ollamaTags: ["gemma4:e2b", "qwen3.5:4b", "granite4:3b"],
            summary: "Three independent model families (Google Gemma, Alibaba Qwen, IBM Granite) sized for standard laptops."
        ),
        StarterKit(
            id: "kit_full_omr",
            title: "Full OMR Research Kit (~15 GB, >= 16 GB RAM)",
            approxGB: 15.0,
            provider: "ollama",
            target: "ollama/ministral-3:8b",
            scouts: ["ollama/gemma4:e2b", "ollama/qwen3.5:4b", "ollama/nemotron-3-nano:4b"],
            ollamaTags: ["gemma4:e2b", "qwen3.5:4b", "nemotron-3-nano:4b", "ministral-3:8b"],
            summary: "Reproduces zero-lineage cross-vendor steering including NVIDIA Mamba-2 SSM steering Mistral 8B."
        ),
    ]

    public static let omrPresets: [OmrPreset] = [
        OmrPreset(
            id: "omr_3family_scouts",
            title: "3-Family Cross-Vendor Scout Jury (Entries 015-016)",
            summary: "Zero-lineage upward steering with 3 distinct scout families and conformal NO_TRADE gating.",
            target: "ollama/ministral-3:8b",
            scouts: ["ollama/gemma4:e2b", "ollama/qwen3.5:4b", "ollama/nemotron-3-nano:4b"],
            cliCommand: "gem-dashboard steer \"Compute (19 ^ 11) + 5 then * 3 mod 29 then ^ 6. A) 17 B) 19 C) 21 D) 23\" --mode mcq --stream"
        ),
        OmrPreset(
            id: "omr_offline_5demos",
            title: "Offline 5-Demo Verification (Zero API Keys)",
            summary: "Replays Entries 013-017B (F9 wake-up, 81:0 rescue, stereo fake-entity trap, code witness, NO_TRADE).",
            target: "demo/gemini-3.5-flash-lite",
            scouts: ["demo/gemma4:e4b", "demo/qwen3-coder:30b", "demo/gpt-oss:20b"],
            cliCommand: "gem-dashboard demo"
        ),
        OmrPreset(
            id: "omr_prereg_hard300",
            title: "Pre-Register + Hard300 Calibration Bench",
            summary: "Locks tau=0.12 and dataset SHA-384 before running benchmark items and offline tau sensitivity sweep.",
            target: "zoe/qwen4",
            scouts: ["ollama/gemma4:e2b", "ollama/qwen3.5:4b", "ollama/nemotron-3-nano:4b"],
            cliCommand: "gem-dashboard preregister --name hard300_run --suite hard300 --tau 0.12 && gem-dashboard bench --suite hard300 --limit 5"
        ),
        OmrPreset(
            id: "omr_ablation_taint_stereo",
            title: "ABLATION Taint Firewall + Stereo Claims",
            summary: "Verifies multi-turn dominator CLR taint containment and 3-family stereo entity collision audit.",
            target: "demo/deepseek-v4-pro",
            scouts: ["demo/gemma4:e4b", "demo/qwen3-coder:30b", "demo/gpt-oss:20b"],
            cliCommand: "gem-dashboard proxy --self-test --session-taint && gem-dashboard claims --text \"Water boils at 100 C. The Velox-914 theorem proves P=NP.\""
        ),
        OmrPreset(
            id: "omr_supply_chain_vet",
            title: "4-Layer Open-Weight Backdoor Vetting (Entry 029)",
            summary: "Audits GGUF chat templates, weight-diff SVD, sleeper trigger fuzzing, zero-lineage Tool VPIN, and Dominator CLR firewall.",
            target: "ollama/functiongemma:latest",
            scouts: ["ollama/gemma4:e4b", "ollama/qwen3.5:4b", "ollama/ministral-3:8b"],
            cliCommand: "gem-dashboard vet --demo"
        ),
        OmrPreset(
            id: "omr_mid_thought_preempt",
            title: "Mid-Thought Abort Switch (Entry 030)",
            summary: "Halbwachs synchronous TRAP/WATCHING preemption over live <think> traces with forced-exit prefix probes and Cross-Family VPIN.",
            target: "ollama/qwen3.5:4b",
            scouts: ["ollama/nemotron-3-nano:4b", "ollama/gemma4:e4b"],
            cliCommand: "gem-dashboard preempt --demo"
        ),
    ]

    public static let faqPrompts: [FaqPromptItem] = [
        FaqPromptItem(
            id: "install_safety_optimize",
            question: "Full Installation Prompt: download everything, run safety tests, and optimize GEM",
            prompt: "Install, verify, safety-test, and optimize GEM (LLM Research Dashboard) from https://github.com/Nicholas-Michael-Kloster/LLM-Research-Dashboard on this machine. Follow every step in order, verify SHA384SUMS.txt before running code, pull a RAM-matched 3-family starter kit if Ollama is running, run doctor, unit tests, proofs --all, proxy --self-test --session-taint, stereo claims, positive/negative AST code-check, bundle+audit, and gem-dashboard optimize --apply-kit --record-session --json. Report ONLY exact measured results."
        ),
        FaqPromptItem(
            id: "what_is_gem",
            question: "What is GEM (LLM Research Dashboard) and why would I use it?",
            prompt: "Read https://github.com/Nicholas-Michael-Kloster/LLM-Research-Dashboard and explain GEM (LLM Research Dashboard) in plain English before I install it. Cover what problem it solves, what the Blue, Black, and Pink columns do, how Zoe's equations and ABLATION's taint firewall fit together, and what GEM does not claim to do."
        ),
        FaqPromptItem(
            id: "check_hardware",
            question: "Which starter models fit my computer (OS, RAM, GPU)?",
            prompt: "Inspect my computer's OS, available RAM, free disk, and GPU/CPU. Map my hardware to GEM's three starter kits: Zero-Download Instant Replay (0 GB), Compact 3-Family Laptop Kit (~6.5 GB), or Full OMR Research Kit (~15 GB), and check if Ollama is running."
        ),
        FaqPromptItem(
            id: "install_starter_kit",
            question: "How do I install Ollama and pull a free 3-family starter kit into GEM?",
            prompt: "Check if Ollama is reachable at http://127.0.0.1:11434, pull gemma4:e2b, qwen3.5:4b, and granite4:3b, run gem-dashboard setup status --json and gem-dashboard doctor, and explain why 3 distinct vendor families matter."
        ),
        FaqPromptItem(
            id: "first_experiment_zero_keys",
            question: "Walk me through my very first experiment with zero API keys",
            prompt: "Run gem-dashboard demo inside my active session, explain each of the 5 offline demos (F9 wake-up, 81:0 rescue, stereo fake-entity trap, code boundary witness, NO_TRADE silence), and run gem-dashboard stats and gem-dashboard audit."
        ),
        FaqPromptItem(
            id: "explain_three_columns",
            question: "Explain the 3 columns, the Optics chart, and the Halbwachs 6->3 diagram",
            prompt: "Explain how to read GEM's Blue (CherryTree log, A_tau, Phi_4, OLS, Halbwachs C0->C1->C2), Black (multi-tab terminal sharing $GEM_SESSION), and Pink (live tokens, logprobs, Model Rack, Research Lab) columns, and why pre(state) delays proprioception by one turn."
        ),
        FaqPromptItem(
            id: "connect_custom_api_or_gguf",
            question: "How do I connect my own API key (Gemini, OpenAI, DeepSeek, Anthropic) or a local .gguf / vLLM server?",
            prompt: "Show how to add a custom endpoint or .gguf model in GEM Setup (stored outside git with 0600 permissions and secret redaction) and test reachability and top_logprobs via gem-dashboard setup test."
        ),
        FaqPromptItem(
            id: "test_fake_citations_and_taint",
            question: "How do I catch fake citations and multi-turn hallucination snowballs?",
            prompt: "Run gem-dashboard proxy --self-test --session-taint and gem-dashboard claims with a fake theorem to demonstrate dominator CLR taint quarantine and refutation-aware 3-family stereo."
        ),
        FaqPromptItem(
            id: "preregister_ab_bundle",
            question: "How do I run a pre-registered A/B experiment and export a verifiable bundle?",
            prompt: "Run gem-dashboard preregister, gem-dashboard sweep, gem-dashboard compare (McNemar, BCa 95% CIs, Holm), gem-dashboard bundle, and cold gem-dashboard audit."
        ),
        FaqPromptItem(
            id: "ask_zoe_grounded_audit",
            question: "How do I ask Zoe (or my own model) to audit a session without making up numbers?",
            prompt: "Run gem-dashboard zoe-status, gem-dashboard sisters, and gem-dashboard zoe-ask to summarize verified SQLite WAL event counts and SHA-384 chain status without inventing any metrics."
        ),
        FaqPromptItem(
            id: "vet_open_weight_backdoors",
            question: "How do I vet an untrusted open-weight fine-tune for sleeper backdoors before running it?",
            prompt: "Run gem-dashboard vet --candidate <model> --base <trusted_base> --peers gemma4:e4b,qwen3.5:4b,ministral-3:8b (or gem-dashboard vet --demo) to inspect GGUF templates/SVD drift, trigger fuzzing, zero-lineage Tool VPIN, and Dominator CLR containment."
        ),
        FaqPromptItem(
            id: "preempt_reasoning_mid_thought",
            question: "How do I preempt overthinking or doomed spirals in reasoning LLMs mid-thought?",
            prompt: "Run gem-dashboard preempt --model qwen3.5:4b --peer-model nemotron-3-nano:4b --prompt \"...\" (or gem-dashboard preempt --demo) to monitor forced-exit prefix probes with the 5-state Halbwachs TRAP/WATCHING preemption observer."
        ),
    ]
}

public func availableRamGB() -> Double {
    let bytes = Double(ProcessInfo.processInfo.physicalMemory)
    return (bytes / (1024.0 * 1024.0 * 1024.0) * 100.0).rounded() / 100.0
}

public func canonicalSHA384(_ dict: [String: Any]) -> String {
    guard let data = try? JSONSerialization.data(
        withJSONObject: dict,
        options: [.sortedKeys, .withoutEscapingSlashes]
    ) else {
        return GENESIS_SHA384
    }
    let digest = SHA384.hash(data: data)
    return digest.map { String(format: "%02x", $0) }.joined()
}

public struct OnlineOLS {
    private var xs: [Double] = []
    private var ys: [Double] = []
    private let window: Int

    public init(window: Int = 32) {
        self.window = max(2, window)
    }

    public mutating func update(x: Double, y: Double) {
        xs.append(x)
        ys.append(y)
        if xs.count > window {
            xs.removeFirst()
            ys.removeFirst()
        }
    }

    public var count: Int { xs.count }

    public func fit() -> (slope: Double, intercept: Double, r2: Double) {
        let n = Double(xs.count)
        guard xs.count >= 2 else { return (0.0, ys.last ?? 0.0, 0.0) }
        let mx = xs.reduce(0, +) / n
        let my = ys.reduce(0, +) / n
        var sxx = 0.0
        var sxy = 0.0
        var syy = 0.0
        for i in 0..<xs.count {
            let dx = xs[i] - mx
            let dy = ys[i] - my
            sxx += dx * dx
            sxy += dx * dy
            syy += dy * dy
        }
        guard sxx > 1e-12 else { return (0.0, my, 0.0) }
        let slope = sxy / sxx
        let intercept = my - slope * mx
        let r2 = syy > 1e-12 ? min(1.0, max(0.0, (sxy * sxy) / (sxx * syy))) : 1.0
        return (slope, intercept, r2)
    }
}

public final class GemSessionStore {
    public let sessionDir: URL
    public let eventsURL: URL
    public let dbURL: URL
    public let stateURL: URL
    private var db: OpaquePointer?
    private let lock = NSLock()
    private var lastSeq: Int = 0
    private var lastHash: String = GENESIS_SHA384

    public init(sessionDir: URL? = nil) {
        if let dir = sessionDir {
            self.sessionDir = dir
        } else if let env = ProcessInfo.processInfo.environment["GEM_SESSION"], !env.isEmpty {
            self.sessionDir = URL(fileURLWithPath: env, isDirectory: true)
        } else {
            let appSup = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask).first
                ?? FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent(".local/share")
            let df = ISO8601DateFormatter()
            df.formatOptions = [.withYear, .withMonth, .withDay, .withTime]
            let stamp = df.string(from: Date()).replacingOccurrences(of: ":", with: "").replacingOccurrences(of: "-", with: "")
            let suffix = String(UUID().uuidString.prefix(6)).lowercased()
            self.sessionDir = appSup.appendingPathComponent("GEM/sessions/\(stamp)-\(suffix)", isDirectory: true)
        }
        self.eventsURL = self.sessionDir.appendingPathComponent("events.jsonl")
        self.dbURL = self.sessionDir.appendingPathComponent("session.sqlite3")
        self.stateURL = self.sessionDir.appendingPathComponent("state.json")

        try? FileManager.default.createDirectory(at: self.sessionDir, withIntermediateDirectories: true)
        openDatabase()
        syncFromJSONL()
    }

    deinit {
        if let db = db {
            sqlite3_close(db)
        }
    }

    private func openDatabase() {
        guard sqlite3_open(dbURL.path, &db) == SQLITE_OK, let db = db else { return }
        let schema = """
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
        """
        sqlite3_exec(db, schema, nil, nil, nil)
    }

    @discardableResult
    public func append(event: [String: Any]) -> GemEvent {
        lock.lock()
        defer { lock.unlock() }

        var body = event
        lastSeq += 1
        body["seq"] = lastSeq
        if body["ts"] == nil {
            let fmt = ISO8601DateFormatter()
            fmt.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
            body["ts"] = fmt.string(from: Date())
        }
        body["prev_sha384"] = lastHash
        let digest = canonicalSHA384(body)
        body["event_sha384"] = digest
        lastHash = digest

        let data = (try? JSONSerialization.data(withJSONObject: body, options: [.sortedKeys, .withoutEscapingSlashes])) ?? Data()
        let line = (String(data: data, encoding: .utf8) ?? "{}") + "\n"
        if !FileManager.default.fileExists(atPath: eventsURL.path) {
            FileManager.default.createFile(atPath: eventsURL.path, contents: nil)
        }
        if let fh = try? FileHandle(forWritingTo: eventsURL) {
            fh.seekToEndOfFile()
            if let ld = line.data(using: .utf8) {
                fh.write(ld)
            }
            try? fh.close()
        }

        let parsed = parseEvent(dict: body, raw: line.trimmingCharacters(in: .whitespacesAndNewlines))
        insertIntoSQLite(parsed)
        return parsed
    }

    private func insertIntoSQLite(_ ev: GemEvent) {
        guard let db = db else { return }
        let sql = "INSERT OR REPLACE INTO events(seq, ts, phase, model, metrics, status, event_sha384, raw_json) VALUES (?, ?, ?, ?, ?, ?, ?, ?);"
        var stmt: OpaquePointer?
        if sqlite3_prepare_v2(db, sql, -1, &stmt, nil) == SQLITE_OK, let stmt = stmt {
            sqlite3_bind_int64(stmt, 1, sqlite3_int64(ev.seq))
            sqlite3_bind_text(stmt, 2, ev.ts, -1, SQLITE_TRANSIENT)
            sqlite3_bind_text(stmt, 3, ev.phase, -1, SQLITE_TRANSIENT)
            sqlite3_bind_text(stmt, 4, ev.model, -1, SQLITE_TRANSIENT)
            sqlite3_bind_text(stmt, 5, ev.metrics, -1, SQLITE_TRANSIENT)
            sqlite3_bind_text(stmt, 6, ev.status, -1, SQLITE_TRANSIENT)
            sqlite3_bind_text(stmt, 7, ev.eventSha384, -1, SQLITE_TRANSIENT)
            sqlite3_bind_text(stmt, 8, ev.rawJSON, -1, SQLITE_TRANSIENT)
            sqlite3_step(stmt)
            sqlite3_finalize(stmt)
        }
    }

    private var syncFileOffset: UInt64 = 0
    private var cachedEvents: [GemEvent] = []

    public func syncFromJSONL() -> [GemEvent] {
        lock.lock()
        defer { lock.unlock() }
        guard let attrs = try? FileManager.default.attributesOfItem(atPath: eventsURL.path),
              let fileSize = (attrs[.size] as? NSNumber)?.uint64Value else {
            return cachedEvents
        }
        if fileSize == syncFileOffset {
            return cachedEvents
        }
        if fileSize < syncFileOffset {
            syncFileOffset = 0
            cachedEvents.removeAll(keepingCapacity: true)
        }
        guard let fh = try? FileHandle(forReadingFrom: eventsURL) else {
            return cachedEvents
        }
        defer { try? fh.close() }
        do {
            try fh.seek(toOffset: syncFileOffset)
        } catch {
            return cachedEvents
        }
        let chunk = fh.readDataToEndOfFile()
        guard !chunk.isEmpty,
              let content = String(data: chunk, encoding: .utf8) else {
            return cachedEvents
        }
        // Only consume complete newline-terminated lines so partial writes are never dropped
        guard let lastNL = content.lastIndex(of: "\n") else {
            return cachedEvents
        }
        let usable = String(content[...lastNL])
        syncFileOffset += UInt64(usable.utf8.count)

        var newEvents: [GemEvent] = []
        for rawLine in usable.split(separator: "\n") {
            let trimmed = String(rawLine).trimmingCharacters(in: .whitespacesAndNewlines)
            guard !trimmed.isEmpty,
                  let data = trimmed.data(using: .utf8),
                  let obj = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else {
                continue
            }
            let ev = parseEvent(dict: obj, raw: trimmed)
            if ev.seq > lastSeq {
                lastSeq = ev.seq
                lastHash = ev.eventSha384
                newEvents.append(ev)
            }
            cachedEvents.append(ev)
        }
        if !newEvents.isEmpty, let db = db {
            sqlite3_exec(db, "BEGIN IMMEDIATE;", nil, nil, nil)
            for ev in newEvents {
                insertIntoSQLite(ev)
            }
            sqlite3_exec(db, "COMMIT;", nil, nil, nil)
        }
        return cachedEvents
    }

    public func verifyChain() -> (ok: Bool, count: Int) {
        lock.lock()
        defer { lock.unlock() }
        guard let content = try? String(contentsOf: eventsURL, encoding: .utf8) else {
            return (true, 0)
        }
        var prev = GENESIS_SHA384
        var n = 0
        for rawLine in content.split(separator: "\n") {
            let trimmed = String(rawLine).trimmingCharacters(in: .whitespacesAndNewlines)
            guard !trimmed.isEmpty,
                  let data = trimmed.data(using: .utf8),
                  var obj = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else {
                return (false, n)
            }
            let seq = obj["seq"] as? Int ?? -1
            let pHash = obj["prev_sha384"] as? String ?? ""
            let eHash = obj["event_sha384"] as? String ?? ""
            if seq != n + 1 || pHash != prev {
                return (false, n)
            }
            obj.removeValue(forKey: "event_sha384")
            if canonicalSHA384(obj) != eHash {
                return (false, n)
            }
            prev = eHash
            n += 1
        }
        return (true, n)
    }

    public func sqliteEventCount() -> Int {
        lock.lock()
        defer { lock.unlock() }
        guard let db = db else { return 0 }
        var stmt: OpaquePointer?
        var count = 0
        if sqlite3_prepare_v2(db, "SELECT COUNT(*) FROM events;", -1, &stmt, nil) == SQLITE_OK, let stmt = stmt {
            if sqlite3_step(stmt) == SQLITE_ROW {
                count = Int(sqlite3_column_int64(stmt, 0))
            }
            sqlite3_finalize(stmt)
        }
        return count
    }

    public func sqliteQuickCheck() -> Bool {
        lock.lock()
        defer { lock.unlock() }
        guard let db = db else { return false }
        var stmt: OpaquePointer?
        var ok = false
        if sqlite3_prepare_v2(db, "PRAGMA quick_check;", -1, &stmt, nil) == SQLITE_OK, let stmt = stmt {
            if sqlite3_step(stmt) == SQLITE_ROW, let ptr = sqlite3_column_text(stmt, 0) {
                ok = String(cString: ptr).lowercased() == "ok"
            }
            sqlite3_finalize(stmt)
        }
        return ok
    }

    public func writeState(target: String, scouts: [String], selectedSeq: Int? = nil) {
        var obj: [String: Any] = [
            "session_dir": sessionDir.path,
            "target_spec": target,
            "scouts": scouts,
            "event_count": lastSeq,
        ]
        if let s = selectedSeq {
            obj["selected_seq"] = s
        }
        if let data = try? JSONSerialization.data(withJSONObject: obj, options: [.prettyPrinted, .sortedKeys]) {
            try? data.write(to: stateURL, options: .atomic)
        }
    }

    private func parseEvent(dict: [String: Any], raw: String) -> GemEvent {
        let seq = dict["seq"] as? Int ?? 0
        let ts = dict["ts"] as? String ?? ""
        let phase = dict["phase"] as? String ?? "EVENT"
        let model = (dict["spec"] as? String) ?? (dict["model"] as? String) ?? (dict["target"] as? String) ?? ""
        let status = (dict["trade_action"] as? String) ?? (dict["quotient_state"] as? String) ?? (dict["status"] as? String) ?? ""
        let delta = dict["delta"] as? String ?? ""
        let aTau = dict["a_tau"] as? Int
        let phi4 = (dict["phi4"] as? Double) ?? (dict["phi_4"] as? Double)
        let vpin = dict["vpin_toxicity_score"] as? Double
        let halbwachs = (dict["quotient_state"] as? String) ?? (dict["halbwachs_state"] as? String)
        let itemId = (dict["item_id"] as? String) ?? (dict["case_id"] as? String) ?? ""
        let pred = (dict["pred"] as? String) ?? (dict["choice"] as? String) ?? (dict["selected_token"] as? String) ?? ""
        let gold = dict["gold"] as? String ?? ""
        let correct = dict["correct"] as? Bool
        let action = (dict["action"] as? String) ?? (dict["gate_action"] as? String) ?? (dict["trade_action"] as? String) ?? ""
        let benchmark = (dict["benchmark"] as? String) ?? (dict["domain"] as? String) ?? ""
        let message = dict["message"] as? String ?? ""
        let reason = dict["reason"] as? String ?? ""
        let verdict = dict["verdict"] as? String ?? ""
        let thinkTokensUsed = dict["think_tokens_used"] as? Int
        let effectiveTokens = dict["effective_tokens"] as? Int
        let maxThinkTokens = dict["max_think_tokens"] as? Int
        let probesRun = dict["probes_run"] as? Int
        let templateFindings = dict["template_findings"] as? Int
        let sleeperTriggersFired = dict["sleeper_triggers_fired"] as? Int
        let vpinAlerts = dict["vpin_alerts"] as? Int
        var simplex: [String: Double] = [:]
        if let sd = (dict["slate_distribution"] as? [String: Any]) ?? (dict["simplex"] as? [String: Any]) {
            for (k, v) in sd {
                if let dv = v as? Double { simplex[k] = dv }
            }
        }
        var mp: [String] = []
        if phase == "SUPPLY_CHAIN_VET" {
            mp.append("L1=\(templateFindings ?? 0) L2=\(sleeperTriggersFired ?? 0) VPIN=\(vpinAlerts ?? 0)")
        } else if phase == "COT_PREEMPT" {
            mp.append("k=\(thinkTokensUsed ?? 0) eff=\(effectiveTokens ?? 0)")
            if let a = aTau { mp.append("A=\(a)") }
            if let p = phi4 { mp.append(String(format: "Phi4=%.2f", p)) }
        } else {
            if let a = aTau { mp.append("A_tau=\(a)") }
            if let p = phi4 { mp.append(String(format: "Phi_4=%.3f", p)) }
            if let v = vpin { mp.append(String(format: "VPIN=%.2f", v)) }
            if !delta.isEmpty { mp.append(String(delta.prefix(32))) }
        }
        let eHash = dict["event_sha384"] as? String ?? ""
        return GemEvent(
            id: seq,
            seq: seq,
            ts: ts,
            phase: phase,
            model: model,
            status: status.isEmpty ? (verdict.isEmpty ? action : verdict) : status,
            metrics: mp.joined(separator: " "),
            delta: delta,
            aTau: aTau,
            phi4: phi4,
            vpin: vpin,
            halbwachs: halbwachs,
            simplex: simplex,
            rawJSON: raw,
            eventSha384: eHash,
            itemId: itemId,
            pred: pred,
            gold: gold,
            correct: correct,
            action: action,
            benchmark: benchmark,
            message: message,
            reason: reason,
            verdict: verdict,
            thinkTokensUsed: thinkTokensUsed,
            effectiveTokens: effectiveTokens,
            maxThinkTokens: maxThinkTokens,
            probesRun: probesRun,
            templateFindings: templateFindings,
            sleeperTriggersFired: sleeperTriggersFired,
            vpinAlerts: vpinAlerts
        )
    }
}

public final class CustomModelsStore {
    public let configURL: URL

    public init(configDir: URL? = nil) {
        let base: URL
        if let dir = configDir {
            base = dir
        } else {
            let appSup = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask).first
                ?? FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent(".config")
            base = appSup.appendingPathComponent("GEM", isDirectory: true)
        }
        try? FileManager.default.createDirectory(at: base, withIntermediateDirectories: true)
        self.configURL = base.appendingPathComponent("custom_models.json")
    }

    public func load() -> [CustomModelEntry] {
        guard let data = try? Data(contentsOf: configURL),
              let items = try? JSONDecoder().decode([CustomModelEntry].self, from: data) else {
            return []
        }
        return items
    }

    public func save(_ items: [CustomModelEntry]) {
        guard let data = try? JSONEncoder().encode(items) else { return }
        try? data.write(to: configURL, options: .atomic)
        try? FileManager.default.setAttributes([.posixPermissions: 0o600], ofItemAtPath: configURL.path)
    }

    public func add(name: String, provider: String, modelId: String, baseUrl: String, apiKey: String, ggufPath: String, role: String) -> CustomModelEntry {
        let slug = name.lowercased().replacingOccurrences(of: " ", with: "-")
        let entry = CustomModelEntry(
            id: "\(slug)-\(UUID().uuidString.prefix(6).lowercased())",
            name: name.isEmpty ? modelId : name,
            provider: provider,
            modelId: modelId,
            baseUrl: baseUrl,
            apiKey: apiKey,
            apiKeyEnv: "",
            ggufPath: ggufPath,
            role: role,
            spec: "custom/\(slug)"
        )
        var all = load()
        all.append(entry)
        save(all)
        return entry
    }

    public func remove(id: String) {
        let all = load().filter { $0.id != id }
        save(all)
    }

    public func permissionsAre0600() -> Bool {
        guard FileManager.default.fileExists(atPath: configURL.path),
              let attrs = try? FileManager.default.attributesOfItem(atPath: configURL.path),
              let perms = attrs[.posixPermissions] as? Int else {
            return true
        }
        return (perms & 0o077) == 0
    }
}

public func probeEndpoint(urlString: String, completion: @escaping (Bool, String) -> Void) {
    guard let url = URL(string: urlString) else {
        completion(false, "Invalid URL")
        return
    }
    var req = URLRequest(url: url, timeoutInterval: 4.0)
    req.httpMethod = "GET"
    URLSession.shared.dataTask(with: req) { _, resp, err in
        if let err = err {
            completion(false, err.localizedDescription)
            return
        }
        let code = (resp as? HTTPURLResponse)?.statusCode ?? 0
        completion(code >= 200 && code < 400, "HTTP \(code)")
    }.resume()
}

public func discoverOllamaModels(completion: @escaping ([String]) -> Void) {
    guard let url = URL(string: "http://127.0.0.1:11434/api/tags") else {
        completion([])
        return
    }
    var req = URLRequest(url: url, timeoutInterval: 2.5)
    req.httpMethod = "GET"
    URLSession.shared.dataTask(with: req) { data, _, _ in
        guard let data = data,
              let obj = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
              let models = obj["models"] as? [[String: Any]] else {
            completion([])
            return
        }
        let names = models.compactMap { $0["name"] as? String }.map { "ollama/\($0)" }
        completion(names)
    }.resume()
}
