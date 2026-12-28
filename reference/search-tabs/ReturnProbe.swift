import UIKit

// Passive receipt for the two-contact sequence only. Collect input time at
// the window, and defer file work until after both fingers have lifted.
struct ReturnProbe: UIViewRepresentable {
    func makeUIView(context: Context) -> ReturnHost { ReturnHost() }
    func updateUIView(_ view: ReturnHost, context: Context) {}
}

final class ReturnHost: UIView {
    override func didMoveToWindow() {
        super.didMoveToWindow()
        guard let window, !(window.gestureRecognizers ?? []).contains(where: { $0 is ReturnObserver }) else { return }
        let probe = ReturnObserver(target: nil, action: nil)
        probe.cancelsTouchesInView = false
        probe.delaysTouchesBegan = false
        probe.delaysTouchesEnded = false
        window.addGestureRecognizer(probe)
    }
}

final class ReturnObserver: UIGestureRecognizer {
    private var edges: [[Double]] = []

    override func canPrevent(_ other: UIGestureRecognizer) -> Bool { false }
    override func canBePrevented(by other: UIGestureRecognizer) -> Bool { false }

    override func touchesBegan(_ touches: Set<UITouch>, with event: UIEvent) {
        guard let touch = touches.first else { return }
        let p = touch.location(in: view)
        if abs(p.y - 540) < 1 && abs(p.x - 246) < 1 {
            edges = []
        } else if edges.count != 2 {
            state = .failed
            return
        }
        record(touch)
    }

    override func touchesEnded(_ touches: Set<UITouch>, with event: UIEvent) {
        if let touch = touches.first { record(touch) }
        state = .failed
        guard edges.count == 4 else { return }
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.7) { [edges] in
            let path = URL.documentsDirectory.appendingPathComponent(UUID().uuidString + ".json")
            do { try JSONEncoder().encode(edges).write(to: path, options: .atomic) }
            catch { assertionFailure("Cannot save receipt: \(error)") }
        }
        edges = []
    }

    private func record(_ touch: UITouch) {
        let p = touch.location(in: view)
        edges.append([touch.timestamp, CACurrentMediaTime(), p.x, p.y, Double(touch.phase.rawValue)])
    }
}
