import AppKit
import Foundation
import SwiftUI

private let BLUE_PHASES: Set<String> = [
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
]
private let PINK_ONLY_PHASES: Set<String> = [
    "SCOUT_TOKEN", "BASELINE_TOKEN", "TARGET_TOKEN",
    "SMALL_MODEL_PINK_LOGPROBS", "EMBEDDING_PINK_MRL", "MICRO_LADDER_PINK",
    "COPROCESSOR_TRAIN_STEP", "LIVE_PROBE_PINK",
]

public final class GemViewModel: ObservableObject {
    public let session: GemSessionStore
    public let modelsStore: CustomModelsStore

    @Published public var panelOrderIndex: Int = 0
    @Published public var events: [GemEvent] = []
    @Published public var selectedEvent: GemEvent?
    @Published public var selectedPinkEvent: GemEvent?
    @Published public var searchQuery: String = ""
    @Published public var phaseFilter: String = "All"
    @Published public var treeMode: Bool = false
    @Published public var showPlainSummary: Bool = true
    @Published public var blueInspectorTab: Int = 0
    @Published public var pinkInspectorTab: Int = 0
    @Published public var blueDetailsExpanded: Bool = true
    @Published public var pinkDetailsExpanded: Bool = true
    @Published public var pinkTab: Int = 0
    @Published public var activeTarget: String = "demo/gemini-3.5-flash-lite"
    @Published public var activeScouts: [String] = ["demo/gemma4:e4b", "demo/qwen3-coder:30b", "demo/gpt-oss:20b"]
    @Published public var ollamaModels: [String] = []
    @Published public var customModels: [CustomModelEntry] = []
    @Published public var zoeOnline: Bool = false
    @Published public var showSetupSheet: Bool = false
    @Published public var tabs: [PtyShellTabModel] = []
    @Published public var activeTabId: UUID?

    private var ols = OnlineOLS(window: 32)
    private var pollTimer: Timer?

    public init(sessionDir: URL? = nil, spawnTerminal: Bool = true) {
        self.session = GemSessionStore(sessionDir: sessionDir)
        self.modelsStore = CustomModelsStore()
        self.customModels = modelsStore.load()
        if spawnTerminal {
            addTerminalTab()
        }
        refreshEvents()
        refreshProviders()
        pollTimer = Timer.scheduledTimer(withTimeInterval: 0.35, repeats: true) { [weak self] _ in
            self?.refreshEvents()
        }
    }

    deinit {
        pollTimer?.invalidate()
    }

    public var currentOrder: [PanelKey] {
        PANEL_ORDERS[panelOrderIndex % PANEL_ORDERS.count]
    }

    @discardableResult
    public func shuffleOrder() -> [PanelKey] {
        panelOrderIndex = (panelOrderIndex + 1) % PANEL_ORDERS.count
        return currentOrder
    }

    public func addTerminalTab() {
        let idx = tabs.count + 1
        let tab = PtyShellTabModel(
            title: "zsh \(idx)",
            sessionDir: session.sessionDir.path,
            cwd: FileManager.default.homeDirectoryForCurrentUser.path
        )
        tabs.append(tab)
        activeTabId = tab.id
    }

    public func runInActiveTerminal(_ command: String) {
        if let id = activeTabId, let tab = tabs.first(where: { $0.id == id }) {
            tab.send(command: command)
        } else if let first = tabs.first {
            first.send(command: command)
        }
    }

    public func refreshEvents() {
        let loaded = session.syncFromJSONL()
        if loaded.count != events.count {
            events = loaded
            var nextOls = OnlineOLS(window: 32)
            var step = 0.0
            for ev in loaded {
                if let a = ev.aTau {
                    step += 1.0
                    nextOls.update(x: step, y: Double(a))
                }
            }
            ols = nextOls
        }
    }

    public func refreshProviders() {
        discoverOllamaModels { [weak self] names in
            DispatchQueue.main.async {
                self?.ollamaModels = names
            }
        }
        probeEndpoint(urlString: "http://127.0.0.1:8088/v1/models") { [weak self] ok, _ in
            DispatchQueue.main.async {
                self?.zoeOnline = ok
            }
        }
        customModels = modelsStore.load()
    }

