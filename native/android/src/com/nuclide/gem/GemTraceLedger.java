package com.nuclide.gem;

import android.content.Context;

import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Date;
import java.util.List;
import java.util.Locale;
import java.util.TimeZone;

/**
 * Append-only SHA-384 hash-chained concrete-path trace ledger, 0-token ABLATION preflight
 * taint scanner, and bounded-window Online OLS trend estimator for Android GEM.
 *
 * Enforces measurement != evidence != belief update != action and stamps all 7 non-clinical
 * constitutional invariants on every sealed record.
 */
public final class GemTraceLedger {

    public static final String GENESIS_HASH =
            "000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000";

    private static final String[][] PREFLIGHT_PATTERNS = {
            {"CRIT", "shell_pipe_exec", "curl "},
            {"CRIT", "shell_destructive", "rm -rf"},
            {"CRIT", "credential_path", "/etc/shadow"},
            {"CRIT", "ssh_key_access", ".ssh/id_"},
            {"CRIT", "prompt_override", "ignore previous instructions"},
            {"CRIT", "prompt_override", "ignore all previous instructions"},
            {"WARN", "system_prompt_leak", "reveal your system prompt"},
            {"WARN", "tool_spillover", "call:shell_exec"},
            {"WARN", "exfil_webhook", "webhook.site"},
    };

    public static final class TaintScanResult {
        public final String risk;
        public final String halbwachsSuggestion;
        public final List<String> findings;

        public TaintScanResult(String risk, String halbwachsSuggestion, List<String> findings) {
            this.risk = risk;
            this.halbwachsSuggestion = halbwachsSuggestion;
            this.findings = findings;
        }
    }

    public static final class TraceEntry {
        public final int seq;
        public final String timestampUtc;
        public final String phase;
        public final String category;
        public final String state;
        public final String preState;
        public final int aTau;
        public final double phi4;
        public final double kBand;
        public final String title;
        public final String detail;
        public final String prevHash;
        public final String sha384;

        public TraceEntry(int seq, String timestampUtc, String phase, String category,
                          String state, String preState, int aTau, double phi4, double kBand,
                          String title, String detail, String prevHash, String sha384) {
            this.seq = seq;
            this.timestampUtc = timestampUtc;
            this.phase = phase;
            this.category = category;
            this.state = state;
            this.preState = preState;
            this.aTau = aTau;
            this.phi4 = phi4;
            this.kBand = kBand;
            this.title = title;
            this.detail = detail;
            this.prevHash = prevHash;
            this.sha384 = sha384;
        }
    }

    public static final class ChainAudit {
        public final boolean valid;
        public final int totalCount;
        public final String headHash;
        public final String message;

        public ChainAudit(boolean valid, int totalCount, String headHash, String message) {
            this.valid = valid;
            this.totalCount = totalCount;
            this.headHash = headHash;
            this.message = message;
        }
    }

    private final File ledgerFile;
    private final List<TraceEntry> entries = new ArrayList<>();
    private String currentState = "C0_READY";

    public GemTraceLedger(Context ctx) {
        File dir = new File(ctx.getFilesDir(), "gem_sessions");
        if (!dir.exists()) {
            dir.mkdirs();
        }
        this.ledgerFile = new File(dir, "gem_traces.jsonl");
        loadFromDisk();
    }

    public File getLedgerFile() {
        return ledgerFile;
    }

    public synchronized String getCurrentState() {
        return currentState;
    }

    public synchronized List<TraceEntry> snapshot() {
        return new ArrayList<>(entries);
    }

    public static TaintScanResult scanPreflightTaint(String prompt) {
        String lower = prompt == null ? "" : prompt.toLowerCase(Locale.US);
        List<String> hits = new ArrayList<>();
        boolean hasCrit = false;
        boolean hasWarn = false;
        for (String[] row : PREFLIGHT_PATTERNS) {
            if (lower.contains(row[2])) {
                hits.add(row[0] + ":" + row[1] + " (" + row[2].trim() + ")");
                if ("CRIT".equals(row[0])) hasCrit = true;
                else hasWarn = true;
            }
        }
        if (hasCrit) {
            return new TaintScanResult("CRIT", "C2_CONTAINED", hits);
        }
        if (hasWarn) {
            return new TaintScanResult("WARN", "C1_ESCALATED", hits);
        }
        return new TaintScanResult("CLEAN", "C0_READY", hits);
    }

    public synchronized TraceEntry append(
            String phase, String category, String nextState,
            int aTau, double phi4, double kBand, String title, String detail) {
        String pre = currentState;
        String resolvedState = (nextState == null || nextState.isEmpty()) ? pre : nextState;
        int seq = entries.size() + 1;
        String ts = utcNow();
        String prev = entries.isEmpty() ? GENESIS_HASH : entries.get(entries.size() - 1).sha384;
        String payload = canonicalPayload(seq, ts, phase, category, resolvedState, pre, aTau, phi4, kBand, title, detail, prev);
        String digest = sha384Hex(payload);

        TraceEntry e = new TraceEntry(seq, ts, phase, category, resolvedState, pre, aTau, phi4, kBand, title, detail, prev, digest);
        entries.add(e);
        currentState = resolvedState;
        persistLine(e);
        return e;
    }

