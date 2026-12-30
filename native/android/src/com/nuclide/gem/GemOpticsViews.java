package com.nuclide.gem;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.DashPathEffect;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.RectF;
import android.graphics.Typeface;
import android.view.View;

import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

/**
 * Hardware-accelerated native Android Canvas visualizations for GEM Diagnostics:
 *   1. SimplexBarView: Output Distribution Simplex p*(x) with tau_min craft floor & tau_max anti-cliche cap
 *   2. HalbwachsAutomatonView: Synchronous 3-state kernel (C0_READY <-> C1_ESCALATED -> C2_CONTAINED) + pre(state)
 *   3. TrajectoryOlsView: Live A_tau(p) trajectory across SHA-384 trace turns with Online OLS trendline
 */
public final class GemOpticsViews {

    private GemOpticsViews() {}

    public static final class Palette {
        public final int bg, surface, inset, border, ink, inkSec, muted;
        public final int blue, blueSoft, blueHi;
        public final int pink, pinkSoft, pinkHi;
        public final int ok;

        public Palette(int bg, int surface, int inset, int border,
                       int ink, int inkSec, int muted,
                       int blue, int blueSoft, int blueHi,
                       int pink, int pinkSoft, int pinkHi, int ok) {
            this.bg = bg; this.surface = surface; this.inset = inset; this.border = border;
            this.ink = ink; this.inkSec = inkSec; this.muted = muted;
            this.blue = blue; this.blueSoft = blueSoft; this.blueHi = blueHi;
            this.pink = pink; this.pinkSoft = pinkSoft; this.pinkHi = pinkHi;
            this.ok = ok;
        }
    }

    /** Output Distribution Simplex bar plot showing p*(x), tau_min threshold, and tau_max cap. */
    public static final class SimplexBarView extends View {
        private final Paint pBar = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint pLine = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint pDash = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint pText = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final RectF rect = new RectF();

        private Palette pal;
        private double[] probs = new double[]{0.50, 0.28, 0.14, 0.08, 0.0, 0.0};
        private double tauMin = 0.12;
        private double tauMax = 0.50;
        private int aTau = 3;
        private double phi4 = 0.52;

        public SimplexBarView(Context ctx, Palette pal) {
            super(ctx);
            this.pal = pal;
            pLine.setStyle(Paint.Style.STROKE);
            pLine.setStrokeWidth(dp(1.2f));
            pDash.setStyle(Paint.Style.STROKE);
            pDash.setStrokeWidth(dp(1.5f));
            pDash.setPathEffect(new DashPathEffect(new float[]{dp(5), dp(4)}, 0));
            pText.setTypeface(Typeface.MONOSPACE);
        }

        public void setPalette(Palette pal) {
            this.pal = pal;
            invalidate();
        }

        public void update(double[] probs, double tauMin, double tauMax, int aTau, double phi4) {
            this.probs = probs == null ? new double[0] : probs.clone();
            this.tauMin = tauMin;
            this.tauMax = tauMax;
            this.aTau = aTau;
            this.phi4 = phi4;
            invalidate();
        }