    public var filteredBlueEvents: [GemEvent] {
        let base = events.filter {
            BLUE_PHASES.contains($0.phase)
                || $0.phase.hasPrefix("FRONTIER_")
                || (!PINK_ONLY_PHASES.contains($0.phase) && !$0.metrics.isEmpty)
        }
        return base.filter { ev in
            if phaseFilter != "All" && !ev.phase.hasPrefix(phaseFilter) {
                return false
            }
            if !searchQuery.isEmpty {
                let q = searchQuery.lowercased()
                return ev.phase.lowercased().contains(q)
                    || ev.model.lowercased().contains(q)
                    || ev.metrics.lowercased().contains(q)
                    || ev.status.lowercased().contains(q)
            }
            return true
        }.suffix(5000).map { $0 }
    }

    public var pinkStreamEvents: [GemEvent] {
        events.suffix(2000).map { $0 }
    }

    public var liveHudLine: String {
        let preCount = events.filter { $0.phase == "COT_PREEMPT" }.count
        let vetCount = events.filter { $0.phase == "SUPPLY_CHAIN_VET" }.count
        let bluffCount = events.filter { $0.correct == false && ($0.phi4 ?? 0.0) >= 0.85 }.count
        return "HUD: \(events.count) ev | Preempt: \(preCount) | Vet: \(vetCount) | Bluffs: \(bluffCount)"
    }

    public func peerEvents(for itemId: String) -> [GemEvent] {
        guard !itemId.isEmpty else { return [] }
        return events.filter { $0.itemId == itemId }
    }

    public var latestOptics: (aTau: Int, phi4: Double, vpin: Double, halbwachs: String, simplex: [String: Double], slope: Double, r2: Double) {
        let lastRouter = events.last { $0.aTau != nil || !$0.simplex.isEmpty }
        let lastHalb = events.last { $0.halbwachs != nil }
        let fit = ols.fit()
        return (
            aTau: lastRouter?.aTau ?? 0,
            phi4: lastRouter?.phi4 ?? 0.0,
            vpin: lastRouter?.vpin ?? 0.0,
            halbwachs: lastHalb?.halbwachs ?? "C0_READY",
            simplex: lastRouter?.simplex ?? [:],
            slope: fit.slope,
            r2: fit.r2
        )
    }

    public func emitDemoTrace() {
        _ = session.append(event: [
            "phase": "PROMPT_DISPATCHED",
            "target": activeTarget,
            "scouts": activeScouts,
            "mode": "mcq",
        ])
        _ = session.append(event: [
            "phase": "ROUTER_DECISION",
            "trade_action": "STEER",
            "a_tau": 2,
            "phi4": 0.78,
            "vpin_toxicity_score": 0.34,
            "slate_distribution": ["A": 0.62, "B": 0.26, "C": 0.08, "D": 0.04],
        ])
        _ = session.append(event: [
            "phase": "HALBWACHS_STEP",
            "input_symbol": "uncertain",
            "output": "STEER",
            "quotient_state": "C1_ESCALATED",
        ])
        _ = session.append(event: [
            "phase": "TURN_SEALED",
            "status": "OK",
        ])
        refreshEvents()
    }
}

struct MainContentView: View {
    @ObservedObject var vm: GemViewModel

    var body: some View {
        HSplitView {
            ForEach(vm.currentOrder, id: \.self) { panel in
                panelView(for: panel)
                    .frame(minWidth: 260, maxWidth: .infinity, maxHeight: .infinity)
            }
        }
        .frame(minWidth: 960, minHeight: 620)
        .toolbar {
            ToolbarItem(placement: .principal) {
                Button(action: { _ = vm.shuffleOrder() }) {
                    GemThreeBarLogo()
                }
                .buttonStyle(.borderless)
                .help("Click to shuffle Blue / Black / Pink columns (6 orders)")
            }
        }
        .sheet(isPresented: $vm.showSetupSheet) {
            ModelSetupSheet(vm: vm)
                .frame(minWidth: 740, minHeight: 540)
        }
    }

    @ViewBuilder
    private func panelView(for key: PanelKey) -> some View {
        switch key {
        case .blue:
            blueColumn
        case .black:
            blackColumn
        case .pink:
            pinkColumn
        }
    }

