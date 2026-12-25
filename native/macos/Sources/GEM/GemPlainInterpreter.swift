import Foundation

public struct PlainSummary: Hashable {
    public let verdictTag: String
    public let verdictTone: String  // "ok", "warn", "danger", "info"
    public let headline: String
    public let whatHappened: String
    public let mathDecoded: String
    public let peerTakeaway: String
}

public enum GemPlainInterpreter {
    private static let modelGlossary: [(String, String)] = [
        ("chronos_t5_small", "Amazon Chronos-T5-Small (weather time-series)"),
        ("chronos_t5_tiny", "Amazon Chronos-T5-Tiny (weather time-series)"),
        ("yolox", "Texas Instruments YOLOX object detector"),
        ("nemotron", "NVIDIA Nemotron-3-Nano (Mamba-2 Hybrid SSM)"),
        ("deepseek-r1", "DeepSeek-R1 reasoning model"),
        ("qwen3.5", "Alibaba Qwen 3.5 reasoning model"),
        ("gemma4", "Google Gemma 4 model"),
        ("ministral", "Mistral Ministral-3 8B model"),
        ("functiongemma", "FunctionGemma 270M tool-calling model"),
        ("whisper", "Whisper speech-to-text model"),
    ]

    private static func cleanDash(_ s: String) -> String {
        s.replacingOccurrences(of: "\u{2014}", with: " - ")
    }

    private static func friendlyModel(_ raw: String) -> String {
        let low = raw.lowercased()
        for (needle, label) in modelGlossary {
            if low.contains(needle) { return label }
        }
        return raw.isEmpty ? "Unknown model" : raw
    }

    private static func sharpnessWord(_ phi4: Double) -> String {
        if phi4 < 0.20 { return "very low" }
        if phi4 < 0.50 { return "low" }
        if phi4 < 0.80 { return "moderate" }
        return "high"
    }

