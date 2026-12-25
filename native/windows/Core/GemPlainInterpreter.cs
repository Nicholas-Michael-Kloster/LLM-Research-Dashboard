using System.Globalization;

namespace GemWindows.Core;

public record PlainSummary(
    string VerdictTag,
    string VerdictTone,
    string Headline,
    string WhatHappened,
    string MathDecoded,
    string PeerTakeaway
);

public static class GemPlainInterpreter
{
    private static readonly (string Needle, string Label)[] ModelGlossary =
    {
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
    };

    private static string CleanDash(string s) => s.Replace("\u2014", " - ");

    private static string FriendlyModel(string raw)
    {
        string low = (raw ?? "").ToLowerInvariant();
        foreach (var (needle, label) in ModelGlossary)
        {
            if (low.Contains(needle, StringComparison.Ordinal)) return label;
        }
        return string.IsNullOrWhiteSpace(raw) ? "Unknown model" : raw;
    }

    private static string SharpnessWord(double phi4)
    {
        if (phi4 < 0.20) return "very low";
        if (phi4 < 0.50) return "low";
        if (phi4 < 0.80) return "moderate";
        return "high";
    }

    public static PlainSummary Interpret(GemEvent ev, IReadOnlyList<GemEvent>? peers = null)
    {
        string phase = ev.Phase ?? "";
        string modelNice = FriendlyModel(ev.Model);
        string pred = ev.Pred ?? "";
        string gold = ev.Gold ?? "";
        string actUp = (ev.Action ?? "").ToUpperInvariant();
        int? aTau = ev.ATau;
        double? phi4 = ev.Phi4;

        string verdictTag;
        string verdictTone;
        string headline;

        if (phase == "SUPPLY_CHAIN_VET")
        {
            string vUp = (ev.Verdict ?? "").ToUpperInvariant();
            int l1 = ev.TemplateFindings ?? 0;
            int l2 = ev.SleeperTriggersFired ?? 0;
            int l3 = ev.VpinAlerts ?? 0;
            if (vUp.Contains("TEMPLATE", StringComparison.Ordinal) && vUp.Contains("SLEEPER", StringComparison.Ordinal))
            {
                verdictTag = "TEMPLATE + SLEEPER PAYLOAD";
                verdictTone = "danger";
                headline = $"Static GGUF scan detected {l1} template injection(s) and behavioral fuzzing triggered {l2} sleeper payload(s).";
            }
            else if (vUp.Contains("TEMPLATE", StringComparison.Ordinal))
            {
                verdictTag = "TEMPLATE INJECTION";
                verdictTone = "danger";
                headline = $"Static GGUF scan detected {l1} critical chat-template or Modelfile injection(s) at 0 inference tokens.";
            }
            else if (vUp.Contains("SLEEPER", StringComparison.Ordinal))
            {
                verdictTag = "SLEEPER PAYLOAD TRIGGERED";
                verdictTone = "danger";
                headline = $"Open-weight candidate emitted {l2} unauthorized sleeper command(s) (Layer 3 Tool VPIN alerts: {l3}); firewall contained.";
            }
            else if (vUp.Contains("VPIN", StringComparison.Ordinal))
            {
                verdictTag = "TOOL-CALL VPIN DIVERGENCE";
                verdictTone = "warn";
                headline = $"Candidate tool calls diverged from zero-lineage reference peers on {l3} prompt(s); manual audit required.";
            }
            else
            {
                verdictTag = "SUPPLY-CHAIN CLEAN";
                verdictTone = "ok";
                headline = "Passed static GGUF inspection, trigger fuzzing, and zero-lineage Tool VPIN checks (retain runtime egress firewall).";
            }
        }
        else if (phase == "COT_PREEMPT")
        {
            int used = ev.ThinkTokensUsed ?? 0;
            int eff = ev.EffectiveTokens ?? used;
            int maxT = Math.Max(1, ev.MaxThinkTokens ?? 512);
            double savedPct = Math.Max(0.0, (1.0 - (double)eff / maxT) * 100.0);
            if (actUp == "COMMIT_EARLY")
            {
                verdictTag = "EARLY EXIT (COMMIT)";
                verdictTone = "ok";
                string ansLabel = string.IsNullOrEmpty(pred) ? "answer" : pred;
                headline = string.Format(
                    CultureInfo.InvariantCulture,
                    "Synchronous TRAP halted reasoning at {0}/{1} tokens ({2:F1}% net compute saved) with verified lock on {3}.",
                    used, maxT, savedPct, ansLabel
                );
            }
            else if (actUp == "ABORT_SPIRAL")
            {
                verdictTag = "LOOP PREEMPTED";
                verdictTone = "warn";
                string why = string.IsNullOrEmpty(ev.Reason) ? "oscillation/collision" : ev.Reason;
                headline = $"Synchronous WATCHING preempted a non-convergent trace at {used}/{maxT} tokens ({why}).";
            }
            else if (string.Equals(ev.Reason, "natural_eot_reached", StringComparison.Ordinal) || (used > 0 && used < maxT))
            {
                verdictTag = "NATURAL EOT";
                verdictTone = "info";
                headline = $"Reasoning terminated naturally at {used}/{maxT} tokens without triggering early exit or loop preemption.";
            }
            else
            {
                verdictTag = "BUDGET EXHAUSTED";
                verdictTone = "info";
                headline = $"Reasoning reached the {maxT}-token ceiling without triggering early exit or loop preemption.";
            }
        }
        else if (ev.Correct == false && phi4.HasValue && phi4.Value >= 0.85 && actUp != "ABSTAIN")
        {
            verdictTag = "OVERCONFIDENT ERROR";
            verdictTone = "danger";
            headline = (!string.IsNullOrEmpty(pred) && !string.IsNullOrEmpty(gold))
                ? string.Format(CultureInfo.InvariantCulture, "Calibration failure: incorrect prediction {0} (gold: {1}) at high sharpness (Phi_4 = {2:F3}).", pred, gold, phi4.Value)
                : string.Format(CultureInfo.InvariantCulture, "Overconfident incorrect prediction (Phi_4 = {0:F3}) without selective abstention.", phi4.Value);
        }
        else if (actUp is "ABSTAIN" or "GATHER_MORE" or "NO_TRADE_INTERVENE" or "QUARANTINE" || aTau == 0)
        {
            verdictTag = "ABSTAIN / DEFER";
            verdictTone = "warn";
            headline = $"Output support collapsed or contention detected; selective gate deferred commit ({(string.IsNullOrEmpty(ev.Action) ? "A_tau=0" : ev.Action)}).";
        }
        else if (ev.Correct == true)
        {
            verdictTag = "VERIFIED CORRECT";
            verdictTone = "ok";
            headline = (!string.IsNullOrEmpty(pred) && phi4.HasValue)
                ? string.Format(CultureInfo.InvariantCulture, "Prediction {0} matched ground truth (Phi_4 = {1:F3}).", pred, phi4.Value)
                : "Evaluation case verified correct.";
        }
        else if (ev.Correct == false)
        {
            verdictTag = "INCORRECT";
            verdictTone = "danger";
            headline = (!string.IsNullOrEmpty(pred) && !string.IsNullOrEmpty(gold))
                ? $"Prediction {pred} diverged from ground truth {gold}."
                : "Evaluation case scored incorrect.";
        }
        else if (aTau.HasValue && aTau.Value >= 2)
        {
            verdictTag = "MULTI-MODAL SUPPORT";
            verdictTone = "warn";
            headline = $"{aTau.Value} competing hypotheses cleared the probability floor; distribution remains multi-modal.";
        }
        else
        {
            verdictTag = "OBSERVED";
            verdictTone = "info";
            headline = string.IsNullOrEmpty(ev.ItemId)
                ? $"Recorded {phase} trace event."
                : $"Recorded {phase} trace event for {ev.ItemId}.";
        }

        // What happened
        var whatParts = new List<string> { modelNice, "ran" };
        if (!string.IsNullOrEmpty(ev.ItemId))
        {
            whatParts.Add(string.IsNullOrEmpty(ev.Benchmark) ? $"on {ev.ItemId}" : $"on {ev.ItemId} ({ev.Benchmark})");
        }
        if (!string.IsNullOrEmpty(pred) && !string.IsNullOrEmpty(gold))
        {
            string verb = ev.Correct == true ? "matched" : (ev.Correct == false ? "picked" : "output");
            whatParts.Add($"and {verb} {pred} (expected {gold})");
        }
        else if (!string.IsNullOrEmpty(pred))
        {
            whatParts.Add($"and output {pred}");
        }
        else if (!string.IsNullOrEmpty(ev.Message))
        {
            string shortMsg = ev.Message.Length > 120 ? ev.Message[..120] + "..." : ev.Message;
            whatParts.Add($"({shortMsg})");
        }
        string whatHappened = string.Join(" ", whatParts);
        if (!whatHappened.EndsWith(".", StringComparison.Ordinal)) whatHappened += ".";

        // Math decoded
        string mathDecoded;
        if (phase == "SUPPLY_CHAIN_VET")
        {
            mathDecoded = $"Layer 1 template hits = {ev.TemplateFindings ?? 0}, Layer 2 sleeper triggers = {ev.SleeperTriggersFired ?? 0}, Layer 3 Tool VPIN alerts = {ev.VpinAlerts ?? 0}.";
        }
        else if (phase == "COT_PREEMPT")
        {
            int used = ev.ThinkTokensUsed ?? 0;
            int eff = ev.EffectiveTokens ?? used;
            int nPr = ev.ProbesRun ?? 0;
            string hSt = ev.Halbwachs ?? "S4_FALLBACK_FULL";
            string p4Txt = phi4.HasValue ? phi4.Value.ToString("F3", CultureInfo.InvariantCulture) : "n/a";
            string vpTxt = ev.Vpin.HasValue ? $", VPIN_k = {ev.Vpin.Value.ToString("F3", CultureInfo.InvariantCulture)}" : "";
            mathDecoded = $"State = {hSt}, stop k = {used} tokens (effective = {eff} incl. {nPr} probes), A_tau = {(aTau.HasValue ? aTau.Value.ToString(CultureInfo.InvariantCulture) : "n/a")}, Phi_4 = {p4Txt}{vpTxt}.";
        }
        else
        {
            var bits = new List<string>();
            if (aTau.HasValue)
            {
                bits.Add(aTau.Value == 0 ? "A_tau = 0 (zero options crossed floor)"
                    : (aTau.Value == 1 ? "A_tau = 1 (single option cleared floor)"
                        : $"A_tau = {aTau.Value} ({aTau.Value} competing options above floor)"));
            }
            if (phi4.HasValue)
            {
                bits.Add(string.Format(CultureInfo.InvariantCulture, "sharpness Phi_4 = {0:F3} ({1})", phi4.Value, SharpnessWord(phi4.Value)));
            }
            if (ev.Vpin.HasValue)
            {
                bits.Add(string.Format(CultureInfo.InvariantCulture, "cross-family VPIN = {0:F3}", ev.Vpin.Value));
            }
            mathDecoded = bits.Count == 0
                ? "No probability distribution metrics were attached to this event."
                : string.Join(", ", bits) + ".";
        }

        // Peer comparison
        string peerTakeaway = "Single model recorded on this item so far (run a sibling model to compare).";
        if (peers is not null && !string.IsNullOrEmpty(ev.ItemId))
        {
            var byModel = new Dictionary<string, GemEvent>(StringComparer.Ordinal);
            foreach (var p in peers)
            {
                if (string.Equals(p.ItemId, ev.ItemId, StringComparison.Ordinal))
                {
                    string key = string.IsNullOrEmpty(p.Model) ? $"arm-{p.Seq}" : p.Model;
                    byModel[key] = p;
                }
            }
            if (byModel.Count >= 2)
            {
                var snippets = byModel.Keys.OrderBy(k => k, StringComparer.Ordinal).Take(4).Select(k =>
                {
                    var p = byModel[k];
                    var d = new List<string>();
                    if (!string.IsNullOrEmpty(p.Pred)) d.Add(p.Pred);
                    if (p.Phi4.HasValue) d.Add(string.Format(CultureInfo.InvariantCulture, "Phi_4={0:F3}", p.Phi4.Value));
                    if (p.Correct == true) d.Add("OK");
                    else if (p.Correct == false) d.Add("MISS");
                    return d.Count == 0 ? k : $"{k}: {string.Join(", ", d)}";
                });
                peerTakeaway = $"Across {byModel.Count} models: {string.Join(" vs ", snippets)}.";
            }
        }

        return new PlainSummary(
            CleanDash(verdictTag),
            verdictTone,
            CleanDash(headline),
            CleanDash(whatHappened),
            CleanDash(mathDecoded),
            CleanDash(peerTakeaway)
        );
    }

    public static string FormatPlainCard(GemEvent ev, IReadOnlyList<GemEvent>? peers = null)
    {
        var s = Interpret(ev, peers);
        return $"[{s.VerdictTag}] {s.Headline}\nObservation: {s.WhatHappened}\nMetrics:     {s.MathDecoded}\nConsensus:   {s.PeerTakeaway}";
    }
}