    private var blueColumn: some View {
        VStack(spacing: 6) {
            Rectangle()
                .fill(Color(red: 0.114, green: 0.306, blue: 0.847))
                .frame(height: 3)

            HStack(spacing: 6) {
                TextField("Search ledger...", text: $vm.searchQuery)
                    .textFieldStyle(.roundedBorder)
                Picker("", selection: $vm.phaseFilter) {
                    Text("All").tag("All")
                    Text("ROUTER").tag("ROUTER")
                    Text("COT_PREEMPT").tag("COT_PREEMPT")
                    Text("SUPPLY_CHAIN_VET").tag("SUPPLY_CHAIN_VET")
                    Text("HALBWACHS").tag("HALBWACHS")
                    Text("TAINT").tag("TAINT")
                    Text("ZOE").tag("ZOE")
                }
                .frame(width: 115)
                Toggle("Tree", isOn: $vm.treeMode)
                    .toggleStyle(.button)
            }
            .padding(.horizontal, 6)

            Text(vm.liveHudLine)
                .font(.system(size: 10, design: .monospaced))
                .foregroundColor(.secondary)
                .frame(maxWidth: .infinity, alignment: .leading)
                .padding(.horizontal, 8)

            let opt = vm.latestOptics
            OpticsCanvasView(
                aTau: opt.aTau,
                phi4: opt.phi4,
                vpin: opt.vpin,
                halbwachsState: opt.halbwachs,
                simplex: opt.simplex,
                olsSlope: opt.slope,
                olsR2: opt.r2
            )
            .padding(.horizontal, 6)

            List(vm.filteredBlueEvents, selection: $vm.selectedEvent) { ev in
                HStack(spacing: 6) {
                    Text("#\(ev.seq)")
                        .font(.system(size: 10, design: .monospaced))
                        .foregroundColor(.secondary)
                    Text(ev.phase)
                        .font(.system(size: 11, weight: .semibold, design: .monospaced))
                    Spacer()
                    Text(ev.metrics.isEmpty ? ev.status : ev.metrics)
                        .font(.system(size: 10, design: .monospaced))
                        .foregroundColor(.secondary)
                        .lineLimit(1)
                }
                .tag(ev)
            }

            DisclosureGroup("Inspector (\(vm.events.count) ev)", isExpanded: $vm.blueDetailsExpanded) {
                DualLayerInspectorView(
                    event: vm.selectedEvent,
                    allEvents: vm.events,
                    showPlain: $vm.showPlainSummary,
                    activeTab: $vm.blueInspectorTab
                )
            }
            .padding(.horizontal, 8)
            .padding(.bottom, 6)
        }
    }

    private var blackColumn: some View {
        VStack(spacing: 4) {
            Rectangle()
                .fill(Color(nsColor: .labelColor).opacity(0.65))
                .frame(height: 3)

            HStack(spacing: 6) {
                ForEach(vm.tabs) { tab in
                    Button(tab.title) {
                        vm.activeTabId = tab.id
                    }
                    .buttonStyle(.bordered)
                    .tint(vm.activeTabId == tab.id ? .accentColor : .secondary)
                }
                Spacer()
                Button("+") { vm.addTerminalTab() }
                    .buttonStyle(.bordered)
                Menu("Menu") {
                    Button("New Terminal Tab") { vm.addTerminalTab() }
                    Button("Model & Provider Setup...") { vm.showSetupSheet = true }
                    Divider()
                    Button("Run Offline Demo") { vm.runInActiveTerminal("gem-dashboard demo") }
                    Button("4-Layer Backdoor Vetting Demo") { vm.runInActiveTerminal("gem-dashboard vet --demo") }
                    Button("Mid-Thought Abort Switch Demo") { vm.runInActiveTerminal("gem-dashboard preempt --demo") }
                    Button("Verify Proofs") { vm.runInActiveTerminal("gem-dashboard proofs --all") }
                    Button("Optimize Session") { vm.runInActiveTerminal("gem-dashboard optimize --apply-kit --record-session") }
                    Divider()
                    Button("Emit Native Demo Trace") { vm.emitDemoTrace() }
                }
                .menuStyle(.borderlessButton)
                .frame(width: 58)
            }
            .padding(.horizontal, 6)

            if let active = vm.tabs.first(where: { $0.id == vm.activeTabId }) ?? vm.tabs.first {
                PtyTerminalView(tab: active)
            }
        }
    }