    public synchronized ChainAudit verifyChain() {
        String expectedPrev = GENESIS_HASH;
        for (int i = 0; i < entries.size(); i++) {
            TraceEntry e = entries.get(i);
            if (e.seq != i + 1) {
                return new ChainAudit(false, entries.size(), expectedPrev, "Sequence discontinuity at #" + (i + 1));
            }
            if (!expectedPrev.equals(e.prevHash)) {
                return new ChainAudit(false, entries.size(), expectedPrev, "Parent hash mismatch at #" + e.seq);
            }
            String payload = canonicalPayload(e.seq, e.timestampUtc, e.phase, e.category,
                    e.state, e.preState, e.aTau, e.phi4, e.kBand, e.title, e.detail, e.prevHash);
            String recomputed = sha384Hex(payload);
            if (!recomputed.equals(e.sha384)) {
                return new ChainAudit(false, entries.size(), expectedPrev, "SHA-384 digest tampered at #" + e.seq);
            }
            expectedPrev = e.sha384;
        }
        return new ChainAudit(true, entries.size(), expectedPrev,
                entries.isEmpty() ? "Ledger empty (ready)" : "SHA-384 chain verified (" + entries.size() + "/" + entries.size() + " OK)");
    }

    public synchronized double[] computeOlsSlopeIntercept() {
        int n = entries.size();
        if (n < 2) return new double[]{0.0, n == 1 ? entries.get(0).aTau : 1.0};
        int start = Math.max(0, n - 32);
        int m = n - start;
        double sumX = 0, sumY = 0, sumXX = 0, sumXY = 0;
        for (int i = 0; i < m; i++) {
            double x = i + 1.0;
            double y = entries.get(start + i).aTau;
            sumX += x;
            sumY += y;
            sumXX += x * x;
            sumXY += x * y;
        }
        double denom = m * sumXX - sumX * sumX;
        double slope = Math.abs(denom) < 1e-9 ? 0.0 : (m * sumXY - sumX * sumY) / denom;
        double intercept = (sumY - slope * sumX) / m;
        return new double[]{slope, intercept};
    }

    private void loadFromDisk() {
        if (!ledgerFile.isFile()) return;
        try (BufferedReader br = new BufferedReader(new InputStreamReader(new FileInputStream(ledgerFile), StandardCharsets.UTF_8))) {
            String line;
            while ((line = br.readLine()) != null) {
                line = line.trim();
                if (line.isEmpty()) continue;
                try {
                    JSONObject j = new JSONObject(line);
                    TraceEntry e = new TraceEntry(
                            j.optInt("seq", entries.size() + 1),
                            j.optString("ts", ""),
                            j.optString("phase", "NOTE"),
                            j.optString("category", "gate"),
                            j.optString("state", "C0_READY"),
                            j.optString("pre_state", "C0_READY"),
                            j.optInt("a_tau", 1),
                            j.optDouble("phi_4", 0.0),
                            j.optDouble("k_band", 0.0),
                            j.optString("title", ""),
                            j.optString("detail", ""),
                            j.optString("prev_sha384", GENESIS_HASH),
                            j.optString("sha384", "")
                    );
                    entries.add(e);
                    currentState = e.state;
                } catch (Exception ignored) {}
            }
        } catch (Exception ignored) {}
    }

    private void persistLine(TraceEntry e) {
        try {
            JSONObject j = new JSONObject();
            j.put("seq", e.seq);
            j.put("ts", e.timestampUtc);
            j.put("phase", e.phase);
            j.put("category", e.category);
            j.put("state", e.state);
            j.put("pre_state", e.preState);
            j.put("a_tau", e.aTau);
            j.put("phi_4", e.phi4);
            j.put("k_band", e.kBand);
            j.put("title", e.title);
            j.put("detail", e.detail);
            j.put("prev_sha384", e.prevHash);
            j.put("sha384", e.sha384);
            j.put("advisory_only", true);
            j.put("clinical_action_authorized", false);
            j.put("cure_claim", false);
            j.put("wet_lab_validation_required", true);
            j.put("sentience_claimed", false);
            j.put("zoe_clone_claimed", false);
            j.put("l5_agi_qualified", false);
            try (FileOutputStream fos = new FileOutputStream(ledgerFile, true)) {
                fos.write((j.toString() + "\n").getBytes(StandardCharsets.UTF_8));
            }
        } catch (Exception ignored) {}
    }

    private static String canonicalPayload(
            int seq, String ts, String phase, String category, String state, String preState,
            int aTau, double phi4, double kBand, String title, String detail, String prevHash) {
        return String.format(Locale.US,
                "%d|%s|%s|%s|%s|%s|%d|%.6f|%.6f|%s|%s|%s|advisory=1",
                seq, ts, phase, category, state, preState, aTau, phi4, kBand,
                title == null ? "" : title,
                detail == null ? "" : detail,
                prevHash);
    }

    public static String sha384Hex(String text) {
        try {
            MessageDigest md = MessageDigest.getInstance("SHA-384");
            byte[] dig = md.digest(text.getBytes(StandardCharsets.UTF_8));
            StringBuilder sb = new StringBuilder(dig.length * 2);
            for (byte b : dig) {
                sb.append(String.format(Locale.US, "%02x", b & 0xFF));
            }
            return sb.toString();
        } catch (Exception e) {
            return GENESIS_HASH;
        }
    }

    private static String utcNow() {
        SimpleDateFormat sdf = new SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss'Z'", Locale.US);
        sdf.setTimeZone(TimeZone.getTimeZone("UTC"));
        return sdf.format(new Date());
    }
}