        @Override
        protected void onDraw(Canvas c) {
            int w = getWidth(), h = getHeight();
            if (w <= 0 || h <= 0) return;

            float padL = dp(34), padR = dp(10), padT = dp(20), padB = dp(24);
            float plotW = Math.max(dp(40), w - padL - padR);
            float plotH = Math.max(dp(40), h - padT - padB);

            // Header telemetry line
            pText.setTextSize(sp(10));
            pText.setTextAlign(Paint.Align.LEFT);
            pText.setColor(pal.blueHi);
            c.drawText(String.format(Locale.US, "A_tau=%d  Phi_4=%.3f  tau=[%.2f, %.2f]", aTau, phi4, tauMin, tauMax),
                    padL, dp(13), pText);

            // Axes
            pLine.setColor(pal.border);
            c.drawLine(padL, padT, padL, padT + plotH, pLine);
            c.drawLine(padL, padT + plotH, padL + plotW, padT + plotH, pLine);

            // Y-axis ticks (0.0, 0.5, 1.0)
            pText.setTextSize(sp(9));
            pText.setTextAlign(Paint.Align.RIGHT);
            pText.setColor(pal.muted);
            c.drawText("1.0", padL - dp(4), padT + dp(4), pText);
            c.drawText("0.5", padL - dp(4), padT + plotH * 0.5f + dp(3), pText);
            c.drawText("0.0", padL - dp(4), padT + plotH + dp(3), pText);

            // Bars
            int n = Math.max(1, Math.min(8, probs.length));
            float gap = dp(6);
            float barW = Math.max(dp(8), (plotW - gap * (n + 1)) / n);
            pText.setTextAlign(Paint.Align.CENTER);
            for (int i = 0; i < n; i++) {
                double p = i < probs.length ? Math.max(0.0, Math.min(1.0, probs[i])) : 0.0;
                float x0 = padL + gap + i * (barW + gap);
                float bh = (float) (p * plotH);
                float y0 = padT + plotH - bh;
                rect.set(x0, y0, x0 + barW, padT + plotH);

                if (p > tauMin) {
                    pBar.setColor(p >= tauMax - 0.005 ? pal.pink : pal.blue);
                } else {
                    pBar.setColor(pal.border);
                }
                c.drawRoundRect(rect, dp(3), dp(3), pBar);

                pText.setColor(pal.muted);
                pText.setTextSize(sp(9));
                c.drawText("x" + (i + 1), x0 + barW * 0.5f, padT + plotH + dp(14), pText);
                if (p >= 0.01) {
                    pText.setColor(pal.inkSec);
                    c.drawText(String.format(Locale.US, ".%02d", (int) Math.round(p * 100)),
                            x0 + barW * 0.5f, Math.max(padT + dp(10), y0 - dp(3)), pText);
                }
            }

            // tau_min craft floor dashed line
            float yMin = padT + plotH * (1f - (float) Math.max(0.0, Math.min(1.0, tauMin)));
            pDash.setColor(pal.blueHi);
            c.drawLine(padL, yMin, padL + plotW, yMin, pDash);

            // tau_max anti-cliche cap dashed line
            float yMax = padT + plotH * (1f - (float) Math.max(0.0, Math.min(1.0, tauMax)));
            pDash.setColor(pal.pinkHi);
            c.drawLine(padL, yMax, padL + plotW, yMax, pDash);
        }

        private float dp(float v) { return v * getResources().getDisplayMetrics().density; }
        private float sp(float v) { return v * getResources().getDisplayMetrics().scaledDensity; }
    }

    /** Halbwachs-style symmetric 3-state synchronous kernel diagram (C0 -> C1 -> C2 + pre(state)). */
    public static final class HalbwachsAutomatonView extends View {
        private final Paint pStroke = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint pFill = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint pText = new Paint(Paint.ANTI_ALIAS_FLAG);

        private Palette pal;
        private String currentState = "C0_READY";
        private String preState = "C0_READY";

        public HalbwachsAutomatonView(Context ctx, Palette pal) {
            super(ctx);
            this.pal = pal;
            pStroke.setStyle(Paint.Style.STROKE);
            pStroke.setStrokeWidth(dp(1.6f));
            pFill.setStyle(Paint.Style.FILL);
            pText.setTypeface(Typeface.MONOSPACE);
            pText.setTextAlign(Paint.Align.CENTER);
        }

        public void setPalette(Palette pal) {
            this.pal = pal;
            invalidate();
        }

        public void setStates(String preState, String currentState) {
            this.preState = preState == null ? "C0_READY" : preState;
            this.currentState = currentState == null ? "C0_READY" : currentState;
            invalidate();
        }

        @Override
        protected void onDraw(Canvas c) {
            int w = getWidth(), h = getHeight();
            if (w <= 0 || h <= 0) return;

            float cy = h * 0.48f;
            float r = Math.min(dp(26), w / 9.2f);
            float x0 = w * 0.18f;
            float x1 = w * 0.50f;
            float x2 = w * 0.82f;

            // Connectors
            pStroke.setColor(pal.border);
            c.drawLine(x0 + r, cy, x1 - r, cy, pStroke);
            c.drawLine(x1 + r, cy, x2 - r, cy, pStroke);

            // Transition labels
            pText.setTextSize(sp(8.5f));
            pText.setColor(pal.muted);
            c.drawText("A>=2?", (x0 + x1) * 0.5f, cy - dp(6), pText);
            c.drawText("VETO?", (x1 + x2) * 0.5f, cy - dp(6), pText);

            drawNode(c, x0, cy, r, "C0", "READY", currentState.startsWith("C0"), pal.ok);
            drawNode(c, x1, cy, r, "C1", "ESCAL", currentState.startsWith("C1"), pal.blue);
            drawNode(c, x2, cy, r, "C2", "HOLD",  currentState.startsWith("C2"), pal.pink);

            // Bottom pre(state) synchronous delay bar
            pText.setTextSize(sp(9.5f));
            pText.setColor(pal.inkSec);
            c.drawText("pre(state)=" + preState + "  ->  state=" + currentState, w * 0.5f, h - dp(6), pText);
        }