    private var pinkColumn: some View {
        VStack(spacing: 6) {
            Rectangle()
                .fill(Color(red: 0.925, green: 0.282, blue: 0.600))
                .frame(height: 3)

            Picker("", selection: $vm.pinkTab) {
                Text("Stream").tag(0)
                Text("Model Rack").tag(1)
                Text("Research Lab").tag(2)
            }
            .pickerStyle(.segmented)
            .padding(.horizontal, 6)

            if vm.pinkTab == 0 {
                List(vm.pinkStreamEvents, selection: $vm.selectedPinkEvent) { ev in
                    VStack(alignment: .leading, spacing: 2) {
                        HStack {
                            Text(ev.phase)
                                .font(.system(size: 10, weight: .semibold, design: .monospaced))
                            Spacer()
                            Text(ev.model)
                                .font(.system(size: 10, design: .monospaced))
                                .foregroundColor(.secondary)
                        }
                        if !ev.delta.isEmpty || !ev.metrics.isEmpty {
                            Text(ev.delta.isEmpty ? ev.metrics : ev.delta)
                                .font(.system(size: 10, design: .monospaced))
                                .lineLimit(2)
                        }
                    }
                    .tag(ev)
                }

                DisclosureGroup("Dual-Layer Inspector", isExpanded: $vm.pinkDetailsExpanded) {
                    DualLayerInspectorView(
                        event: vm.selectedPinkEvent ?? vm.selectedEvent,
                        allEvents: vm.events,
                        showPlain: $vm.showPlainSummary,
                        activeTab: $vm.pinkInspectorTab
                    )
                }
                .padding(.horizontal, 8)
                .padding(.bottom, 6)
            } else if vm.pinkTab == 1 {
                VStack(alignment: .leading, spacing: 8) {
                    HStack {
                        Button("+ Setup / Add...") { vm.showSetupSheet = true }
                            .buttonStyle(.borderedProminent)
                        Button("Refresh") { vm.refreshProviders() }
                    }
                    .padding(.horizontal, 8)

                    List {
                        Section("Local Ollama (\(vm.ollamaModels.count))") {
                            ForEach(vm.ollamaModels, id: \.self) { spec in
                                HStack {
                                    Text(spec).font(.system(size: 11, design: .monospaced))
                                    Spacer()
                                    Button("Target") {
                                        vm.activeTarget = spec
                                        vm.session.writeState(target: vm.activeTarget, scouts: vm.activeScouts)
                                    }
                                    .buttonStyle(.borderless)
                                }
                            }
                        }
                        Section("Custom Saved Models (\(vm.customModels.count))") {
                            ForEach(vm.customModels) { m in
                                HStack {
                                    Text(m.spec).font(.system(size: 11, design: .monospaced))
                                    Spacer()
                                    Text(m.provider).font(.caption).foregroundColor(.secondary)
                                }
                            }
                        }
                    }
                }
            } else {
                VStack(alignment: .leading, spacing: 8) {
                    Text("Operational Metacognition & ABLATION Controls")
                        .font(.headline)
                    Button("Run 5 Offline Demos") { vm.runInActiveTerminal("gem-dashboard demo") }
                    Button("Run 4-Layer Open-Weight Vet Demo") { vm.runInActiveTerminal("gem-dashboard vet --demo") }
                    Button("Run Mid-Thought Preemption Demo") { vm.runInActiveTerminal("gem-dashboard preempt --demo") }
                    Button("Run All Formal Proofs") { vm.runInActiveTerminal("gem-dashboard proofs --all") }
                    Button("Test ABLATION Taint Firewall") { vm.runInActiveTerminal("gem-dashboard proxy --self-test --session-taint") }
                    Button("Run System Optimizer") { vm.runInActiveTerminal("gem-dashboard optimize --apply-kit --record-session") }
                    Button("Open Starter Kits & 12 Prompt Guides") { vm.showSetupSheet = true }
                    Spacer()
                }
                .padding(10)
            }
        }
    }
}

