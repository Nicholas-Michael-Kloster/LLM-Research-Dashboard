using System.Globalization;
using System.Windows;
using System.Windows.Media;

namespace GemWindows.UI;

public class OpticsCanvas : FrameworkElement
{
    private static readonly SolidColorBrush PinkBrush = CreateFrozenBrush(0xEC, 0x48, 0x99);
    private static readonly SolidColorBrush BlueBrush = CreateFrozenBrush(0x1D, 0x4E, 0xD8);
    private static readonly FontFamily MonoFamily = new("Consolas, Cascadia Mono");
    private static readonly Typeface RegularTypeface = new(MonoFamily, FontStyles.Normal, FontWeights.Normal, FontStretches.Normal);
    private static readonly Typeface BoldTypeface = new(MonoFamily, FontStyles.Normal, FontWeights.SemiBold, FontStretches.Normal);
    private static readonly (string Short, string Full, string Sub)[] HalbwachsStates =
    {
        ("C0", "C0_READY", "ready"),
        ("C1", "C1_ESCALATED", "escalated"),
        ("C2", "C2_CONTAINED", "contained"),
    };

    private static SolidColorBrush CreateFrozenBrush(byte r, byte g, byte b)
    {
        var br = new SolidColorBrush(Color.FromRgb(r, g, b));
        br.Freeze();
        return br;
    }

    public int ATau { get; private set; }
    public double Phi4 { get; private set; }
    public double Vpin { get; private set; }
    public double OlsSlope { get; private set; }
    public double OlsR2 { get; private set; }
    public string HalbwachsState { get; private set; } = "C0_READY";
    public Dictionary<string, double> Simplex { get; private set; } = new();

    public void UpdateMetrics(int aTau, double phi4, double vpin, string halbwachs, Dictionary<string, double> simplex, double slope, double r2)
    {
        ATau = aTau;
        Phi4 = phi4;
        Vpin = vpin;
        HalbwachsState = halbwachs;
        Simplex = new Dictionary<string, double>(simplex);
        OlsSlope = slope;
        OlsR2 = r2;
        InvalidateVisual();
    }

    protected override void OnRender(DrawingContext dc)
    {
        base.OnRender(dc);
        double w = ActualWidth;
        double h = ActualHeight;
        if (w < 40 || h < 40) return;

        var bg = Application.Current.TryFindResource("GemPanelBg") as Brush ?? Brushes.Black;
        var fg = Application.Current.TryFindResource("GemFg") as Brush ?? Brushes.White;
        var muted = Application.Current.TryFindResource("GemMuted") as Brush ?? Brushes.Gray;
        double dpi = VisualTreeHelper.GetDpi(this).PixelsPerDip;

        dc.DrawRoundedRectangle(bg, null, new Rect(0, 0, w, h), 6, 6);

        var header = new FormattedText(
            $"A_tau={ATau}  Phi_4={Phi4:F3}  VPIN={Vpin:F2}  OLS={OlsSlope:F3} (R2={OlsR2:F2})",
            CultureInfo.InvariantCulture, FlowDirection.LeftToRight, RegularTypeface, 10.5, muted, dpi);
        dc.DrawText(header, new Point(8, 6));

        double baseY = h * 0.48;
        double maxBarH = Math.Max(20, baseY - 26);
        var keys = Simplex.Keys.OrderBy(k => k, StringComparer.Ordinal).Take(6).ToList();
        if (keys.Count > 0)
        {
            double barW = Math.Max(18, (w - 24) / keys.Count - 8);
            for (int i = 0; i < keys.Count; i++)
            {
                double prob = Math.Clamp(Simplex[keys[i]], 0.0, 1.0);
                double bh = prob * maxBarH;
                double x = 12 + i * (barW + 8);
                dc.DrawRectangle(prob >= 0.12 ? PinkBrush : BlueBrush, null, new Rect(x, baseY - bh, barW, bh));
                var lbl = new FormattedText($"{keys[i]}:{prob:F2}", CultureInfo.InvariantCulture, FlowDirection.LeftToRight, RegularTypeface, 9.5, fg, dpi);
                dc.DrawText(lbl, new Point(x, baseY + 2));
            }
        }

        // Bottom half: Halbwachs 6 -> 3 monochrome symmetric quotient circles
        double cy = h * 0.78;
        double r = Math.Min(20, Math.Max(13, w / 20));
        var edgePen = new Pen(muted, 1.0);
        if (edgePen.CanFreeze) edgePen.Freeze();
        var circlePen = new Pen(fg, 1.3);
        if (circlePen.CanFreeze) circlePen.Freeze();
        for (int i = 0; i < HalbwachsStates.Length; i++)
        {
            double cx = w * (0.20 + i * 0.30);
            if (i < HalbwachsStates.Length - 1)
            {
                double nx = w * (0.20 + (i + 1) * 0.30);
                dc.DrawLine(edgePen, new Point(cx + r + 2, cy), new Point(nx - r - 2, cy));
            }
            bool active = string.Equals(HalbwachsState, HalbwachsStates[i].Full, StringComparison.Ordinal);
            dc.DrawEllipse(active ? PinkBrush : Brushes.Transparent, circlePen, new Point(cx, cy), r, r);

            var codeFt = new FormattedText(HalbwachsStates[i].Short, CultureInfo.InvariantCulture, FlowDirection.LeftToRight, BoldTypeface, 11, active ? Brushes.White : fg, dpi);
            dc.DrawText(codeFt, new Point(cx - codeFt.Width / 2, cy - codeFt.Height / 2));

            var subFt = new FormattedText(HalbwachsStates[i].Sub, CultureInfo.InvariantCulture, FlowDirection.LeftToRight, RegularTypeface, 9.5, muted, dpi);
            dc.DrawText(subFt, new Point(cx - subFt.Width / 2, cy + r + 3));
        }
    }
}
