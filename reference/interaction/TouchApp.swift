import SwiftUI
import UIKit

// The marker occupies eight points in the lower left. It observes delivered touches
// without installing a recognizer on any control. The movie includes it for alignment.
final class TouchApplication: UIApplication {
    private let marker = CALayer()
    override func sendEvent(_ event: UIEvent) {
        super.sendEvent(event)
        guard let touch = event.allTouches?.first, let window = touch.window else { return }
        let color: UIColor
        switch touch.phase {
        case .began: color = .red
        case .moved: color = .green
        case .ended, .cancelled: color = .blue
        default: return
        }
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        marker.frame = CGRect(x: 16, y: 690, width: 8, height: 8)
        marker.backgroundColor = color.cgColor
        if marker.superlayer == nil { window.layer.addSublayer(marker) }
        CATransaction.commit()
    }
}

final class InteractionScene: UIResponder, UIWindowSceneDelegate {
    var window: UIWindow?
    func scene(_ scene: UIScene, willConnectTo session: UISceneSession,
               options connectionOptions: UIScene.ConnectionOptions) {
        guard let scene = scene as? UIWindowScene else { return }
        let window = UIWindow(windowScene: scene)
        window.rootViewController = UIHostingController(rootView: InteractionControls(model: InteractionModel()))
        self.window = window
        window.makeKeyAndVisible()
        let conditions: [String: Any] = [
            "os": ProcessInfo.processInfo.operatingSystemVersionString, "scale": scene.screen.scale,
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