        private void drawNode(Canvas c, float cx, float cy, float r, String code, String sub, boolean active, int accent) {
            pFill.setColor(active ? accent : pal.inset);
            c.drawCircle(cx, cy, r, pFill);
            pStroke.setColor(active ? pal.ink : pal.border);
            c.drawCircle(cx, cy, r, pStroke);

            pText.setTextSize(sp(11));
            pText.setFakeBoldText(true);
            pText.setColor(active ? pal.bg : pal.ink);
            c.drawText(code, cx, cy - dp(1), pText);

            pText.setTextSize(sp(8));
            pText.setFakeBoldText(false);
            pText.setColor(active ? pal.bg : pal.muted);
            c.drawText(sub, cx, cy + dp(10), pText);
        }

        private float dp(float v) { return v * getResources().getDisplayMetrics().density; }
        private float sp(float v) { return v * getResources().getDisplayMetrics().scaledDensity; }
    }

    /** Live A_tau(p) trajectory across SHA-384 trace turns with Online OLS trendline. */
    public static final class TrajectoryOlsView extends View {
        private final Paint pAxis = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint pTrace = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint pOls = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint pDot = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint pText = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Path tracePath = new Path();

        private Palette pal;
        private List<Integer> values = new ArrayList<>();
        private double olsSlope = 0.0;
        private double olsIntercept = 1.0;

        public TrajectoryOlsView(Context ctx, Palette pal) {
            super(ctx);
            this.pal = pal;
            pAxis.setStyle(Paint.Style.STROKE);
            pAxis.setStrokeWidth(dp(1));
            pTrace.setStyle(Paint.Style.STROKE);
            pTrace.setStrokeWidth(dp(2));
            pOls.setStyle(Paint.Style.STROKE);
            pOls.setStrokeWidth(dp(1.4f));
            pOls.setPathEffect(new DashPathEffect(new float[]{dp(4), dp(3)}, 0));
            pText.setTypeface(Typeface.MONOSPACE);
        }

        public void setPalette(Palette pal) {
            this.pal = pal;
            invalidate();
        }

        public void update(List<GemTraceLedger.TraceEntry> entries, double slope, double intercept) {
            values.clear();
            int start = Math.max(0, entries.size() - 32);
            for (int i = start; i < entries.size(); i++) {
                values.add(entries.get(i).aTau);
            }
            this.olsSlope = slope;
            this.olsIntercept = intercept;
            invalidate();
        }

        @Override
        protected void onDraw(Canvas c) {
            int w = getWidth(), h = getHeight();
            if (w <= 0 || h <= 0) return;

            float padL = dp(28), padR = dp(10), padT = dp(18), padB = dp(16);
            float plotW = Math.max(dp(40), w - padL - padR);
            float plotH = Math.max(dp(32), h - padT - padB);

            pText.setTextSize(sp(9.5f));
            pText.setTextAlign(Paint.Align.LEFT);
            pText.setColor(pal.inkSec);
            c.drawText(String.format(Locale.US, "A_tau trajectory (n=%d)  OLS slope=%+.3f/turn", values.size(), olsSlope),
                    padL, dp(12), pText);

            pAxis.setColor(pal.border);
            c.drawLine(padL, padT, padL, padT + plotH, pAxis);
            c.drawLine(padL, padT + plotH, padL + plotW, padT + plotH, pAxis);

            if (values.isEmpty()) {
                pText.setColor(pal.muted);
                c.drawText("Run a probe to populate A_tau trajectory", padL + dp(8), padT + plotH * 0.55f, pText);
                return;
            }

            int maxY = 4;
            for (int v : values) if (v > maxY) maxY = v;
            int n = values.size();

            tracePath.reset();
            pTrace.setColor(pal.blue);
            pDot.setColor(pal.blueHi);
            for (int i = 0; i < n; i++) {
                float x = n == 1 ? padL + plotW * 0.5f : padL + (i / (float) (n - 1)) * plotW;
                float y = padT + plotH - (values.get(i) / (float) maxY) * plotH;
                if (i == 0) tracePath.moveTo(x, y);
                else tracePath.lineTo(x, y);
                c.drawCircle(x, y, dp(3), pDot);
            }
            if (n > 1) {
                c.drawPath(tracePath, pTrace);
                // OLS trendline
                float yStart = padT + plotH - (float) (Math.max(0, Math.min(maxY, olsIntercept + olsSlope * 1.0)) / maxY) * plotH;
                float yEnd = padT + plotH - (float) (Math.max(0, Math.min(maxY, olsIntercept + olsSlope * n)) / maxY) * plotH;
                pOls.setColor(pal.pink);
                c.drawLine(padL, yStart, padL + plotW, yEnd, pOls);
            }
        }

        private float dp(float v) { return v * getResources().getDisplayMetrics().density; }
        private float sp(float v) { return v * getResources().getDisplayMetrics().scaledDensity; }
    }
}