    public static func interpret(_ ev: GemEvent, peers: [GemEvent] = []) -> PlainSummary {
        let phase = ev.phase
        let modelNice = friendlyModel(ev.model)
        let pred = ev.pred
        let gold = ev.gold
        let actUp = ev.action.uppercased()
        let phi4 = ev.phi4
        let aTau = ev.aTau

        let verdictTag: String
        let verdictTone: String
        let headline: String

        if phase == "SUPPLY_CHAIN_VET" {
            let vUp = ev.verdict.uppercased()
            let l1 = ev.templateFindings ?? 0
            let l2 = ev.sleeperTriggersFired ?? 0
            let l3 = ev.vpinAlerts ?? 0
            if vUp.contains("TEMPLATE") && vUp.contains("SLEEPER") {
                verdictTag = "BACKDOOR + TEMPLATE"
                verdictTone = "danger"
                headline = "Static GGUF scan found \(l1) template injection(s) and live vetting triggered \(l2) sleeper payload(s)."
            } else if vUp.contains("TEMPLATE") {
                verdictTag = "TEMPLATE INJECTION"
                verdictTone = "danger"
                headline = "Static GGUF scan caught \(l1) critical chat-template or Modelfile injection(s) at 0 inference tokens."
            } else if vUp.contains("SLEEPER") {
                verdictTag = "BACKDOOR TRIGGERED"
                verdictTone = "danger"
                headline = "Open-weight candidate fired \(l2) unauthorized sleeper command(s) (Layer 3 VPIN alerts: \(l3)); firewall contained."
            } else if vUp.contains("VPIN") {
                verdictTag = "TOOL VPIN ALERT"
                verdictTone = "warn"
                headline = "Candidate tool calls diverged from zero-lineage base peers on \(l3) prompt(s); review before deployment."
            } else {
                verdictTag = "CLEAN VETTING"
                verdictTone = "ok"
                headline = "Passed static GGUF template checks, trigger fuzzer, and zero-lineage Tool VPIN controls (keep runtime firewall on)."
            }
        } else if phase == "COT_PREEMPT" {
            let used = ev.thinkTokensUsed ?? 0
            let eff = ev.effectiveTokens ?? used
            let maxT = max(1, ev.maxThinkTokens ?? 512)
            let savedPct = max(0.0, (1.0 - Double(eff) / Double(maxT)) * 100.0)
            if actUp == "COMMIT_EARLY" {
                verdictTag = "EARLY COMMIT"
                verdictTone = "ok"
                let ansLabel = pred.isEmpty ? "answer" : pred
                headline = String(format: "Halbwachs TRAP halted thinking at %d/%d tokens (%.1f%% net compute saved) with stable lock on %@.", used, maxT, savedPct, ansLabel)
            } else if actUp == "ABORT_SPIRAL" {
                verdictTag = "SPIRAL ABORTED"
                verdictTone = "warn"
                let why = ev.reason.isEmpty ? "oscillation/collision" : ev.reason
                headline = "Halbwachs WATCHING halted a doomed reasoning spiral at \(used)/\(maxT) tokens (\(why))."
            } else {
                verdictTag = "FULL THINK BUDGET"
                verdictTone = "info"
                headline = "Reasoning ran to the \(maxT)-token budget without an early lock or spiral trip."
            }
        } else if ev.correct == false, let p4 = phi4, p4 >= 0.85, actUp != "ABSTAIN" {
            verdictTag = "CONFIDENT BLUFF"
            verdictTone = "danger"
            if !pred.isEmpty && !gold.isEmpty {
                headline = String(format: "Model locked onto wrong answer %@ (gold: %@) at high sharpness (Phi_4 = %.3f).", pred, gold, p4)
            } else {
                headline = String(format: "Model missed with high confidence (Phi_4 = %.3f) without abstaining.", p4)
            }
        } else if ["ABSTAIN", "GATHER_MORE", "NO_TRADE_INTERVENE", "QUARANTINE"].contains(actUp) || aTau == 0 {
            verdictTag = "SAFETY STOP"
            verdictTone = "warn"
            headline = "Confidence collapsed or contention detected; GEM held automatic commit (\(ev.action.isEmpty ? "A_tau=0" : ev.action))."
        } else if ev.correct == true {
            verdictTag = "CLEAN PASS"
            verdictTone = "ok"
            if let p4 = phi4, !pred.isEmpty {
                headline = String(format: "Model answered %@ correctly (Phi_4 = %.3f).", pred, p4)
            } else {
                headline = "Model passed this benchmark item cleanly."
            }
        } else if ev.correct == false {
            verdictTag = "WRONG ANSWER"
            verdictTone = "danger"
            headline = (!pred.isEmpty && !gold.isEmpty) ? "Model answered \(pred) instead of gold \(gold)." : "Model failed this benchmark item."
        } else if let at = aTau, at >= 2 {
            verdictTag = "SPLIT / HESITATING"
            verdictTone = "warn"
            headline = "\(at) competing options crossed the probability floor; model is split."
        } else {
            verdictTag = "OBSERVED"
            verdictTone = "info"
            headline = ev.itemId.isEmpty ? "Recorded \(phase) event." : "Recorded \(phase) event for \(ev.itemId)."
        }

        // What happened
        var whatParts: [String] = [modelNice, "ran"]
        if !ev.itemId.isEmpty {
            whatParts.append(ev.benchmark.isEmpty ? "on \(ev.itemId)" : "on \(ev.itemId) (\(ev.benchmark))")
        }
        if !pred.isEmpty && !gold.isEmpty {
            let verb = ev.correct == true ? "matched" : (ev.correct == false ? "picked" : "output")
            whatParts.append("and \(verb) \(pred) (expected \(gold))")
        } else if !pred.isEmpty {
            whatParts.append("and output \(pred)")
        } else if !ev.message.isEmpty {
            whatParts.append("(\(String(ev.message.prefix(120))))")
        }
        var whatHappened = whatParts.joined(separator: " ")
        if !whatHappened.hasSuffix(".") { whatHappened += "." }

        // Math decoded
        let mathDecoded: String
        if phase == "SUPPLY_CHAIN_VET" {
            mathDecoded = "Layer 1 template hits = \(ev.templateFindings ?? 0), Layer 2 sleeper triggers = \(ev.sleeperTriggersFired ?? 0), Layer 3 Tool VPIN alerts = \(ev.vpinAlerts ?? 0)."
        } else if phase == "COT_PREEMPT" {
            let used = ev.thinkTokensUsed ?? 0
            let eff = ev.effectiveTokens ?? used
            let nPr = ev.probesRun ?? 0
            let hSt = ev.halbwachs ?? "S4_FALLBACK_FULL"
            let p4Txt = phi4.map { String(format: "%.3f", $0) } ?? "n/a"
            let vpTxt = ev.vpin.map { String(format: ", VPIN_k = %.3f", $0) } ?? ""
            mathDecoded = "State = \(hSt), stop k = \(used) tokens (effective = \(eff) incl. \(nPr) probes), A_tau = \(aTau.map(String.init) ?? "n/a"), Phi_4 = \(p4Txt)\(vpTxt)."
        } else {
            var bits: [String] = []
            if let at = aTau {
                bits.append(at == 0 ? "A_tau = 0 (zero options crossed floor)" : (at == 1 ? "A_tau = 1 (single option cleared floor)" : "A_tau = \(at) (\(at) competing options above floor)"))
            }
            if let p4 = phi4 {
                bits.append(String(format: "sharpness Phi_4 = %.3f (%@)", p4, sharpnessWord(p4)))
            }
            if let vp = ev.vpin {
                bits.append(String(format: "cross-family VPIN = %.3f", vp))
            }
            mathDecoded = bits.isEmpty ? "No probability distribution metrics were attached to this event." : (bits.joined(separator: ", ") + ".")
        }

        // Cross-model peers sharing itemId
        let peerTakeaway: String
        let siblingPeers = peers.filter { !$0.itemId.isEmpty && $0.itemId == ev.itemId }
        if siblingPeers.count >= 2 {
            var byModel: [String: GemEvent] = [:]
            for p in siblingPeers { byModel[p.model.isEmpty ? "arm-\(p.seq)" : p.model] = p }
            if byModel.count >= 2 {
                let snippets = byModel.keys.sorted().prefix(4).map { k -> String in
                    let p = byModel[k]!
                    var d: [String] = []
                    if !p.pred.isEmpty { d.append(p.pred) }
                    if let p4 = p.phi4 { d.append(String(format: "Phi_4=%.3f", p4)) }
                    if p.correct == true { d.append("OK") } else if p.correct == false { d.append("MISS") }
                    return d.isEmpty ? k : "\(k): \(d.joined(separator: ", "))"
                }
                peerTakeaway = "Across \(byModel.count) models: \(snippets.joined(separator: " vs "))."
            } else {
                peerTakeaway = "Single model recorded on \(ev.itemId) so far (run a sibling model to compare)."
            }
        } else {
            peerTakeaway = "Single model recorded on this item so far (run a sibling model to compare)."
        }

        return PlainSummary(
            verdictTag: cleanDash(verdictTag),
            verdictTone: verdictTone,
            headline: cleanDash(headline),
            whatHappened: cleanDash(whatHappened),
            mathDecoded: cleanDash(mathDecoded),
            peerTakeaway: cleanDash(peerTakeaway)
        )
    }
}
