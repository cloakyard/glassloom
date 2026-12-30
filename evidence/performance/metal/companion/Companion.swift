// A nonactivating window beside the centered 960 × 540 pt Metal probe.
// Keep its bounds, appearance and observation timer identical in both cases.
import AppKit
import QuartzCore

@main
@MainActor
final class Companion: NSObject {
    let thumb = CALayer()
    var samples = [[Double]]()
    let started = CACurrentMediaTime()
    let ready = URL(fileURLWithPath: CommandLine.arguments[2])
    let output = URL(fileURLWithPath: CommandLine.arguments[3])
    var panel: NSPanel!

    static func main() {
        guard CommandLine.arguments.count == 4 else { exit(2) }
        Companion().run()
    }

    func run() {
        let app = NSApplication.shared
        app.setActivationPolicy(.accessory)
        guard let screen = NSScreen.main, screen.frame.width >= 1500,
              CommandLine.arguments.count == 4 else { exit(2) }
        let args = CommandLine.arguments
        let moving = args[1] == "moving"
        let rect = NSRect(x: screen.frame.maxX - 232, y: screen.frame.midY - 18, width: 196, height: 36)
        panel = NSPanel(contentRect: rect, styleMask: [.nonactivatingPanel, .borderless],
                            backing: .buffered, defer: false)
        panel.level = .floating
        panel.hidesOnDeactivate = false
        panel.ignoresMouseEvents = true
        panel.hasShadow = false
        panel.isOpaque = false
        panel.backgroundColor = .clear
        panel.contentView!.wantsLayer = true
        let track = panel.contentView!.layer!
        track.cornerRadius = 18
        track.backgroundColor = NSColor(white: 0.18, alpha: 1).cgColor
        thumb.bounds = CGRect(x: 0, y: 0, width: 24, height: 24)
        thumb.position = CGPoint(x: 98, y: 18)
        thumb.backgroundColor = NSColor.systemTeal.cgColor
        thumb.cornerRadius = 12
        track.addSublayer(thumb)
        panel.orderFrontRegardless()
        if moving {
            let animation = CABasicAnimation(keyPath: "position.x")
            animation.fromValue = 18
            animation.toValue = 178
            animation.autoreverses = true
            animation.duration = 0.72
            animation.repeatCount = .infinity
            thumb.add(animation, forKey: "travel")
        }
        Timer.scheduledTimer(timeInterval: 0.1, target: self, selector: #selector(tick),
                             userInfo: nil, repeats: true)
        app.run()
    }

    @objc func tick() {
        let t = CACurrentMediaTime() - started
        guard t < 35, getppid() > 1 else { exit(3) }
        guard let shown = thumb.presentation() else { return }
        let visible = panel.occlusionState.contains(.visible) && !panel.isKeyWindow
        samples.append([t, Double(shown.position.x), visible ? 1 : 0])
        if samples.count == 5 {
            try! Data().write(to: ready)
        } else if samples.count > 5 && !FileManager.default.fileExists(atPath: ready.path) {
            try! JSONEncoder().encode(samples).write(to: output, options: .atomic)
            NSApplication.shared.terminate(nil)
        }
    }
}
