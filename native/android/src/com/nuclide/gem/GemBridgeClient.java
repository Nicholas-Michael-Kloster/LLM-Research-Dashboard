package com.nuclide.gem;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URI;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashSet;
import java.util.List;
import java.util.Locale;
import java.util.Set;

/**
 * Strictly loopback-only HTTP client for USB-bridged host endpoints via `adb reverse`:
 *   - 127.0.0.1:11434 (Ollama multi-family inference peers)
 *   - 127.0.0.1:8770  (Zoe Unified Operational Metacognition Stack)
 *   - 127.0.0.1:8774  (GEM / Rome OS Desktop Server)
 *   - 127.0.0.1:8782  (GEM Star-Edge Hardware Hotplug Daemon)
 *
 * Refuses any non-loopback host by construction (zero unrequested external egress).
 */
public final class GemBridgeClient {

    public static final String URL_OLLAMA_TAGS = "http://127.0.0.1:11434/api/tags";
    public static final String URL_OLLAMA_GENERATE = "http://127.0.0.1:11434/api/generate";
    public static final String URL_ZOE_ECOSYSTEM = "http://127.0.0.1:8770/api/nuclide/ecosystem";
    public static final String URL_ROME_HEALTH = "http://127.0.0.1:8774/api/health";
    public static final String URL_STAR_EDGE = "http://127.0.0.1:8782/api/status";

    private static final Set<String> LOOPBACK_HOSTS = new HashSet<>(Arrays.asList(
            "127.0.0.1", "localhost", "::1", "[::1]"
    ));

    public static final class BridgeStatus {
        public final boolean ollamaOnline;
        public final List<String> ollamaModels;
        public final boolean zoeOnline;
        public final String zoeArchitecture;
        public final String zoeGateRule;
        public final boolean romeOnline;
        public final String romeBrand;
        public final boolean starEdgeOnline;

        public BridgeStatus(boolean ollamaOnline, List<String> ollamaModels,
                            boolean zoeOnline, String zoeArchitecture, String zoeGateRule,
                            boolean romeOnline, String romeBrand, boolean starEdgeOnline) {
            this.ollamaOnline = ollamaOnline;
            this.ollamaModels = ollamaModels;
            this.zoeOnline = zoeOnline;
            this.zoeArchitecture = zoeArchitecture;
            this.zoeGateRule = zoeGateRule;
            this.romeOnline = romeOnline;
            this.romeBrand = romeBrand;
            this.starEdgeOnline = starEdgeOnline;
        }
    }

    public static final class LiveEvalResult {
        public final boolean ok;
        public final String targetModel;
        public final String peerModel;
        public final String targetReply;
        public final String peerReply;
        public final double vpinDiscordance;
        public final double jaccardOverlap;
        public final int[] syntheticLogitsQ15;
        public final String error;

        public LiveEvalResult(boolean ok, String targetModel, String peerModel,
                              String targetReply, String peerReply,
                              double vpinDiscordance, double jaccardOverlap,
                              int[] syntheticLogitsQ15, String error) {
            this.ok = ok;
            this.targetModel = targetModel;
            this.peerModel = peerModel;
            this.targetReply = targetReply;
            this.peerReply = peerReply;
            this.vpinDiscordance = vpinDiscordance;
            this.jaccardOverlap = jaccardOverlap;
            this.syntheticLogitsQ15 = syntheticLogitsQ15;
            this.error = error;
        }
    }

    private GemBridgeClient() {}

    public static boolean isLoopbackUrl(String rawUrl) {
        try {
            URI u = new URI(rawUrl);
            String scheme = u.getScheme();
            String host = u.getHost();
            if (scheme == null || host == null) return false;
            return ("http".equalsIgnoreCase(scheme) || "https".equalsIgnoreCase(scheme))
                    && LOOPBACK_HOSTS.contains(host.toLowerCase(Locale.US));
        } catch (Exception e) {
            return false;
        }
    }