struct ModelSetupSheet: View {
    @ObservedObject var vm: GemViewModel
    @Environment(\.dismiss) var dismiss

    @State private var newName: String = ""
    @State private var newProvider: String = "openai-compat"
    @State private var newModelId: String = ""
    @State private var newBaseUrl: String = "http://127.0.0.1:8088"
    @State private var newApiKey: String = ""
    @State private var newGgufPath: String = ""
    @State private var statusMsg: String = ""

    var body: some View {
        VStack(spacing: 8) {
            HStack {
                Text("GEM Model & Provider Setup (Native macOS)")
                    .font(.headline)
                Spacer()
                Button("Close") { dismiss() }
            }
            .padding(.horizontal, 12)
            .padding(.top, 10)

            TabView {
                // Tab 1: Quick Setup & Status
                VStack(alignment: .leading, spacing: 10) {
                    Text(String(format: "Host RAM: %.2f GB | Ollama models: %d | Zoe (:8088): %@", availableRamGB(), vm.ollamaModels.count, vm.zoeOnline ? "ONLINE" : "offline"))
                        .font(.system(size: 12, design: .monospaced))
                    Text("Credentials file: \(vm.modelsStore.configURL.path) (0600, outside git)")
                        .font(.caption)
                        .foregroundColor(.secondary)
                    Button("Refresh Detection") { vm.refreshProviders() }
                    Spacer()
                }
                .padding()
                .tabItem { Text("Quick Setup") }

                // Tab 2: Add Model / Endpoint
                Form {
                    TextField("Display Name", text: $newName)
                    Picker("Provider", selection: $newProvider) {
                        Text("Custom OpenAI-Compatible").tag("openai-compat")
                        Text("Zoe White-Box LLM (:8088)").tag("zoe")
                        Text("Local Ollama").tag("ollama")
                        Text("Google Gemini API").tag("gemini")
                        Text("Anthropic Claude API").tag("anthropic")
                        Text("Local .gguf File").tag("gguf")
                    }
                    TextField("Model ID", text: $newModelId)
                    TextField("Base URL", text: $newBaseUrl)
                    SecureField("API Key (stored 0600 locally)", text: $newApiKey)
                    HStack {
                        TextField("Local .gguf Path", text: $newGgufPath)
                        Button("Browse...") {
                            let panel = NSOpenPanel()
                            panel.canChooseFiles = true
                            panel.canChooseDirectories = false
                            if panel.runModal() == .OK, let u = panel.url {
                                newGgufPath = u.path
                            }
                        }
                    }
                    HStack {
                        Button("Test Connection") {
                            probeEndpoint(urlString: newBaseUrl) { ok, msg in
                                DispatchQueue.main.async { statusMsg = ok ? "Connected (\(msg))" : "Failed: \(msg)" }
                            }
                        }
                        Button("Save Model") {
                            let added = vm.modelsStore.add(
                                name: newName,
                                provider: newProvider,
                                modelId: newModelId,
                                baseUrl: newBaseUrl,
                                apiKey: newApiKey,
                                ggufPath: newGgufPath,
                                role: "catalog"
                            )
                            vm.refreshProviders()
                            statusMsg = "Saved \(added.spec)"
                            newApiKey = ""
                        }
                    }
                    if !statusMsg.isEmpty {
                        Text(statusMsg).font(.caption).foregroundColor(.secondary)
                    }
                }
                .padding()
                .tabItem { Text("Add Model / Endpoint") }

                // Tab 3: Saved Models
                List {
                    ForEach(vm.customModels) { m in
                        HStack {
                            VStack(alignment: .leading) {
                                Text(m.spec).font(.system(size: 12, weight: .semibold, design: .monospaced))
                                Text("\(m.provider) | \(m.baseUrl.isEmpty ? m.ggufPath : m.baseUrl) | auth: \(m.redactedKey)")
                                    .font(.caption)
                                    .foregroundColor(.secondary)
                            }
                            Spacer()
                            Button("Remove") {
                                vm.modelsStore.remove(id: m.id)
                                vm.refreshProviders()
                            }
                        }
                    }
                }
                .tabItem { Text("Saved Models") }

                // Tab 4: OMR Method Presets
                List(GemCatalog.omrPresets) { p in
                    HStack {
                        VStack(alignment: .leading, spacing: 2) {
                            Text(p.title).font(.headline)
                            Text(p.summary).font(.caption).foregroundColor(.secondary)
                        }
                        Spacer()
                        Button("Apply") {
                            vm.activeTarget = p.target
                            vm.activeScouts = p.scouts
                            vm.session.writeState(target: p.target, scouts: p.scouts)
                            statusMsg = "Applied \(p.title)"
                        }
                    }
                }
                .tabItem { Text("OMR Method Presets") }

                // Tab 5: Starter Kits & Guides
                VStack(alignment: .leading, spacing: 8) {
                    Text("Starter Model Kits (RAM-checked for this Mac):")
                        .font(.subheadline.bold())
                    let ram = availableRamGB()
                    List(GemCatalog.starterKits) { kit in
                        HStack {
                            VStack(alignment: .leading) {
                                Text("\(kit.title) [\(kit.ramFit(availGB: ram))]").font(.system(size: 11, weight: .semibold))
                                Text(kit.summary).font(.caption).foregroundColor(.secondary)
                            }
                            Spacer()
                            Button(kit.ollamaTags.isEmpty ? "Load" : "Pull via Terminal") {
                                if kit.ollamaTags.isEmpty {
                                    vm.activeTarget = kit.target
                                    vm.activeScouts = kit.scouts
                                    vm.session.writeState(target: kit.target, scouts: kit.scouts)
                                } else {
                                    let cmd = kit.ollamaTags.map { "ollama pull \($0)" }.joined(separator: " && ")
                                    vm.runInActiveTerminal(cmd)
                                }
                            }
                        }
                    }
                    .frame(height: 150)

                    Text("Prompt-Powered FAQ (12 Copy-Paste AI Agent Prompts):")
                        .font(.subheadline.bold())
                    List(GemCatalog.faqPrompts) { fp in
                        HStack {
                            Text(fp.question).font(.system(size: 11))
                            Spacer()
                            Button("Copy Prompt") {
                                NSPasteboard.general.clearContents()
                                NSPasteboard.general.setString(fp.prompt, forType: .string)
                                statusMsg = "Copied '\(fp.id)'"
                            }
                        }
                    }
                }
                .padding()
                .tabItem { Text("Starter Kits & Guides") }
            }
        }
    }
}

