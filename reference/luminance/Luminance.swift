// Stationary SwiftUI materials. The two columns differ only in glass style.
import SwiftUI

@main
struct Luminance: App {
    var body: some Scene {
        WindowGroup {
            Study().statusBarHidden().persistentSystemOverlays(.hidden)
        }
    }
}

private struct Study: View {
    private let backdrop = ProcessInfo.processInfo.arguments.last!
    private let labels = ["blank", "automatic", "primary", "white", "black"]

    private func color(_ hex: Substring) -> Color {
        let rgb = Int(hex, radix: 16)!
        return Color(.sRGB, red: Double((rgb >> 16) & 255) / 255,
                     green: Double((rgb >> 8) & 255) / 255, blue: Double(rgb & 255) / 255)
    }

    @ViewBuilder
    private func label(_ kind: String) -> some View {
        let text = Text("Glass").font(.system(size: 17, weight: .semibold))
        switch kind {
        case "blank": Color.clear
        case "automatic": text
        case "primary": text.foregroundStyle(.primary)
        case "white": text.foregroundStyle(.white)
        case "black": text.foregroundStyle(.black)
        default: fatalError()
        }
    }

    var body: some View {
        let colors = backdrop.split(separator: "-")
        GeometryReader { geo in
            let x = (geo.size.width / 2).rounded()
            let y = (geo.size.height / 2).rounded()
            ZStack {
                color(colors[0])
                ForEach(0..<2, id: \.self) { column in
                    let center = x + CGFloat(column * 192 - 96)
                    if colors.count == 2 {
                        color(colors[1]).frame(width: 96).position(x: center + 48, y: y)
                    }
                    ForEach(0..<labels.count, id: \.self) { row in
                        label(labels[row])
                            .frame(width: 160, height: 48)
                            .glassEffect(column == 0 ? .clear : .regular, in: Capsule(style: .circular))
                            .position(x: center, y: y + CGFloat(row * 96 - 192))
                    }
                }
            }
            .onAppear {
                let state: [String: Any] = [
                    "backdrop": backdrop, "x": x, "y": y, "width": geo.size.width,
                    "reduceTransparency": UIAccessibility.isReduceTransparencyEnabled,
                    "reduceMotion": UIAccessibility.isReduceMotionEnabled,
                    "contrast": UIAccessibility.isDarkerSystemColorsEnabled,
                    "os": ProcessInfo.processInfo.operatingSystemVersionString
                ]
                let url = URL.documentsDirectory.appending(path: "study.json")
                try! JSONSerialization.data(withJSONObject: state).write(to: url, options: .atomic)
            }
        }.ignoresSafeArea()
    }
}