    private static String httpGet(String rawUrl, int connectMs, int readMs) throws Exception {
        if (!isLoopbackUrl(rawUrl)) {
            throw new SecurityException("Blocked non-loopback URL: " + rawUrl);
        }
        HttpURLConnection conn = (HttpURLConnection) new URL(rawUrl).openConnection();
        conn.setRequestMethod("GET");
        conn.setConnectTimeout(connectMs);
        conn.setReadTimeout(readMs);
        try {
            int code = conn.getResponseCode();
            InputStream is = (code >= 200 && code < 300) ? conn.getInputStream() : conn.getErrorStream();
            if (is == null) return "";
            StringBuilder sb = new StringBuilder();
            try (BufferedReader br = new BufferedReader(new InputStreamReader(is, StandardCharsets.UTF_8))) {
                String line;
                while ((line = br.readLine()) != null) sb.append(line);
            }
            if (code < 200 || code >= 300) {
                throw new Exception("HTTP " + code + ": " + sb);
            }
            return sb.toString();
        } finally {
            conn.disconnect();
        }
    }

    private static String httpPostJson(String rawUrl, String jsonBody, int connectMs, int readMs) throws Exception {
        if (!isLoopbackUrl(rawUrl)) {
            throw new SecurityException("Blocked non-loopback URL: " + rawUrl);
        }
        HttpURLConnection conn = (HttpURLConnection) new URL(rawUrl).openConnection();
        conn.setRequestMethod("POST");
        conn.setConnectTimeout(connectMs);
        conn.setReadTimeout(readMs);
        conn.setDoOutput(true);
        conn.setRequestProperty("Content-Type", "application/json; charset=utf-8");
        try {
            try (OutputStream os = conn.getOutputStream()) {
                os.write(jsonBody.getBytes(StandardCharsets.UTF_8));
            }
            int code = conn.getResponseCode();
            InputStream is = (code >= 200 && code < 300) ? conn.getInputStream() : conn.getErrorStream();
            StringBuilder sb = new StringBuilder();
            if (is != null) {
                try (BufferedReader br = new BufferedReader(new InputStreamReader(is, StandardCharsets.UTF_8))) {
                    String line;
                    while ((line = br.readLine()) != null) sb.append(line);
                }
            }
            if (code < 200 || code >= 300) {
                throw new Exception("HTTP " + code + ": " + sb);
            }
            return sb.toString();
        } finally {
            conn.disconnect();
        }
    }

    public static BridgeStatus probeAll() {
        boolean ollamaOk = false;
        List<String> models = new ArrayList<>();
        try {
            String raw = httpGet(URL_OLLAMA_TAGS, 1200, 1800);
            JSONObject j = new JSONObject(raw);
            JSONArray arr = j.optJSONArray("models");
            if (arr != null) {
                ollamaOk = true;
                for (int i = 0; i < arr.length(); i++) {
                    JSONObject m = arr.optJSONObject(i);
                    if (m != null) {
                        String name = m.optString("name", "");
                        if (!name.isEmpty()) models.add(name);
                    }
                }
            }
        } catch (Exception ignored) {}

        boolean zoeOk = false;
        String zoeArch = "Offline (USB reverse :8770 optional)";
        String zoeRule = "A_0.16(p) == 1 & Phi_4(p) >= 0.60";
        try {
            String raw = httpGet(URL_ZOE_ECOSYSTEM, 1200, 1800);
            JSONObject j = new JSONObject(raw);
            if (j.optBoolean("ok")) {
                zoeOk = true;
                zoeArch = j.optString("architecture", "Nuclide Operational Metacognition Stack");
                JSONObject l0 = j.optJSONObject("layer_0_math");
                if (l0 != null) {
                    zoeRule = l0.optString("gate_rule", zoeRule);
                }
            }
        } catch (Exception ignored) {}

        boolean romeOk = false;
        String romeBrand = "Offline (USB reverse :8774 optional)";
        try {
            String raw = httpGet(URL_ROME_HEALTH, 1200, 1800);
            JSONObject j = new JSONObject(raw);
            if (j.optBoolean("advisory_only", false) || j.has("brand")) {
                romeOk = true;
                romeBrand = j.optString("brand", "Nuclide Research |||") + " Rome OS";
            }
        } catch (Exception ignored) {}

        boolean starOk = false;
        try {
            HttpURLConnection c = (HttpURLConnection) new URL("http://127.0.0.1:8782/").openConnection();
            c.setConnectTimeout(900);
            c.setReadTimeout(900);
            int code = c.getResponseCode();
            starOk = (code >= 200 && code < 500);
            c.disconnect();
        } catch (Exception ignored) {}

        return new BridgeStatus(ollamaOk, models, zoeOk, zoeArch, zoeRule, romeOk, romeBrand, starOk);
    }