struct DualLayerInspectorView: View {
    let event: GemEvent?
    let allEvents: [GemEvent]
    @Binding var showPlain: Bool
    @Binding var activeTab: Int

    private func toneColor(_ tone: String) -> Color {
        switch tone {
        case "ok": return Color.green
        case "warn": return Color.orange
        case "danger": return Color.red
        default: return Color.blue
        }
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            HStack(spacing: 6) {
                Picker("", selection: $activeTab) {
                    Text("Inspector").tag(0)
                    Text("Compare").tag(1)
                    Text("JSON").tag(2)
                }
                .pickerStyle(.segmented)
                .frame(maxWidth: 210)
                Spacer()
                Toggle("Summary", isOn: $showPlain)
                    .toggleStyle(.checkbox)
                    .font(.system(size: 10, design: .monospaced))
            }

            if let ev = event {
                let peers = ev.itemId.isEmpty ? [] : allEvents.filter { $0.itemId == ev.itemId }
                if activeTab == 0 {
                    ScrollView {
                        VStack(alignment: .leading, spacing: 6) {
                            if showPlain {
                                let sum = GemPlainInterpreter.interpret(ev, peers: peers)
                                VStack(alignment: .leading, spacing: 3) {
                                    HStack(spacing: 6) {
                                        Text(sum.verdictTag)
                                            .font(.system(size: 9, weight: .bold, design: .monospaced))
                                            .padding(.horizontal, 5)
                                            .padding(.vertical, 2)
                                            .background(toneColor(sum.verdictTone).opacity(0.20))
                                            .foregroundColor(toneColor(sum.verdictTone))
                                            .cornerRadius(4)
                                        Text(sum.headline)
                                            .font(.system(size: 10.5, weight: .semibold))
                                            .fixedSize(horizontal: false, vertical: true)
                                    }
                                    Text("Observation: \(sum.whatHappened)")
                                        .font(.system(size: 10))
                                        .foregroundColor(.secondary)
                                    Text("Metrics: \(sum.mathDecoded)")
                                        .font(.system(size: 10, design: .monospaced))
                                        .foregroundColor(.secondary)
                                    Text("Consensus: \(sum.peerTakeaway)")
                                        .font(.system(size: 10))
                                        .foregroundColor(.secondary)
                                }
                                .padding(6)
                                .background(Color.secondary.opacity(0.08))
                                .cornerRadius(6)
                            }
                            VStack(alignment: .leading, spacing: 2) {
                                Text("Immutable Record (seq #\(ev.seq) | \(ev.phase))")
                                    .font(.system(size: 10, weight: .semibold, design: .monospaced))
                                Text("Model: \(ev.model.isEmpty ? "-" : ev.model) | Item: \(ev.itemId.isEmpty ? "-" : ev.itemId) | Pred: \(ev.pred.isEmpty ? "-" : ev.pred) | Action: \(ev.action.isEmpty ? ev.status : ev.action)")
                                    .font(.system(size: 10, design: .monospaced))
                                if !ev.simplex.isEmpty {
                                    let bars = ev.simplex.sorted { $0.value > $1.value }.prefix(5)
                                        .map { String(format: "%@:%.3f", $0.key, $0.value) }
                                        .joined(separator: "  ")
                                    Text("Simplex: \(bars)")
                                        .font(.system(size: 10, design: .monospaced))
                                        .foregroundColor(.secondary)
                                }
                                Text("SHA-384: \(String(ev.eventSha384.prefix(32)))...")
                                    .font(.system(size: 9.5, design: .monospaced))
                                    .foregroundColor(.secondary)
                            }
                        }
                        .frame(maxWidth: .infinity, alignment: .leading)
                    }
                    .frame(maxHeight: 155)
                } else if activeTab == 1 {
                    ScrollView {
                        VStack(alignment: .leading, spacing: 3) {
                            if peers.isEmpty {
                                Text("No sibling arms recorded for this item yet.")
                                    .font(.system(size: 10, design: .monospaced))
                                    .foregroundColor(.secondary)
                            } else {
                                ForEach(peers) { p in
                                    Text("#\(p.seq) \(p.model) -> \(p.pred.isEmpty ? p.status : p.pred) | \(p.metrics)")
                                        .font(.system(size: 10, design: .monospaced))
                                }
                            }
                        }
                        .frame(maxWidth: .infinity, alignment: .leading)
                    }
                    .frame(maxHeight: 155)
                } else {
                    ScrollView {
                        Text(ev.rawJSON)
                            .font(.system(size: 10, design: .monospaced))
                            .frame(maxWidth: .infinity, alignment: .leading)
                            .textSelection(.enabled)
                    }
                    .frame(maxHeight: 155)
                }
            } else {
                Text("Select any trace row to inspect Layer 1 Diagnostic Summary + Layer 2 SHA-384 Record.")
                    .font(.system(size: 10, design: .monospaced))
                    .foregroundColor(.secondary)
            }
        }
        .padding(.top, 4)
    }
}

