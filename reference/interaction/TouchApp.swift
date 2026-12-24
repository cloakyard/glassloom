import SwiftUI
import UIKit

// The marker occupies eight points in the lower left. It observes delivered touches
// without installing a recognizer on any control. The movie includes it for alignment.
final class TouchApplication: UIApplication {
    private let marker = CALayer()
    private struct Contact: Encodable {
        let seconds: TimeInterval
        let x, y: CGFloat
        let phase: String
    }
    private var samples = [Contact]()
    private var gesture = 0
    private var down: TimeInterval = 0

    override func sendEvent(_ event: UIEvent) {
        super.sendEvent(event)
        guard let touch = event.allTouches?.first, let window = touch.window else { return }
        let color: UIColor, phase: String
        switch touch.phase {
        case .began:
            color = .red
            phase = "down"
            down = touch.timestamp
            samples.removeAll(keepingCapacity: true)
        case .moved:
            color = .green
            phase = "move"
        case .ended, .cancelled:
            color = .blue
            phase = touch.phase == .ended ? "up" : "cancel"
        default: return
        }
        // One timestamp per delivered event. Coalesced contacts are kept in
        // their original order. Predictions must never count as observations.
        let contacts = touch.phase == .moved ? event.coalescedTouches(for: touch) ?? [touch] : [touch]
        for point in contacts {
            let position = point.location(in: window)
            samples.append(Contact(seconds: point.timestamp - down, x: position.x, y: position.y, phase: phase))
        }
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        marker.frame = CGRect(x: 16, y: window.bounds.midY + 225, width: 8, height: 8)
        marker.backgroundColor = color.cgColor
        if marker.superlayer == nil { window.layer.addSublayer(marker) }
        CATransaction.commit()
        if phase == "up" || phase == "cancel" {
            gesture += 1
            let file = URL.documentsDirectory.appendingPathComponent("gesture-\(gesture).json")
            let points = samples
            DispatchQueue.global(qos: .utility).async {
                do { try JSONEncoder().encode(points).write(to: file, options: .atomic) }
                catch { fatalError("Cannot record gesture: \(error)") }
            }
        }
    }
}

final class InteractionScene: UIResponder, UIWindowSceneDelegate {
    var window: UIWindow?
    func scene(_ scene: UIScene, willConnectTo session: UISceneSession,
               options connectionOptions: UIScene.ConnectionOptions) {
        guard let scene = scene as? UIWindowScene else { return }
        let window = UIWindow(windowScene: scene)
        let study = ProcessInfo.processInfo.environment["GLASS_TOUCH_APPEARANCE"]
        let scheme: ColorScheme? = study.map { $0 == "dark" ? .dark : .light }
        window.rootViewController = UIHostingController(rootView: InteractionControls(
            model: InteractionModel(), studyScheme: scheme))
        self.window = window
        window.makeKeyAndVisible()
        let conditions: [String: Any] = [
            "os": ProcessInfo.processInfo.operatingSystemVersionString, "scale": scene.screen.scale,
            "device": ProcessInfo.processInfo.environment["SIMULATOR_MODEL_IDENTIFIER"] ?? UIDevice.current.model,
            "platform": window.traitCollection.userInterfaceIdiom == .pad ? "iPadOS" : "iOS",
            "width": window.bounds.width, "height": window.bounds.height,
            "backdrop": study ?? "uniform",
            "maximumFramesPerSecond": scene.screen.maximumFramesPerSecond,
            "markerY": window.bounds.midY + 229,
            "reduceMotion": UIAccessibility.isReduceMotionEnabled,
            "reduceTransparency": UIAccessibility.isReduceTransparencyEnabled,
            "increaseContrast": window.traitCollection.accessibilityContrast == .high
        ]
        let file = URL.documentsDirectory.appendingPathComponent("conditions.json")
        do {
            try JSONSerialization.data(withJSONObject: conditions, options: [.prettyPrinted, .sortedKeys])
                .write(to: file)
        } catch { fatalError("Cannot record touch fixture conditions: \(error)") }
    }
}

@main
final class TouchApp: UIResponder, UIApplicationDelegate {
    static func main() {
        UIApplicationMain(CommandLine.argc, CommandLine.unsafeArgv,
                          NSStringFromClass(TouchApplication.self), NSStringFromClass(TouchApp.self))
    }
    func application(_ application: UIApplication, configurationForConnecting session: UISceneSession,
                     options: UIScene.ConnectionOptions) -> UISceneConfiguration {
        let config = UISceneConfiguration(name: nil, sessionRole: session.role)
        config.delegateClass = InteractionScene.self
        return config
    }
}