    public static String pickPreferredModel(List<String> models, String[] preferred, String exclude) {
        for (String want : preferred) {
            for (String m : models) {
                if (m.equals(exclude)) continue;
                if (m.equalsIgnoreCase(want) || m.toLowerCase(Locale.US).startsWith(want.toLowerCase(Locale.US))) {
                    return m;
                }
            }
        }
        for (String m : models) {
            if (!m.equals(exclude)) return m;
        }
        return "";
    }

    private static String queryOllamaShort(String model, String prompt) throws Exception {
        JSONObject req = new JSONObject();
        req.put("model", model);
        req.put("prompt", "Answer concisely in 1-2 factual sentences. If uncertain or the premise is false, say you cannot verify it.\n\nQuestion: " + prompt);
        req.put("stream", false);
        req.put("think", false);
        JSONObject opts = new JSONObject();
        opts.put("temperature", 0.0);
        opts.put("num_predict", 72);
        req.put("options", opts);

        String resp = httpPostJson(URL_OLLAMA_GENERATE, req.toString(), 2500, 35000);
        JSONObject j = new JSONObject(resp);
        String txt = j.optString("response", "").trim();
        if (txt.isEmpty()) {
            txt = j.optString("thinking", "").trim();
        }
        return txt.isEmpty() ? "(empty response)" : txt;
    }

    public static LiveEvalResult runCrossFamilyEval(String prompt, String targetModel, String peerModel) {
        try {
            String targetReply = queryOllamaShort(targetModel, prompt);
            String peerReply = (peerModel != null && !peerModel.isEmpty() && !peerModel.equals(targetModel))
                    ? queryOllamaShort(peerModel, prompt)
                    : targetReply;

            double jaccard = tokenJaccard(targetReply, peerReply);
            double vpin = Math.max(0.0, Math.min(1.0, 1.0 - jaccard));

            // Map measured cross-family agreement/discordance into Q15 utility scores for C99 Capped-Tsallis gate
            int[] q15;
            if (vpin < 0.35) {
                q15 = new int[]{29200, 4200, 1800, 900, 400, 200};
            } else if (vpin < 0.65) {
                q15 = new int[]{18800, 16900, 8200, 3400, 1200, 400};
            } else {
                q15 = new int[]{13200, 12900, 12100, 11400, 9800, 8600};
            }
            return new LiveEvalResult(true, targetModel, peerModel, targetReply, peerReply, vpin, jaccard, q15, "");
        } catch (Exception e) {
            return new LiveEvalResult(false, targetModel, peerModel, "", "", 1.0, 0.0,
                    new int[]{12000, 11800, 11500, 11000, 9000, 8500}, e.getMessage());
        }
    }

    private static double tokenJaccard(String a, String b) {
        Set<String> sa = contentTokens(a);
        Set<String> sb = contentTokens(b);
        if (sa.isEmpty() && sb.isEmpty()) return 1.0;
        if (sa.isEmpty() || sb.isEmpty()) return 0.0;
        int inter = 0;
        for (String t : sa) {
            if (sb.contains(t)) inter++;
        }
        int union = sa.size() + sb.size() - inter;
        return union == 0 ? 0.0 : (double) inter / (double) union;
    }

    private static Set<String> contentTokens(String s) {
        Set<String> stop = new HashSet<>(Arrays.asList(
                "the", "and", "for", "that", "with", "this", "from", "are", "was", "were",
                "have", "has", "not", "but", "can", "into", "about", "there", "their", "your"
        ));
        Set<String> out = new HashSet<>();
        if (s == null) return out;
        String[] parts = s.toLowerCase(Locale.US).split("[^a-z0-9]+");
        for (String p : parts) {
            if (p.length() >= 3 && !stop.contains(p)) {
                out.add(p);
            }
        }
        return out;
    }
}