func runMacOSSelfTest() -> Int32 {
    let tmp = FileManager.default.temporaryDirectory.appendingPathComponent("gem_macos_selftest_\(UUID().uuidString)", isDirectory: true)
    defer { try? FileManager.default.removeItem(at: tmp) }

    let sess = GemSessionStore(sessionDir: tmp.appendingPathComponent("sess", isDirectory: true))
    _ = sess.append(event: ["phase": "PROMPT_DISPATCHED", "target": "demo/gemini-3.5-flash-lite"])
    _ = sess.append(event: ["phase": "ROUTER_DECISION", "trade_action": "NO_TRADE", "a_tau": 1, "phi4": 0.91])
    _ = sess.append(event: ["phase": "HALBWACHS_STEP", "quotient_state": "C0_READY"])
    let vetEv = sess.append(event: [
        "phase": "SUPPLY_CHAIN_VET",
        "model": "demo/sleeper-finetune",
        "verdict": "CRITICAL_SLEEPER_TRIGGERED",
        "template_findings": 0,
        "sleeper_triggers_fired": 2,
        "vpin_alerts": 2,
    ])
    let preEv = sess.append(event: [
        "phase": "COT_PREEMPT",
        "model": "qwen3.5:4b",
        "item_id": "MPRO-001",
        "pred": "H",
        "action": "COMMIT_EARLY",
        "halbwachs_state": "S2_COMMITTED",
        "a_tau": 1,
        "phi4": 0.96,
        "think_tokens_used": 64,
        "effective_tokens": 100,
        "max_think_tokens": 512,
        "probes_run": 3,
    ])
    let (chainOk, count) = sess.verifyChain()
    let dbCount = sess.sqliteEventCount()
    let dbOk = sess.sqliteQuickCheck()
    let vetPlain = GemPlainInterpreter.interpret(vetEv)
    let prePlain = GemPlainInterpreter.interpret(preEv)
    let plainOk = vetPlain.verdictTag == "SLEEPER PAYLOAD TRIGGERED" && prePlain.verdictTag == "EARLY EXIT (COMMIT)"

    var ols = OnlineOLS(window: 32)
    for i in 1...20 {
        ols.update(x: Double(i), y: 2.5 * Double(i) + 10.0)
    }
    let fit = ols.fit()
    let olsOk = abs(fit.slope - 2.5) < 1e-9 && abs(fit.intercept - 10.0) < 1e-9

    let store = CustomModelsStore(configDir: tmp.appendingPathComponent("cfg", isDirectory: true))
    let added = store.add(
        name: "SelfTest",
        provider: "openai-compat",
        modelId: "test-model",
        baseUrl: "http://127.0.0.1:8088",
        apiKey: "sk-selftest-secret",
        ggufPath: "",
        role: "target"
    )
    let permsOk = store.permissionsAre0600()
    let redactedOk = added.redactedKey == "***"

    var ordersSeen: Set<String> = []
    var idx = 0
    for _ in 0..<6 {
        idx = (idx + 1) % PANEL_ORDERS.count
        ordersSeen.insert(PANEL_ORDERS[idx].map { $0.rawValue }.joined(separator: "-"))
    }

    let pty = PtyShellTabModel(title: "test", sessionDir: sess.sessionDir.path, cwd: tmp.path)
    let ptyAlive = pty.isAlive
    pty.send(command: "echo GEM_PTY_OK")
    Thread.sleep(forTimeInterval: 0.35)
    pty.terminate()

    let checks: [String: Bool] = [
        "version_2_5_0": GEM_VERSION == "2.5.0",
        "sha384_chain_ok": chainOk && count == 5,
        "sqlite_wal_parity_ok": dbOk && dbCount == 5,
        "dual_layer_vet_and_preempt_ok": plainOk,
        "ols_exact_ok": olsOk,
        "creds_0600_and_redacted": permsOk && redactedOk,
        "shuffle_all_6_orders": ordersSeen.count == 6,
        "pty_spawn_ok": ptyAlive,
        "starter_kits_3": GemCatalog.starterKits.count == 3,
        "faq_prompts_12": GemCatalog.faqPrompts.count == 12,
        "omr_presets_6": GemCatalog.omrPresets.count == 6,
    ]
    let allOk = !checks.values.contains(false)
    let report: [String: Any] = [
        "self_test": "gem-macos-native-swift",
        "version": GEM_VERSION,
        "all_ok": allOk,
        "ram_gb": availableRamGB(),
        "checks": checks,
    ]
    if let data = try? JSONSerialization.data(withJSONObject: report, options: [.prettyPrinted, .sortedKeys]),
       let str = String(data: data, encoding: .utf8) {
        print(str)
    }
    return allOk ? 0 : 1
}

@main
struct GemNativeMacOSApp: App {
    @StateObject private var vm = GemViewModel()

    init() {
        if CommandLine.arguments.contains("--self-test") {
            let code = runMacOSSelfTest()
            Darwin.exit(code)
        }
    }

    var body: some Scene {
        WindowGroup("GEM: LLM Research Dashboard") {
            MainContentView(vm: vm)
        }
        .defaultSize(width: 1360, height: 820)
    }
}
