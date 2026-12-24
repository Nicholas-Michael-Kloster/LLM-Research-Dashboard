import AppKit
import SwiftUI

public struct OpticsCanvasView: View {
    public let aTau: Int
    public let phi4: Double
    public let vpin: Double
    public let halbwachsState: String
    public let simplex: [String: Double]
    public let olsSlope: Double
    public let olsR2: Double

    public var body: some View {
        Canvas { context, size in
            let w = size.width
            let h = size.height
            let ink = Color(nsColor: .labelColor)
            let muted = Color(nsColor: .secondaryLabelColor)

            let header = Text(
                String(format: "A_tau=%d  Phi_4=%.3f  VPIN=%.2f  OLS=%.3f (R2=%.2f)", aTau, phi4, vpin, olsSlope, olsR2)
            )
            .font(.system(size: 10, design: .monospaced))
            .foregroundColor(muted)
            context.draw(header, at: CGPoint(x: 8, y: 10), anchor: .leading)

            // Top half: Probability simplex bars
            let keys = simplex.keys.sorted().prefix(6)
            let baseY = h * 0.50
            let maxBarH = max(20.0, baseY - 26.0)
            if !keys.isEmpty {
                let count = Double(keys.count)
                let barW = max(18.0, (w - 24.0) / count - 8.0)
                for (idx, k) in keys.enumerated() {
                    let prob = min(1.0, max(0.0, simplex[k] ?? 0.0))
                    let bh = prob * maxBarH
                    let x = 12.0 + Double(idx) * (barW + 8.0)
                    let rect = CGRect(x: x, y: baseY - bh, width: barW, height: bh)
                    let barColor = prob >= 0.12
                        ? Color(red: 0.925, green: 0.282, blue: 0.600)
                        : Color(red: 0.114, green: 0.306, blue: 0.847)
                    context.fill(Path(rect), with: .color(barColor))
                    let lbl = Text(String(format: "%@:%.2f", k, prob))
                        .font(.system(size: 9, design: .monospaced))
                        .foregroundColor(ink)
                    context.draw(lbl, at: CGPoint(x: x + barW / 2.0, y: baseY + 9.0), anchor: .center)
                }
            }

            // Bottom half: Halbwachs 6 -> 3 monochrome symmetric quotient (C0, C1, C2)
            let cy = h * 0.78
            let radius = min(20.0, max(13.0, w / 20.0))
            let states: [(String, String, String)] = [
                ("C0", "C0_READY", "ready"),
                ("C1", "C1_ESCALATED", "escalated"),
                ("C2", "C2_CONTAINED", "contained"),
            ]
            for idx in 0..<states.count {
                let cx = w * (0.20 + Double(idx) * 0.30)
                if idx < states.count - 1 {
                    let nextCx = w * (0.20 + Double(idx + 1) * 0.30)
                    var edge = Path()
                    edge.move(to: CGPoint(x: cx + radius + 2, y: cy))
                    edge.addLine(to: CGPoint(x: nextCx - radius - 2, y: cy))
                    context.stroke(edge, with: .color(muted), lineWidth: 1.0)
                }
                let circleRect = CGRect(x: cx - radius, y: cy - radius, width: radius * 2, height: radius * 2)
                let active = halbwachsState == states[idx].1
                if active {
                    context.fill(Path(ellipseIn: circleRect), with: .color(Color(red: 0.925, green: 0.282, blue: 0.600)))
                }
                context.stroke(Path(ellipseIn: circleRect), with: .color(ink), lineWidth: 1.2)
                let codeTxt = Text(states[idx].0)
                    .font(.system(size: 11, weight: .semibold, design: .monospaced))
                    .foregroundColor(active ? .white : ink)
                context.draw(codeTxt, at: CGPoint(x: cx, y: cy), anchor: .center)
                let subTxt = Text(states[idx].2)
                    .font(.system(size: 9, design: .monospaced))
                    .foregroundColor(muted)
                context.draw(subTxt, at: CGPoint(x: cx, y: cy + radius + 10), anchor: .center)
            }
        }
        .frame(minHeight: 190)
        .background(Color(nsColor: .controlBackgroundColor))
        .cornerRadius(6)
    }
}

public struct GemThreeBarLogo: View {
    public var body: some View {
        HStack(spacing: 4) {
            RoundedRectangle(cornerRadius: 2)
                .fill(Color(red: 0.114, green: 0.306, blue: 0.847))
                .frame(width: 6, height: 18)
            RoundedRectangle(cornerRadius: 2)
                .fill(Color(nsColor: .labelColor))
                .frame(width: 6, height: 18)
            RoundedRectangle(cornerRadius: 2)
                .fill(Color(red: 0.925, green: 0.282, blue: 0.600))
                .frame(width: 6, height: 18)
        }
        .padding(.horizontal, 8)
        .padding(.vertical, 3)
    }
}
