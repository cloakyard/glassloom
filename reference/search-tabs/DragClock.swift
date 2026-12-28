
// Diagnostic only. The capture script adds this to a disposable copy of
// SearchTabs.swift for a tap or drag with a visible event and display clock.
import UIKit

struct DragClock: UIViewRepresentable {
    func makeUIView(context: Context) -> ClockHost { ClockHost() }
    func updateUIView(_ view: ClockHost, context: Context) {}
}

final class ClockHost: UIView {
    override func didMoveToWindow() {
        super.didMoveToWindow()
        guard let window, !(window.gestureRecognizers ?? []).contains(where: { $0 is DragObserver }) else { return }
        let probe = DragObserver(target: nil, action: nil)
        probe.cancelsTouchesInView = false
        probe.delaysTouchesBegan = false
        probe.delaysTouchesEnded = false
        window.addGestureRecognizer(probe)
    }
}

final class DragObserver: UIGestureRecognizer {
    private var receipts: [[Double]] = []
    private var cells: [CALayer] = []
    private var link: CADisplayLink?

    override func canPrevent(_ other: UIGestureRecognizer) -> Bool { false }
    override func canBePrevented(by other: UIGestureRecognizer) -> Bool { false }

    override func touchesBegan(_ touches: Set<UITouch>, with event: UIEvent) {
        guard let touch = touches.first, let view,
              abs(touch.location(in: view).x - 304) < 5, receipts.isEmpty else {
            state = .failed
            return
        }
        record(touch)
        for i in 0..<36 {
            let cell = CALayer()
            cell.frame = CGRect(x: 290 + (i % 12) * 20, y: 112 + (i / 12) * 8, width: 20, height: 8)
            cell.zPosition = 1000
            view.layer.addSublayer(cell)
            cells.append(cell)
        }
        paint(0, target: 4095)
        let display = CADisplayLink(target: self, selector: #selector(tick))
        display.add(to: .main, forMode: .common)
        link = display
    }

    override func touchesMoved(_ touches: Set<UITouch>, with event: UIEvent) {
        if let touch = touches.first { record(touch) }
    }

    override func touchesEnded(_ touches: Set<UITouch>, with event: UIEvent) {
        if let touch = touches.first { record(touch) }
        state = .failed
        // Avoid file I/O until the final selection has settled.
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.7) { [receipts] in
            let path = URL.documentsDirectory.appendingPathComponent(UUID().uuidString + ".json")
            do {
                try JSONEncoder().encode(receipts).write(to: path, options: .atomic)
            } catch {
                assertionFailure("Cannot save drag receipts: \(error)")
            }
        }
    }

    private func record(_ touch: UITouch) {
        let now = CACurrentMediaTime()
        let p = touch.location(in: view)
        receipts.append([now, p.x, p.y, touch.timestamp, Double(touch.phase.rawValue)])
    }

    @objc private func tick(_ display: CADisplayLink) {
        let start = receipts[0][0]
        let elapsed = CACurrentMediaTime() - start
        if elapsed > 2 {
            display.invalidate()
            link = nil
            // A single Search return fixture has two taps and a hold.
            // Restore the idle strip before arming the next touch.
            cells.forEach { $0.removeFromSuperlayer() }
            cells.removeAll()
            receipts.removeAll()
        } else {
            paint(Int((elapsed * 1000).rounded()), target: Int(((display.targetTimestamp - start) * 1000).rounded()))
        }
    }

    private func paint(_ now: Int, target: Int) {
        let values = [now, target, receipts.count]
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        for (i, cell) in cells.enumerated() {
            let on = (values[i / 12] >> (i % 12)) & 1
            cell.backgroundColor = (on == 0 ? UIColor.black : UIColor.white).cgColor
        }
        CATransaction.commit()
    }
}
